from pathlib import Path
from typing import Optional, List, Dict, Any, Union
from datetime import datetime, timezone
import json

from .core.models import ThreadBundle, Event, ContentPart, ThreadMetadata, SourceMetadata, WorkspaceState
from .core.bundle import ATFBundleManager
from .core.utils import logger

class ATFThread:
    """
    High-level, pythonic interface for AI Agents to inspect, query, summarize, and append to ATF session threads.
    """
    def __init__(self, bundle: ThreadBundle, bundle_path: Optional[str] = None):
        self.bundle = bundle
        self.bundle_path = bundle_path

    @property
    def metadata(self) -> ThreadMetadata:
        return self.bundle.metadata

    @property
    def events(self) -> List[Event]:
        return self.bundle.events

    def filter(
        self,
        type: Optional[str] = None,
        role: Optional[str] = None,
        is_error: Optional[bool] = None
    ) -> List[Event]:
        """Filters events in the thread by type, role, or error status."""
        results = []
        for e in self.events:
            if type and e.type != type:
                continue
            if role and e.role != role:
                continue
            if is_error is not None:
                has_error = (e.type == "error") or bool(e.tool and e.tool.output and e.tool.output.is_error)
                if has_error != is_error:
                    continue
            results.append(e)
        return results

    def query(self, text: str, case_sensitive: bool = False) -> List[Event]:
        """Performs a substring search across message text, tool names, and tool outputs."""
        results = []
        target = text if case_sensitive else text.lower()
        
        for e in self.events:
            match = False
            # Check content parts
            for part in e.content:
                data = part.data if case_sensitive else part.data.lower()
                if target in data:
                    match = True
                    break
            # Check thinking
            if not match and e.thinking:
                tdata = e.thinking.content if case_sensitive else e.thinking.content.lower()
                if target in tdata:
                    match = True
            # Check tool
            if not match and e.tool:
                tname = e.tool.name if case_sensitive else e.tool.name.lower()
                if target in tname:
                    match = True
                elif e.tool.output:
                    raw_out = e.tool.output.raw if case_sensitive else e.tool.output.raw.lower()
                    if target in raw_out:
                        match = True
            if match:
                results.append(e)
        return results

    def generate_handoff_brief(self) -> str:
        """
        Generates a concise, structured Markdown handoff briefing summarizing the thread
        for another AI Agent to seamlessly continue the session.
        """
        meta = self.metadata
        messages = [e for e in self.events if e.type == "message"]
        user_msgs = [e for e in messages if e.role == "user"]
        assistant_msgs = [e for e in messages if e.role == "assistant"]
        tool_calls = [e for e in self.events if e.type == "tool_call"]
        errors = self.filter(is_error=True)

        lines = [
            f"# ATF Session Handoff Brief",
            f"**Thread ID:** `{meta.thread_id}`",
            f"**Original Agent:** {meta.source.agent} ({meta.source.model})",
            f"**Total Events:** {len(self.events)} ({len(user_msgs)} user turns, {len(tool_calls)} tool calls)",
            "",
            "## Initial Goal / Request",
        ]

        if user_msgs:
            first_user_text = user_msgs[0].content[0].data if user_msgs[0].content else "(No content)"
            # Truncate if too long
            if len(first_user_text) > 300:
                first_user_text = first_user_text[:300] + "..."
            lines.append(f"> {first_user_text.strip()}")
        else:
            lines.append("> (No user prompt recorded)")

        lines.append("")
        lines.append("## Last State & Assistant Response")
        if assistant_msgs:
            last_ast_text = assistant_msgs[-1].content[0].data if assistant_msgs[-1].content else "(No content)"
            if len(last_ast_text) > 400:
                last_ast_text = last_ast_text[:400] + "..."
            lines.append(f"{last_ast_text.strip()}")
        else:
            lines.append("(No assistant response recorded)")

        if errors:
            lines.append("")
            lines.append(f"⚠️ **Recent Errors ({len(errors)}):**")
            for err in errors[-3:]:
                err_text = err.content[0].data if err.content else (err.tool.output.raw if err.tool and err.tool.output else "Unknown error")
                lines.append(f"- `{err_text[:150]}`")

        lines.append("")
        lines.append("---")
        lines.append("*Generated automatically by ATF Agent SDK.*")
        return "\n".join(lines)

    def append_message(self, role: str, content: str) -> Event:
        """Appends a new conversational message event to the thread."""
        last_id = self.events[-1].event_id if self.events else None
        event = Event(
            event_id=f"evt_{len(self.events)}",
            parent_id=last_id,
            timestamp=datetime.now(timezone.utc),
            type="message",
            role=role,
            content=[ContentPart(type="text", data=content)]
        )
        self.events.append(event)
        self.metadata.updated_at = datetime.now(timezone.utc)
        
        if self.bundle_path:
            ATFBundleManager.save(self.bundle, self.bundle_path)
        return event

    def save(self, output_path: Optional[str] = None, workspace_root: Optional[str] = None):
        """Saves the thread bundle back to disk."""
        target_path = output_path or self.bundle_path
        if not target_path:
            raise ValueError("No output path specified and thread was not loaded from disk.")
        ATFBundleManager.save(self.bundle, target_path, workspace_root=workspace_root)
        self.bundle_path = target_path

def load(bundle_path: str) -> ATFThread:
    """Loads an ATF bundle file into an ATFThread instance."""
    bundle = ATFBundleManager.load(bundle_path)
    return ATFThread(bundle=bundle, bundle_path=bundle_path)

def create(thread_id: str, agent: str = "custom-agent", model: str = "generic-model", root_uri: str = "file:///") -> ATFThread:
    """Creates a new empty ATFThread instance."""
    now = datetime.now(timezone.utc)
    metadata = ThreadMetadata(
        thread_id=thread_id,
        created_at=now,
        updated_at=now,
        source=SourceMetadata(agent=agent, model=model),
        workspace=WorkspaceState(root_uri=root_uri)
    )
    bundle = ThreadBundle(metadata=metadata, events=[])
    return ATFThread(bundle=bundle)
