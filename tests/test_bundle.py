import os
import unittest
from datetime import datetime, timezone
from pathlib import Path

from atf.core.models import (
    ThreadBundle, ThreadMetadata, SourceMetadata, WorkspaceState, VCSState,
    Event, ContentPart, ToolDetails, ThinkingDetails, TokenUsage
)
from atf.core.bundle import ATFBundleManager

class TestATFBundle(unittest.TestCase):
    def setUp(self):
        self.temp_bundle_path = "tests/temp_bundle.atf"
        self.workspace_dir = "tests/mock_workspace"
        os.makedirs(self.workspace_dir, exist_ok=True)
        
        # Create a mock file in workspace to snapshot
        self.mock_file_rel = "src/main.py"
        self.mock_file_abs = Path(self.workspace_dir) / self.mock_file_rel
        self.mock_file_abs.parent.mkdir(parents=True, exist_ok=True)
        with open(self.mock_file_abs, "w") as f:
            f.write("print('Hello from ATF snapshot!')")

    def tearDown(self):
        if os.path.exists(self.temp_bundle_path):
            os.remove(self.temp_bundle_path)
        if os.path.exists(self.mock_file_abs):
            os.remove(self.mock_file_abs)
        if os.path.exists(self.workspace_dir):
            import shutil
            shutil.rmtree(self.workspace_dir)

    def test_save_and_load_bundle(self):
        # Create dummy metadata
        metadata = ThreadMetadata(
            thread_id="test-uuid-1234",
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
            source=SourceMetadata(
                agent="test-agent",
                agent_version="1.0.0",
                model="test-model"
            ),
            workspace=WorkspaceState(
                root_uri="file:///c:/Users/marce/Desktop/test",
                vcs=VCSState(branch="main", commit="1234567890abcdef"),
                snapshots={self.mock_file_rel: "snapshot_main.py"}
            )
        )
        
        # Create events
        events = [
            # User Message
            Event(
                event_id="evt_001",
                timestamp=datetime.now(timezone.utc),
                type="message",
                role="user",
                content=[ContentPart(type="text", data="Read the main script")]
            ),
            # Assistant Tool Call
            Event(
                event_id="evt_002",
                parent_id="evt_001",
                timestamp=datetime.now(timezone.utc),
                type="tool_call",
                role="assistant",
                content=[],
                thinking=ThinkingDetails(content="I need to inspect main.py first."),
                tool=ToolDetails(
                    name="atf.fs.read",
                    call_id="tc_1",
                    arguments={"file_path": "src/main.py"}
                ),
                token_usage=TokenUsage(input=100, output=50, total=150)
            ),
            # Tool Result
            Event(
                event_id="evt_003",
                parent_id="evt_002",
                timestamp=datetime.now(timezone.utc),
                type="tool_result",
                role="tool",
                content=[ContentPart(type="text", data="print('Hello from ATF snapshot!')")],
                tool=ToolDetails(
                    name="atf.fs.read",
                    call_id="tc_1",
                    output={"raw": "print('Hello from ATF snapshot!')", "is_error": False}
                )
            )
        ]
        
        bundle = ThreadBundle(metadata=metadata, events=events)
        
        # Save bundle
        ATFBundleManager.save(bundle, self.temp_bundle_path, workspace_root=self.workspace_dir)
        
        # Load and verify
        loaded_bundle = ATFBundleManager.load(self.temp_bundle_path)
        
        self.assertEqual(loaded_bundle.metadata.thread_id, "test-uuid-1234")
        self.assertEqual(loaded_bundle.metadata.source.agent, "test-agent")
        self.assertEqual(loaded_bundle.metadata.workspace.vcs.branch, "main")
        self.assertEqual(len(loaded_bundle.events), 3)
        self.assertEqual(loaded_bundle.events[0].event_id, "evt_001")
        self.assertEqual(loaded_bundle.events[1].tool.name, "atf.fs.read")
        self.assertEqual(loaded_bundle.events[1].thinking.content, "I need to inspect main.py first.")
        self.assertEqual(loaded_bundle.events[1].token_usage.total, 150)
        self.assertEqual(loaded_bundle.events[2].content[0].data, "print('Hello from ATF snapshot!')")
        
        # Verify snapshot retrieval
        snapshot_bytes = ATFBundleManager.get_snapshot_content(self.temp_bundle_path, "snapshot_main.py")
        self.assertEqual(snapshot_bytes.decode('utf-8'), "print('Hello from ATF snapshot!')")

    def test_append_event_preserves_snapshots(self):
        # 1. Create bundle with snapshot
        metadata = ThreadMetadata(
            thread_id="test-append-uuid",
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
            source=SourceMetadata(agent="test", model="test"),
            workspace=WorkspaceState(
                root_uri="file:///c:/Users/marce/Desktop/test",
                snapshots={self.mock_file_rel: "snapshot_main.py"}
            )
        )
        bundle = ThreadBundle(metadata=metadata, events=[
            Event(
                event_id="evt_001",
                timestamp=datetime.now(timezone.utc),
                type="message",
                role="user",
                content=[ContentPart(type="text", data="First message")]
            )
        ])
        ATFBundleManager.save(bundle, self.temp_bundle_path, workspace_root=self.workspace_dir)

        # 2. Append event without workspace_root
        new_event = Event(
            event_id="evt_002",
            parent_id="evt_001",
            timestamp=datetime.now(timezone.utc),
            type="message",
            role="assistant",
            content=[ContentPart(type="text", data="Second message")]
        )
        ATFBundleManager.append_event(self.temp_bundle_path, new_event)

        # 3. Reload and verify event appended AND snapshot preserved!
        reloaded = ATFBundleManager.load(self.temp_bundle_path)
        self.assertEqual(len(reloaded.events), 2)
        self.assertEqual(reloaded.events[1].event_id, "evt_002")

        snapshot_content = ATFBundleManager.get_snapshot_content(self.temp_bundle_path, "snapshot_main.py")
        self.assertEqual(snapshot_content.decode('utf-8'), "print('Hello from ATF snapshot!')")

if __name__ == "__main__":
    unittest.main()
