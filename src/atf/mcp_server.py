import sys
import json
import logging
from typing import Dict, Any, List, Optional, Tuple
from pathlib import Path

from .sdk import load as load_atf, ATFThread
from .core.bundle import ATFBundleManager

# Configure logging to stderr so stdout remains clean for JSON-RPC
logging.basicConfig(stream=sys.stderr, level=logging.INFO, format="[ATF-MCP] %(message)s")
logger = logging.getLogger("atf.mcp")

TOOLS_DEFINITIONS = [
    {
        "name": "atf_recall",
        "description": "Searches and retrieves relevant events and facts from an Agent Thread Format (ATF) session memory bundle.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "bundle_path": {
                    "type": "string",
                    "description": "Path to the .atf session bundle file."
                },
                "query": {
                    "type": "string",
                    "description": "Search keyword or topic to locate in the session history."
                }
            },
            "required": ["bundle_path", "query"]
        }
    },
    {
        "name": "atf_remember",
        "description": "Appends a new observation, decision, or message into an Agent Thread Format (ATF) session bundle.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "bundle_path": {
                    "type": "string",
                    "description": "Path to the .atf session bundle file."
                },
                "message": {
                    "type": "string",
                    "description": "Content or observation text to store in memory."
                },
                "role": {
                    "type": "string",
                    "enum": ["user", "assistant", "system"],
                    "default": "assistant",
                    "description": "Role associated with the memory entry."
                }
            },
            "required": ["bundle_path", "message"]
        }
    },
    {
        "name": "atf_handoff",
        "description": "Generates a structured Markdown handoff briefing summarizing session state, key decisions, and errors for context handoff.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "bundle_path": {
                    "type": "string",
                    "description": "Path to the .atf session bundle file."
                }
            },
            "required": ["bundle_path"]
        }
    },
    {
        "name": "atf_info",
        "description": "Summarizes metadata, turn count, model, token usage, and snapshots for an ATF bundle.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "bundle_path": {
                    "type": "string",
                    "description": "Path to the .atf session bundle file."
                }
            },
            "required": ["bundle_path"]
        }
    }
]

class ATFMcpServer:
    """
    Standard Model Context Protocol (MCP) stdio server for ATF session memory.
    """
    def handle_tool_call(self, name: str, arguments: Dict[str, Any]) -> Tuple[str, bool]:
        """
        Executes an MCP tool call and returns a tuple (result_text, is_error).
        """
        bundle_path = arguments.get("bundle_path", "")
        if not bundle_path or not Path(bundle_path).exists():
            return f"Error: ATF bundle path '{bundle_path}' not found.", True

        try:
            thread = load_atf(bundle_path)

            if name == "atf_recall":
                query = arguments.get("query", "")
                events = thread.query(query)
                if not events:
                    return f"No events matching query '{query}' found in bundle.", False
                results = []
                for e in events[:15]: # Cap output
                    content = e.content[0].data if e.content else ""
                    results.append(f"[{e.timestamp.strftime('%H:%M:%S')}] {e.role.upper()} ({e.type}): {content[:200]}")
                return f"Found {len(events)} matching event(s):\n" + "\n".join(results), False

            elif name == "atf_remember":
                message = arguments.get("message", "")
                role = arguments.get("role", "assistant")
                event = thread.append_message(role=role, content=message)
                return f"Successfully stored memory event '{event.event_id}' in ATF bundle: {bundle_path}", False

            elif name == "atf_handoff":
                return thread.generate_handoff_brief(), False

            elif name == "atf_info":
                meta = thread.metadata
                events = thread.events
                user_turns = sum(1 for e in events if e.role == "user")
                tool_calls = sum(1 for e in events if e.type == "tool_call")
                return (
                    f"=== ATF Bundle Info ===\n"
                    f"Thread ID:    {meta.thread_id}\n"
                    f"Agent Source: {meta.source.agent} ({meta.source.model})\n"
                    f"Created At:   {meta.created_at}\n"
                    f"Total Events: {len(events)} ({user_turns} user turns, {tool_calls} tool calls)\n"
                    f"Snapshots:    {len(meta.workspace.snapshots)} files packaged\n"
                ), False

            else:
                return f"Unknown tool: {name}", True

        except Exception as e:
            logger.error(f"Tool execution failed: {e}")
            return f"Error executing tool '{name}': {str(e)}", True

    def run_stdio(self):
        """Runs the JSON-RPC stdio server loop listening on stdin."""
        logger.info("Starting ATF MCP Server (stdio)...")
        while True:
            try:
                line = sys.stdin.readline()
                if not line:
                    break
                line = line.strip()
                if not line:
                    continue
                
                request = json.loads(line)
                req_id = request.get("id")
                method = request.get("method")
                params = request.get("params", {})

                if method == "initialize":
                    response = {
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "result": {
                            "protocolVersion": "2024-11-05",
                            "capabilities": {
                                "tools": {}
                            },
                            "serverInfo": {
                                "name": "atf-mcp-server",
                                "version": "0.1.0"
                            }
                        }
                    }
                elif method == "notifications/initialized":
                    continue
                elif method == "tools/list":
                    response = {
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "result": {
                            "tools": TOOLS_DEFINITIONS
                        }
                    }
                elif method == "tools/call":
                    tool_name = params.get("name")
                    arguments = params.get("arguments", {})
                    result_text, is_error = self.handle_tool_call(tool_name, arguments)
                    
                    result_payload: Dict[str, Any] = {
                        "content": [
                            {
                                "type": "text",
                                "text": result_text
                            }
                        ]
                    }
                    if is_error:
                        result_payload["isError"] = True

                    response = {
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "result": result_payload
                    }
                else:
                    response = {
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "error": {
                            "code": -32601,
                            "message": f"Method not found: {method}"
                        }
                    }

                sys.stdout.write(json.dumps(response) + "\n")
                sys.stdout.flush()

            except json.JSONDecodeError:
                logger.error("Received malformed JSON on stdin.")
            except Exception as e:
                logger.error(f"Unexpected error in stdio server loop: {e}")

def main():
    server = ATFMcpServer()
    server.run_stdio()

if __name__ == "__main__":
    main()
