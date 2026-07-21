import os
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Dict, Any, Optional

from .base import BaseAdapter
from ..core.models import (
    ThreadBundle, ThreadMetadata, SourceMetadata, WorkspaceState, VCSState,
    Event, ContentPart, ToolDetails, ToolOutput, ThinkingDetails, TokenUsage
)
from ..core.bundle import ATFBundleManager
from ..core.utils import parse_timestamp, logger

class ClaudeCodeAdapter(BaseAdapter):
    # Mapping Claude Code native tools to ATF Standard Tools
    TOOL_MAPPINGS = {
        "Bash": "atf.shell.run",
        "ViewFile": "atf.fs.read",
        "EditFile": "atf.fs.write",
        "WriteFile": "atf.fs.write",
        "ListFiles": "atf.fs.list",
        "Grepping": "atf.fs.search",
        "WebSearch": "atf.web.search"
    }

    # Inverse mapping from ATF Standard Tools to Claude tools
    INVERSE_TOOL_MAPPINGS = {
        "atf.shell.run": "Bash",
        "atf.fs.read": "ViewFile",
        "atf.fs.write": "WriteFile",
        "atf.fs.list": "ListFiles",
        "atf.fs.search": "Grepping",
        "atf.web.search": "WebSearch"
    }

    @classmethod
    def to_atf(cls, session_dir: str, output_atf_path: str, workspace_root: str, **kwargs) -> str:
        """
        Converts Claude Code native session logs to an ATF bundle.
        Expects a session JSONL file inside the session_dir or as the path.
        """
        session_path = Path(session_dir)
        # Handle if session_dir is actually a direct file path
        if session_path.is_file():
            session_file = session_path
        else:
            # Look for any JSONL files in the directory
            jsonl_files = list(session_path.glob("*.jsonl"))
            if not jsonl_files:
                raise FileNotFoundError(f"No JSONL session files found in: {session_dir}")
            session_file = jsonl_files[0]

        events: List[Event] = []
        raw_events = []
        
        with open(session_file, "r", encoding="utf-8") as f:
            for line_no, line in enumerate(f, 1):
                line = line.strip()
                if not line:
                    continue
                try:
                    raw_events.append(json.loads(line))
                except Exception as e:
                    logger.warning(f"Malformed JSON in line {line_no} of Claude log: {e}")

        thread_id = session_file.stem
        created_at = None
        updated_at = None
        
        active_tool_calls: Dict[str, ToolDetails] = {}
        last_event_id: Optional[str] = None
        snapshots_map: Dict[str, str] = {}
        snapshot_counter = 0

        for idx, raw in enumerate(raw_events):
            event_id = raw.get("id", f"evt_{idx}")
            parent_id = raw.get("parent_id", last_event_id)
            
            ts_str = raw.get("timestamp") or raw.get("created_at")
            timestamp = parse_timestamp(ts_str) if ts_str else datetime.now(timezone.utc)
            if idx == 0:
                created_at = timestamp
            updated_at = timestamp

            role = raw.get("role", "system")
            raw_type = raw.get("type", "message")
            
            if role not in ("user", "assistant", "system", "tool"):
                role = "system"

            parts = []
            content = raw.get("content")
            
            thinking = None
            tool_use_blocks = []
            tool_result_details = None
            duration_ms = raw.get("duration_ms")

            if isinstance(content, str):
                parts.append(ContentPart(type="text", data=content))
            elif isinstance(content, list):
                for block in content:
                    block_type = block.get("type", "text")
                    if block_type == "text":
                        parts.append(ContentPart(type="text", data=block.get("text", "")))
                    elif block_type == "thinking":
                        thinking = ThinkingDetails(
                            content=block.get("thinking", ""),
                            redacted=block.get("redacted", False)
                        )
                    elif block_type == "tool_use":
                        tool_use_blocks.append(block)
                    elif block_type == "tool_result":
                        tc_id = block.get("tool_use_id", f"tc_{idx}")
                        is_err = block.get("is_error", False)
                        raw_output = block.get("output", "")
                        if not isinstance(raw_output, str):
                            raw_output = json.dumps(raw_output)
                            
                        tool_result_details = ToolDetails(
                            name=active_tool_calls[tc_id].name if tc_id in active_tool_calls else "atf.unknown",
                            call_id=tc_id,
                            output=ToolOutput(raw=raw_output, is_error=is_err),
                            status="error" if is_err else "success"
                        )
                        if tc_id in active_tool_calls:
                            active_tool_calls[tc_id].output = tool_result_details.output
                            active_tool_calls[tc_id].status = tool_result_details.status

            usage = raw.get("usage")
            token_usage = None
            if usage:
                token_usage = TokenUsage(
                    input=usage.get("input_tokens"),
                    output=usage.get("output_tokens"),
                    total=usage.get("total_tokens")
                )

            # 1. Handle tool_result event
            if tool_result_details:
                tc_id = tool_result_details.call_id
                # Result points back to tool_call event
                tc_event_id = next(
                    (e.event_id for e in events if e.type == "tool_call" and e.tool and e.tool.call_id == tc_id),
                    parent_id
                )
                event = Event(
                    event_id=event_id,
                    parent_id=tc_event_id,
                    timestamp=timestamp,
                    type="tool_result",
                    role="tool",
                    content=parts,
                    tool=tool_result_details,
                    token_usage=token_usage,
                    duration_ms=duration_ms
                )
                events.append(event)
                last_event_id = event_id
                continue

            # 2. Handle assistant turn with tool_use blocks (Fan-out)
            if tool_use_blocks:
                msg_event = Event(
                    event_id=event_id,
                    parent_id=parent_id,
                    timestamp=timestamp,
                    type="message",
                    role=role,
                    content=parts,
                    thinking=thinking,
                    token_usage=token_usage,
                    duration_ms=duration_ms
                )
                events.append(msg_event)
                last_event_id = event_id

                for b_idx, block in enumerate(tool_use_blocks):
                    tc_id = block.get("id", f"tc_{idx}_{b_idx}")
                    tc_name = block.get("name", "")
                    tc_args = block.get("input", {})
                    atf_name = cls.TOOL_MAPPINGS.get(tc_name, f"vendor.{tc_name}")
                    
                    t_details = ToolDetails(
                        name=atf_name,
                        call_id=tc_id,
                        arguments=tc_args
                    )
                    active_tool_calls[tc_id] = t_details

                    # Snapshot handling
                    target_file = tc_args.get("file_path") or tc_args.get("path")
                    if target_file and isinstance(target_file, str):
                        try:
                            target_p = Path(target_file).resolve()
                            ws_p = Path(workspace_root).resolve()
                            if target_p.is_relative_to(ws_p):
                                rel_path = str(target_p.relative_to(ws_p)).replace("\\", "/")
                                if rel_path not in snapshots_map:
                                    snapshot_counter += 1
                                    snapshots_map[rel_path] = f"snapshot_{snapshot_counter}_{target_p.name}"
                        except Exception as e:
                            logger.debug(f"Could not check relative path for snapshot: {e}")

                    tc_event_id = f"{event_id}_call_{b_idx}"
                    tc_event = Event(
                        event_id=tc_event_id,
                        parent_id=event_id, # Fan-out to message event
                        timestamp=timestamp,
                        type="tool_call",
                        role=role,
                        tool=t_details
                    )
                    events.append(tc_event)
                    last_event_id = tc_event_id
                continue

            # 3. Standard conversational message or system event
            event = Event(
                event_id=event_id,
                parent_id=parent_id,
                timestamp=timestamp,
                type="message" if role in ("user", "assistant") else "system",
                role=role,
                content=parts,
                thinking=thinking,
                token_usage=token_usage,
                duration_ms=duration_ms
            )
            events.append(event)
            last_event_id = event_id

        if not created_at:
            created_at = datetime.now(timezone.utc)
        if not updated_at:
            updated_at = datetime.now(timezone.utc)

        workspace_state = WorkspaceState(
            root_uri=Path(workspace_root).resolve().as_uri(),
            vcs=VCSState(branch="main", commit=""),
            snapshots=snapshots_map
        )

        metadata = ThreadMetadata(
            thread_id=thread_id,
            created_at=created_at,
            updated_at=updated_at,
            source=SourceMetadata(
                agent="claude-code",
                agent_version="0.1.0",
                model="claude-3-5-sonnet",
                converter="atf.adapters.claude"
            ),
            workspace=workspace_state
        )

        bundle = ThreadBundle(metadata=metadata, events=events)
        ATFBundleManager.save(bundle, output_atf_path, workspace_root=workspace_root)
        return output_atf_path

    @classmethod
    def from_atf(cls, bundle_path: str, output_dir: str, **kwargs) -> str:
        """
        Exports an ATF bundle back to Claude Code native session JSONL.
        """
        bundle = ATFBundleManager.load(bundle_path)
        output_file = Path(output_dir) / f"{bundle.metadata.thread_id}.jsonl"
        output_file.parent.mkdir(parents=True, exist_ok=True)

        raw_events = []
        for event in bundle.events:
            ts_str = event.timestamp.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            
            content_blocks = []
            for part in event.content:
                content_blocks.append({"type": "text", "text": part.data})
                
            if event.thinking:
                content_blocks.append({
                    "type": "thinking",
                    "thinking": event.thinking.content,
                    "redacted": event.thinking.redacted
                })
                
            if event.type == "tool_call" and event.tool:
                orig_name = cls.INVERSE_TOOL_MAPPINGS.get(event.tool.name, event.tool.name.replace("vendor.", ""))
                content_blocks.append({
                    "type": "tool_use",
                    "id": event.tool.call_id,
                    "name": orig_name,
                    "input": event.tool.arguments
                })
                
            elif event.type == "tool_result" and event.tool:
                content_blocks.append({
                    "type": "tool_result",
                    "tool_use_id": event.tool.call_id,
                    "is_error": event.tool.output.is_error if event.tool.output else False,
                    "output": event.tool.output.raw if event.tool.output else ""
                })

            raw_event = {
                "id": event.event_id,
                "parent_id": event.parent_id,
                "timestamp": ts_str,
                "role": event.role,
                "type": "message",
                "content": content_blocks
            }
            
            if event.token_usage:
                raw_event["usage"] = {
                    "input_tokens": event.token_usage.input,
                    "output_tokens": event.token_usage.output,
                    "total_tokens": event.token_usage.total
                }
                
            if event.duration_ms:
                raw_event["duration_ms"] = event.duration_ms
                
            raw_events.append(raw_event)

        with open(output_file, "w", encoding="utf-8") as f:
            for item in raw_events:
                f.write(json.dumps(item) + "\n")

        return str(output_file)
