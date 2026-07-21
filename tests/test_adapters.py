import os
import shutil
import unittest
from pathlib import Path
from atf.core.bundle import ATFBundleManager
from atf.adapters.antigravity import AntigravityAdapter
from atf.adapters.claude import ClaudeCodeAdapter

class TestAdapters(unittest.TestCase):
    def setUp(self):
        self.fixtures_dir = Path("tests/fixtures")
        self.output_dir = Path("tests/output")
        self.output_dir.mkdir(parents=True, exist_ok=True)
        
        self.antigravity_atf_path = self.output_dir / "antigravity.atf"
        self.claude_atf_path = self.output_dir / "claude.atf"
        
        self.mock_workspace = self.output_dir / "mock_workspace"
        self.mock_workspace.mkdir(parents=True, exist_ok=True)
        
        # Create a mock file to snapshot
        with open(self.mock_workspace / "mock_file.py", "w") as f:
            f.write("print('mock file content')")

    def tearDown(self):
        if self.output_dir.exists():
            shutil.rmtree(self.output_dir)

    def test_antigravity_adapter_roundtrip(self):
        # 1. Convert to ATF
        # Antigravity adapter reads transcript.jsonl under .system_generated/logs/ inside the session dir.
        # So we construct a mock session directory structure.
        session_dir = self.output_dir / "antigravity_session"
        logs_dir = session_dir / ".system_generated" / "logs"
        logs_dir.mkdir(parents=True, exist_ok=True)
        
        # Copy fixture transcript to mock logs directory
        shutil.copy(
            self.fixtures_dir / "antigravity_transcript.jsonl",
            logs_dir / "transcript.jsonl"
        )
        
        # Run conversion
        output_path = AntigravityAdapter.to_atf(
            session_dir=str(session_dir),
            output_atf_path=str(self.antigravity_atf_path),
            workspace_root=str(self.mock_workspace)
        )
        
        self.assertTrue(os.path.exists(output_path))
        
        # 2. Verify schema and contents
        bundle = ATFBundleManager.load(output_path)
        self.assertEqual(bundle.metadata.source.agent, "antigravity")
        self.assertEqual(bundle.metadata.source.model, "Gemini 3.5 Flash")  # parsed from settings text!
        self.assertGreater(len(bundle.events), 0)
        
        # Check tool fanning structure
        tool_call_events = [e for e in bundle.events if e.type == "tool_call"]
        self.assertEqual(len(tool_call_events), 1)
        self.assertEqual(tool_call_events[0].tool.name, "atf.fs.list")
        
        # 3. Export back (round-trip)
        export_dir = self.output_dir / "antigravity_exported"
        AntigravityAdapter.from_atf(
            bundle_path=output_path,
            output_dir=str(export_dir)
        )
        
        exported_log = export_dir / ".system_generated" / "logs" / "transcript.jsonl"
        self.assertTrue(exported_log.exists())

    def test_claude_adapter_roundtrip(self):
        # 1. Convert to ATF
        output_path = ClaudeCodeAdapter.to_atf(
            session_dir=str(self.fixtures_dir / "claude_log.jsonl"),
            output_atf_path=str(self.claude_atf_path),
            workspace_root=str(self.mock_workspace)
        )
        
        self.assertTrue(os.path.exists(output_path))
        
        # 2. Verify schema and contents
        bundle = ATFBundleManager.load(output_path)
        self.assertEqual(bundle.metadata.source.agent, "claude-code")
        self.assertEqual(bundle.metadata.source.model, "claude-3-5-sonnet")
        self.assertGreater(len(bundle.events), 0)
        
        # Check token usage mapping
        self.assertEqual(bundle.events[-1].token_usage.total, 150)
        self.assertEqual(bundle.events[-1].token_usage.input, 100)
        self.assertEqual(bundle.events[-1].token_usage.output, 50)
        
        # Check tool mapping
        tool_call_events = [e for e in bundle.events if e.type == "tool_call"]
        self.assertEqual(len(tool_call_events), 1)
        self.assertEqual(tool_call_events[0].tool.name, "atf.fs.list")
        
        # 3. Export back (round-trip)
        export_dir = self.output_dir / "claude_exported"
        exported_path = ClaudeCodeAdapter.from_atf(
            bundle_path=output_path,
            output_dir=str(export_dir)
        )
        
        self.assertTrue(os.path.exists(exported_path))
        self.assertTrue(Path(exported_path).is_file())

if __name__ == "__main__":
    unittest.main()
