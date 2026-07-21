import os
import json
import uuid
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, List, Dict, Any

from .base import BaseAdapter
from ..core.models import (
    ThreadBundle, ThreadMetadata, SourceMetadata, WorkspaceState, VCSState,
    Event, ContentPart, ToolDetails, ToolOutput, ThinkingDetails, TokenUsage
)
from ..core.bundle import ATFBundleManager
from ..core.utils import parse_timestamp, logger

class AntigravityAdapter(BaseAdapter):
    # Mapping from Antigravity tools to ATF Standard Tools
    TOOL_MAPPINGS = {
        "view_file": "atf.fs.read",
        "write_to_file": "atf.fs.write",
        "replace_file_content": "atf.fs.write",
        "multi_replace_file_content": "atf.fs.write",
        "run_command": "atf.shell.run",
        "grep_search": "atf.fs.search",
        "list_dir": "atf.fs.list",
        "search_web": "atf.web.search",
        "read_url_content": "atf.web.read",
        "send_message": "atf.agent.send",
        "schedule": "atf.sys.schedule",
        "call_mcp_tool": "atf.mcp.call",
        "generate_image": "atf.media.generate"
    }

    # Inverse mapping from ATF Standard Tools to Antigravity actions/tools
    INVERSE_TOOL_MAPPINGS = {
        "atf.fs.read": "view_file",
        "atf.fs.write": "write_to_file",
        "atf.shell.run": "run_command",
        "atf.fs.search": "grep_search",
        "atf.fs.list": "list_dir",
        "atf.web.search": "search_web",
        "atf.web.read": "read_url_content",
        "atf.agent.send": "send_message",
        "atf.sys.schedule": "schedule",
        "atf.mcp.call": "call_mcp_tool",
        "atf.media.generate": "generate_image"
    }

    @staticmethod
    def _get_git_state(workspace_root: str) -> VCSState:
        """Helper to safely check local git branch and commit hash."""
        vcs = VCSState(type="git", branch=None, commit=None)
        try:
            # Check git branch
            branch_proc = subprocess.run(
                ["git", "rev-parse", "--abbrev-ref", "HEAD"],
                cwd=workspace_root, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                text=True, check=False, shell=True
            )
            if branch_proc.returncode == 0:
                vcs.branch = branch_proc.stdout.strip()
                
            # Check git commit
            commit_proc = subprocess.run(
                ["git", "rev-parse", "HEAD"],
                cwd=workspace_root, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                text=True, check=False, shell=True
            )
            if commit_proc.returncode == 0:
                vcs.commit = commit_proc.stdout.strip()
        except Exception as e:
            logger.debug(f"Could not retrieve local git status: {e}")
        return vcs

    @classmethod
    def to_atf(cls, session_dir: str, output_atf_path: str, workspace_root: str, **kwargs) -> str:
        """
        Converts an Antigravity session directory to an ATF bundle.
        """
        session_path = Path(session_dir)
        logs_dir = session_path / ".system_generated" / "logs" if (session_path / ".system_generated" / "logs").exists() else session_path / ".system_generated"
        
        transcript_file = logs_dir / "transcript.jsonl"
        if not transcript_file.exists():
            transcript_file = session_path / ".system_generated" / "logs" / "transcript.jsonl"
            
        if not transcript_file.exists():
            raise FileNotFoundError(f"transcript.jsonl not found in {session_dir}")

        events: List[Event] = []
        raw_events = []
        
        with open(transcript_file, "r", encoding="utf-8") as f:
            for line_no, line in enumerate(f, 1):
                line = line.strip()
                if not line:
                    continue
                try:
                    raw_events.append(json.loads(line))
                except Exception as e:
                    logger.warning(f"Malformed JSON in line {line_no} of transcript.jsonl: {e}. Skipping line.")

        # Detect thread ID from folder name
        thread_id = session_path.name
        try:
            uuid.UUID(thread_id)
        except ValueError:
            thread_id = str(uuid.uuid4())

        created_at = None
        updated_at = None
        
        # Track active tool calls so we can associate results back to calls
        # Map: call_id -> ToolDetails
        active_tool_calls: Dict[str, ToolDetails] = {}
        last_event_id: Optional[str] = None
        
        snapshots_map: Dict[str, str] = {}
        snapshot_counter = 0
        detected_model = "gemini-3.1-pro"  # Default fallback

        for idx, raw in enumerate(raw_events):
            step_idx = raw.get("step_index", idx)
            event_id = f"evt_{idx}"
            
            ts_str = raw.get("created_at")
            timestamp = parse_timestamp(ts_str) if ts_str else datetime.now(timezone.utc)
            if idx == 0:
                created_at = timestamp
            updated_at = timestamp

            raw_source = raw.get("source", "SYSTEM")
            raw_type = raw.get("type", "")
            content_str = raw.get("content", "")

            if content_str and "<USER_SETTINGS_CHANGE>" in content_str:
                match = re.search(r"Model Selection`?\s+from\s+[^\s]+\s+to\s+([^`\n]+)", content_str)
                if match:
                    model_val = match.group(1).strip()
                    # Split at sentence boundaries (period followed by space and uppercase letter)
                    model_val = re.split(r"\.\s+[A-Z]", model_val)[0].strip()
                    # Strip trailing period if any
                    model_val = model_val.rstrip('.').strip()
                    # Strip any parenthetical notes like (High), (Low)
                    model_val = re.sub(r"\s*\([^)]*\)", "", model_val).strip()
                    detected_model = model_val

            role = "system"
            if raw_source in ("USER_EXPLICIT", "USER"):
                role = "user"
            elif raw_source == "MODEL":
                role = "assistant"
            elif raw_source == "SYSTEM":
                role = "system"

            parts = []
            if content_str:
                parts.append(ContentPart(type="text", data=content_str))

            thinking = None
            tool_details = None
            token_usage = None
            
            event_type = "system"
            if raw_type == "USER_INPUT":
                event_type = "message"
            elif raw_type == "PLANNER_RESPONSE":
                event_type = "message"
                raw_thinking = raw.get("thinking", "")
                if raw_thinking:
                    thinking = ThinkingDetails(content=raw_thinking)
                
                raw_tool_calls = raw.get("tool_calls", [])
                if raw_tool_calls:
                    # 1. Create and add assistant message event
                    msg_event = Event(
                        event_id=event_id,
                        parent_id=last_event_id,
                        timestamp=timestamp,
                        type="message",
                        role="assistant",
                        content=parts,
                        thinking=thinking
                    )
                    events.append(msg_event)
                    last_event_id = event_id
                    
                    # 2. Add each tool call as a separate child event pointing back to the message parent (fan-out)
                    for t_idx, tc in enumerate(raw_tool_calls):
                        tc_id = f"tc_{idx}_{t_idx}"
                        tc_name = tc.get("name", "")
                        tc_args = tc.get("args", {})
                        
                        atf_tool_name = cls.TOOL_MAPPINGS.get(tc_name, f"vendor.{tc_name}")
                        
                        # Handle snapshot check for file reads/writes
                        target_file = tc_args.get("TargetFile") or tc_args.get("AbsolutePath")
                        if target_file and isinstance(target_file, str):
                            try:
                                target_p = Path(target_file).resolve()
                                ws_p = Path(workspace_root).resolve()
                                if target_p.is_relative_to(ws_p):
                                    rel_path = str(target_p.relative_to(ws_p)).replace("\\", "/")
                                    if rel_path not in snapshots_map:
                                        snapshot_counter += 1
                                        snapshots_map[rel_path] = f"snapshot_{snapshot_counter}_{target_p.name}"
                            except Exception:
                                pass

                        tool_details = ToolDetails(
                            name=atf_tool_name,
                            call_id=tc_id,
                            arguments=tc_args
                        )
                        
                        tc_event_id = f"evt_{idx}_call_{t_idx}"
                        tc_event = Event(
                            event_id=tc_event_id,
                            parent_id=event_id,  # Point back to msg_event ID to build correct fan-out
                            timestamp=timestamp,
                            type="tool_call",
                            role="assistant",
                            tool=tool_details
                        )
                        events.append(tc_event)
                        active_tool_calls[tc_id] = tool_details
                    
                    # Maintain parent_id for the subsequent event sequence (link to the last tool call)
                    last_event_id = f"evt_{idx}_call_{len(raw_tool_calls)-1}"
                    continue

            elif raw_type in ("CODE_ACTION", "LIST_DIRECTORY", "ERROR_MESSAGE", "RUN_COMMAND", "VIEW_FILE", "SEARCH_WEB", "READ_URL_CONTENT", "GENERATE_IMAGE"):
                event_type = "tool_result"
                role = "tool"
                
                # Match result to the last unmatched tool call
                unmatched_tc_ids = [tid for tid in active_tool_calls if active_tool_calls[tid].output is None]
                matched_tc_id = unmatched_tc_ids[-1] if unmatched_tc_ids else f"tc_{idx}_0"
                
                is_err = raw_type == "ERROR_MESSAGE" or raw.get("status") == "ERROR"
                
                tool_details = ToolDetails(
                    name=active_tool_calls[matched_tc_id].name if matched_tc_id in active_tool_calls else f"atf.{raw_type.lower()}",
                    call_id=matched_tc_id,
                    output=ToolOutput(raw=content_str, is_error=is_err),
                    status="error" if is_err else "success"
                )
                
                if matched_tc_id in active_tool_calls:
                    active_tool_calls[matched_tc_id].output = tool_details.output
                    active_tool_calls[matched_tc_id].status = tool_details.status
                
                # Tool result points to the tool call that spawned it
                tc_event_id = next(
                    (e.event_id for e in events if e.type == "tool_call" and e.tool and e.tool.call_id == matched_tc_id),
                    last_event_id
                )
                
                event = Event(
                    event_id=event_id,
                    parent_id=tc_event_id,
                    timestamp=timestamp,
                    type=event_type,
                    role=role,
                    content=parts,
                    tool=tool_details
                )
                events.append(event)
                last_event_id = event_id
                continue

            elif raw_type == "ERROR_MESSAGE":
                event_type = "error"

            event = Event(
                event_id=event_id,
                parent_id=last_event_id,
                timestamp=timestamp,
                type=event_type,
                role=role,
                content=parts,
                thinking=thinking,
                tool=tool_details
            )
            events.append(event)
            last_event_id = event_id

        # Defaults for times if not captured
        if not created_at:
            created_at = datetime.now(timezone.utc)
        if not updated_at:
            updated_at = datetime.now(timezone.utc)

        # Retrieve git state dynamically
        vcs_state = cls._get_git_state(workspace_root)

        # Create workspace state
        workspace_state = WorkspaceState(
            root_uri=Path(workspace_root).resolve().as_uri(),
            vcs=vcs_state,
            snapshots=snapshots_map
        )

        metadata = ThreadMetadata(
            thread_id=thread_id,
            created_at=created_at,
            updated_at=updated_at,
            source=SourceMetadata(
                agent="antigravity",
                agent_version="1.0.0",
                model=detected_model,
                converter="atf.adapters.antigravity"
            ),
            workspace=workspace_state
        )

        bundle = ThreadBundle(metadata=metadata, events=events)
        ATFBundleManager.save(bundle, output_atf_path, workspace_root=workspace_root)
        return output_atf_path

    @classmethod
    def from_atf(cls, bundle_path: str, output_dir: str, **kwargs) -> str:
        """
        Exports an ATF bundle back to the native Antigravity log format (transcript.jsonl).
        """
        bundle = ATFBundleManager.load(bundle_path)
        output_path = Path(output_dir)
        logs_dir = output_path / ".system_generated" / "logs"
        logs_dir.mkdir(parents=True, exist_ok=True)
        
        transcript_file = logs_dir / "transcript.jsonl"
        
        raw_events = []
        step_idx = 0
        
        # Sort events by timestamp or traversal to maintain chronological order
        sorted_events = sorted(bundle.events, key=lambda e: e.timestamp)
        
        # We group tool calls back into PLANNER_RESPONSE events
        # We'll map event_id to its index to trace linkages
        planner_responses = {} # event_id -> raw PLANNER_RESPONSE dict
        
        for event in sorted_events:
            created_at_str = event.timestamp.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            content_str = event.content[0].data if event.content else ""
            
            if event.type == "message" and event.role == "user":
                raw_events.append({
                    "step_index": step_idx,
                    "source": "USER_EXPLICIT",
                    "type": "USER_INPUT",
                    "status": "DONE",
                    "created_at": created_at_str,
                    "content": content_str
                })
                step_idx += 1
                
            elif event.type == "message" and event.role == "assistant":
                planner_data = {
                    "step_index": step_idx,
                    "source": "MODEL",
                    "type": "PLANNER_RESPONSE",
                    "status": "DONE",
                    "created_at": created_at_str,
                    "content": content_str,
                    "tool_calls": []
                }
                if event.thinking:
                    planner_data["thinking"] = event.thinking.content
                    
                planner_responses[event.event_id] = planner_data
                raw_events.append(planner_data)
                step_idx += 1
                
            elif event.type == "tool_call":
                # Find the parent PLANNER_RESPONSE event and append to its tool_calls list
                parent_id = event.parent_id
                if parent_id in planner_responses and event.tool:
                    orig_name = cls.INVERSE_TOOL_MAPPINGS.get(event.tool.name, event.tool.name.replace("vendor.", ""))
                    planner_responses[parent_id]["tool_calls"].append({
                        "name": orig_name,
                        "args": event.tool.arguments
                    })
                    
            elif event.type == "tool_result":
                if event.tool:
                    orig_name = cls.INVERSE_TOOL_MAPPINGS.get(event.tool.name, event.tool.name.replace("vendor.", ""))
                    # Map tool standard name to raw Antigravity event type
                    orig_type = orig_name.upper()
                    if orig_type == "WRITE_TO_FILE":
                        orig_type = "CODE_ACTION"
                        
                    raw_events.append({
                        "step_index": step_idx,
                        "source": "SYSTEM",
                        "type": orig_type,
                        "status": "ERROR" if (event.tool.output and event.tool.output.is_error) else "DONE",
                        "created_at": created_at_str,
                        "content": event.tool.output.raw if event.tool.output else ""
                    })
                    step_idx += 1
                    
            elif event.type == "error":
                raw_events.append({
                    "step_index": step_idx,
                    "source": "SYSTEM",
                    "type": "ERROR_MESSAGE",
                    "status": "DONE",
                    "created_at": created_at_str,
                    "content": content_str
                })
                step_idx += 1

        # Write to transcript.jsonl
        with open(transcript_file, "w", encoding="utf-8") as f:
            for re_event in raw_events:
                f.write(json.dumps(re_event) + "\n")
                
        # Also copy all snapshots back to the workspace if snapshots directory exists in bundle
        snapshots_dir = output_path / "snapshots"
        try:
            ATFBundleManager.extract_all_snapshots(bundle_path, str(snapshots_dir))
        except Exception as e:
            logger.debug(f"No snapshots extracted during from_atf conversion: {e}")
            
        return str(logs_dir)
