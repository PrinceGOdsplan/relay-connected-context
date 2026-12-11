import io
import json
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from relay import mcp_server


class MCPTests(unittest.TestCase):
    def test_initialize_and_list(self):
        reply = mcp_server.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}})
        self.assertEqual(reply["result"]["protocolVersion"], "2024-11-05")
        reply = mcp_server.handle({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        self.assertIn("report_progress", [tool["name"] for tool in reply["result"]["tools"]])

    def test_report_and_context_are_forwarded(self):
        with patch.object(mcp_server, "service_request", return_value={"ok": True}) as service:
            report = {"task_id": "t1", "summary": "Fixed test"}
            result = mcp_server.call_tool("report_progress", report)
            self.assertTrue(result["ok"])
            service.assert_called_with("POST", "/report", payload=report)
            mcp_server.call_tool("get_task_context", {"task_id": "t1"})
            service.assert_called_with("GET", "/context", query={"task_id": "t1"})
            mcp_server.call_tool("list_tasks", {})
            service.assert_called_with("GET", "/tasks")

    def test_service_failure_becomes_tool_error(self):
        request = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "report_progress", "arguments": {"task_id": "a"}}}
        reply = mcp_server.handle(request)
        self.assertTrue(reply["result"]["isError"])
        self.assertIn("summary", reply["result"]["content"][0]["text"])

    def test_stdio_has_only_jsonrpc_and_ignores_notifications(self):
        source = io.StringIO('{"jsonrpc":"2.0","method":"notifications/initialized"}\n{"jsonrpc":"2.0","id":1,"method":"ping"}\n')
        target = io.StringIO()
        with patch("sys.stdin", source), redirect_stdout(target):
            mcp_server.main()
        lines = target.getvalue().splitlines()
        self.assertEqual(len(lines), 1)
        self.assertEqual(json.loads(lines[0])["result"], {})

    def test_reject_nonlocal_service(self):
        with patch.dict("os.environ", {"RELAY_URL": "http://example.com", "RELAY_TOKEN": "abc"}):
            with self.assertRaisesRegex(ValueError, "localhost"):
                mcp_server.service_request("GET", "/context")


if __name__ == "__main__":
    unittest.main()
