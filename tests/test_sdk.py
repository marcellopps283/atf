import unittest
from pathlib import Path
from datetime import datetime, timezone
import shutil
import json

from atf.sdk import create as create_atf, load as load_atf
from atf.mcp_server import ATFMcpServer
from atf.core.bundle import ATFBundleManager

class TestATFSdkAndMcp(unittest.TestCase):
    def setUp(self):
        self.output_dir = Path("tests/output_sdk")
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.bundle_path = str(self.output_dir / "test_sdk.atf")

    def tearDown(self):
        if self.output_dir.exists():
            shutil.rmtree(self.output_dir)

    def test_sdk_create_query_filter_handoff(self):
        thread = create_atf(thread_id="sdk-test-123", agent="antigravity", model="gemini-3.6-flash")
        
        # Append messages
        thread.append_message("user", "Hello, please refactor the database module.")
        thread.append_message("assistant", "I will inspect the database module now.")
        thread.append_message("user", "Ensure you check for SQL injection vulnerabilities.")
        
        thread.save(self.bundle_path)
        
        # Load back
        reloaded = load_atf(self.bundle_path)
        self.assertEqual(len(reloaded.events), 3)
        
        # Test filter for normal user messages (is_error=False)
        user_events = reloaded.filter(role="user", is_error=False)
        self.assertEqual(len(user_events), 2)
        
        # Test query
        matched = reloaded.query("SQL injection")
        self.assertEqual(len(matched), 1)
        self.assertIn("vulnerabilities", matched[0].content[0].data)
        
        # Test handoff brief generation
        brief = reloaded.generate_handoff_brief()
        self.assertIn("ATF Session Handoff Brief", brief)
        self.assertIn("gemini-3.6-flash", brief)
        self.assertIn("refactor the database module", brief)

    def test_mcp_server_tools(self):
        # Create bundle for MCP test
        thread = create_atf(thread_id="mcp-test-456", agent="claude-code", model="claude-3-5-sonnet")
        thread.append_message("user", "What is the secret API key format?")
        thread.append_message("assistant", "The key format is sk-proj-12345.")
        thread.save(self.bundle_path)

        server = ATFMcpServer()

        # 1. Test atf_info
        info_res, is_err = server.handle_tool_call("atf_info", {"bundle_path": self.bundle_path})
        self.assertFalse(is_err)
        self.assertIn("mcp-test-456", info_res)

        # 2. Test atf_recall
        recall_res, is_err = server.handle_tool_call("atf_recall", {"bundle_path": self.bundle_path, "query": "secret API"})
        self.assertFalse(is_err)
        self.assertIn("secret API key", recall_res)

        # 3. Test atf_remember
        remember_res, is_err = server.handle_tool_call("atf_remember", {
            "bundle_path": self.bundle_path,
            "message": "Remember to use environment variables for keys.",
            "role": "assistant"
        })
        self.assertFalse(is_err)
        self.assertIn("Successfully stored memory event", remember_res)

        # 4. Test atf_handoff
        handoff_res, is_err = server.handle_tool_call("atf_handoff", {"bundle_path": self.bundle_path})
        self.assertFalse(is_err)
        self.assertIn("ATF Session Handoff Brief", handoff_res)

        # 5. Test error return
        err_res, is_err = server.handle_tool_call("unknown_tool", {"bundle_path": self.bundle_path})
        self.assertTrue(is_err)
        self.assertIn("Unknown tool", err_res)

if __name__ == "__main__":
    unittest.main()
