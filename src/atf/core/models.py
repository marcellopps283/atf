from datetime import datetime
from typing import Dict, List, Optional, Any, Union, Literal
from pydantic import BaseModel, Field, model_validator, field_validator

from .utils import logger

class VCSState(BaseModel):
    type: str = "git"
    branch: Optional[str] = None
    commit: Optional[str] = None

class WorkspaceState(BaseModel):
    root_uri: str
    vcs: Optional[VCSState] = None
    snapshots: Dict[str, str] = Field(default_factory=dict)  # Maps relative filepath -> local snapshot path in bundle

class SourceMetadata(BaseModel):
    agent: str
    agent_version: Optional[str] = None
    model: str
    converter: Optional[str] = None

class ThreadMetadata(BaseModel):
    atf_version: str = "0.1.0"
    thread_id: str
    created_at: datetime
    updated_at: datetime
    source: SourceMetadata
    workspace: WorkspaceState
    variables: Dict[str, Any] = Field(default_factory=dict)

    @field_validator("atf_version")
    @classmethod
    def validate_semver(cls, v: str) -> str:
        parts = v.split(".")
        if len(parts) != 3 or not all(p.isdigit() for p in parts):
            raise ValueError("atf_version must follow semantic versioning (e.g., '0.1.0')")
        return v

class ContentPart(BaseModel):
    type: Literal["text", "code", "image", "file_ref", "diff"]
    data: str
    language: Optional[str] = None
    media_type: Optional[str] = None

class ToolOutput(BaseModel):
    raw: str
    is_error: bool = False
    exit_code: Optional[int] = None

class ToolDetails(BaseModel):
    name: str
    call_id: str
    arguments: Dict[str, Any] = Field(default_factory=dict)
    output: Optional[ToolOutput] = None
    duration_ms: Optional[int] = None
    status: Optional[Literal["success", "error", "timeout"]] = None

class ThinkingDetails(BaseModel):
    content: str
    redacted: bool = False

class TokenUsage(BaseModel):
    input: Optional[int] = None
    output: Optional[int] = None
    total: Optional[int] = None
    cache_creation_input_tokens: Optional[int] = None
    cache_read_input_tokens: Optional[int] = None

class Event(BaseModel):
    event_id: str
    parent_id: Optional[str] = None
    timestamp: datetime
    type: Literal["message", "tool_call", "tool_result", "thinking", "artifact", "system", "error"]
    role: Literal["user", "assistant", "system", "tool"]
    content: List[ContentPart] = Field(default_factory=list)
    tool: Optional[ToolDetails] = None
    thinking: Optional[ThinkingDetails] = None
    token_usage: Optional[TokenUsage] = None
    duration_ms: Optional[int] = None
    extensions: Dict[str, Any] = Field(default_factory=dict)

class ThreadBundle(BaseModel):
    metadata: ThreadMetadata
    events: List[Event] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_dag(self) -> "ThreadBundle":
        # Build adjacency list to check for cycles and orphans
        event_ids = {e.event_id for e in self.events}
        parent_map = {}
        children_map = {}
        
        for e in self.events:
            parent_id = e.parent_id
            if parent_id:
                if parent_id not in event_ids:
                    # Parent doesn't exist in thread (orphan reference)
                    # We log it but do not strictly crash during parsing to remain tolerant of partial sessions.
                    logger.warning(f"Orphan parent reference '{parent_id}' in event '{e.event_id}'")
                parent_map[e.event_id] = parent_id
                children_map.setdefault(parent_id, []).append(e.event_id)

        # Detect cycles using DFS (Depth-First Search)
        visited = {}  # state: 1=visiting, 2=visited
        
        def dfs(node_id: str):
            visited[node_id] = 1  # visiting
            parent = parent_map.get(node_id)
            if parent:
                if visited.get(parent) == 1:
                    raise ValueError(f"Cycle detected in Event DAG involving node: {node_id}")
                if visited.get(parent) != 2:
                    dfs(parent)
            visited[node_id] = 2  # visited

        for node_id in event_ids:
            if visited.get(node_id) != 2:
                dfs(node_id)
                
        return self
