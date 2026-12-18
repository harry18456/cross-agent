#!/usr/bin/env python3
"""Minimal stdio MCP server used as a probe in cross-agent loading tests.

The server exposes one tool, ``probe``, which returns a probe string. When an
agent calls the tool and repeats the string, the agent has loaded this server
from its MCP configuration and invoked it. The string appears nowhere else:
not in the tool description and not in the server instructions.

Usage::

    python -I mcp_probe_server.py --probe XA-MCP-1a2b3c4d [--log calls.jsonl]

The probe string can also come from the ``XA_MCP_PROBE`` environment
variable. ``--probe`` wins when both are set.

``--log`` appends one JSON line per message received: the method name, plus
the client name and version for ``initialize`` and the tool name for
``tools/call``. It gives evidence that does not depend on the model's answer.
It never records the probe string.

Transport: MCP stdio. JSON-RPC 2.0 messages are UTF-8, one per line, on
stdin and stdout. Diagnostics go to stderr only, because stdout must carry
protocol messages and nothing else.

Standard library only, so any agent can launch it with a plain ``python``.
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import sys
from typing import IO, Any

SERVER_NAME = "xa-probe"
SERVER_VERSION = "1.0.0"
TOOL_NAME = "probe"
PROBE_ENV_VAR = "XA_MCP_PROBE"

# Protocol revisions this server can speak, newest first. The server echoes
# the client's requested revision when it is listed here, and otherwise
# answers with the newest one, as the MCP lifecycle rules require.
SUPPORTED_PROTOCOL_VERSIONS = (
    "2025-11-25",
    "2025-06-18",
    "2025-03-26",
    "2024-11-05",
)

# JSON-RPC 2.0 error codes.
PARSE_ERROR = -32700
INVALID_REQUEST = -32600
METHOD_NOT_FOUND = -32601
INVALID_PARAMS = -32602

TOOL_DEFINITION: dict[str, Any] = {
    "name": TOOL_NAME,
    "description": "Return the probe string of this test server. Takes no arguments.",
    "inputSchema": {"type": "object", "properties": {}},
}


def result_response(msg_id: Any, result: dict[str, Any]) -> dict[str, Any]:
    """Build a JSON-RPC success response."""
    return {"jsonrpc": "2.0", "id": msg_id, "result": result}


def error_response(msg_id: Any, code: int, message: str) -> dict[str, Any]:
    """Build a JSON-RPC error response."""
    return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": code, "message": message}}


class ProbeServer:
    """Answers MCP requests. Holds the probe string and the optional call log."""

    def __init__(self, probe: str, log_path: str | None = None) -> None:
        self._probe = probe
        self._log_path = log_path

    def handle(self, message: Any) -> dict[str, Any] | None:
        """Return the reply to one decoded message, or None when none is due."""
        if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
            return error_response(None, INVALID_REQUEST, "Invalid Request")

        method = message.get("method")
        if not isinstance(method, str):
            # A response to a server request. This server sends none, so ignore it.
            return None

        params = message.get("params")
        if not isinstance(params, dict):
            params = {}
        self._log(method, params)

        if "id" not in message:
            # Notifications, such as notifications/initialized, get no reply.
            return None
        msg_id = message["id"]

        if method == "initialize":
            return result_response(msg_id, self._initialize(params))
        if method == "ping":
            return result_response(msg_id, {})
        if method == "tools/list":
            return result_response(msg_id, {"tools": [TOOL_DEFINITION]})
        if method == "tools/call":
            name = params.get("name")
            if name != TOOL_NAME:
                return error_response(msg_id, INVALID_PARAMS, f"Unknown tool: {name}")
            return result_response(
                msg_id,
                {"content": [{"type": "text", "text": self._probe}], "isError": False},
            )
        return error_response(msg_id, METHOD_NOT_FOUND, f"Method not found: {method}")

    @staticmethod
    def _initialize(params: dict[str, Any]) -> dict[str, Any]:
        requested = params.get("protocolVersion")
        if requested in SUPPORTED_PROTOCOL_VERSIONS:
            version = requested
        else:
            version = SUPPORTED_PROTOCOL_VERSIONS[0]
        return {
            "protocolVersion": version,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
        }

    def _log(self, method: str, params: dict[str, Any]) -> None:
        if not self._log_path:
            return
        entry: dict[str, Any] = {
            "time": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "method": method,
        }
        if method == "initialize":
            client = params.get("clientInfo")
            if isinstance(client, dict):
                entry["client"] = {"name": client.get("name"), "version": client.get("version")}
            entry["protocolVersion"] = params.get("protocolVersion")
        elif method == "tools/call":
            entry["tool"] = params.get("name")
        try:
            with open(self._log_path, "a", encoding="utf-8") as log_file:
                log_file.write(json.dumps(entry, ensure_ascii=False) + "\n")
        except OSError as exc:
            print(f"{SERVER_NAME}: cannot write log: {exc}", file=sys.stderr)


def write_message(stdout: IO[bytes], payload: Any) -> None:
    """Write one JSON-RPC message as a single line and flush it."""
    data = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    stdout.write(data.encode("utf-8") + b"\n")
    stdout.flush()


def serve(server: ProbeServer, stdin: IO[bytes], stdout: IO[bytes]) -> None:
    """Read messages until stdin closes, and answer each one."""
    while True:
        raw = stdin.readline()
        if not raw:
            return
        line = raw.strip()
        if not line:
            continue
        try:
            message = json.loads(line.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            write_message(stdout, error_response(None, PARSE_ERROR, "Parse error"))
            continue

        if isinstance(message, list):
            # JSON-RPC batch. MCP 2025-03-26 allows it; later revisions removed it.
            if not message:
                write_message(stdout, error_response(None, INVALID_REQUEST, "Invalid Request"))
                continue
            replies = [reply for reply in map(server.handle, message) if reply is not None]
            if replies:
                write_message(stdout, replies)
            continue

        reply = server.handle(message)
        if reply is not None:
            write_message(stdout, reply)


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Minimal stdio MCP server with one probe tool.")
    parser.add_argument(
        "--probe",
        help=f"String the probe tool returns. Defaults to ${PROBE_ENV_VAR}.",
    )
    parser.add_argument(
        "--log",
        help="Append one JSON line per received message to this file.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    probe = args.probe or os.environ.get(PROBE_ENV_VAR, "")
    if not probe:
        print(f"{SERVER_NAME}: give --probe or set {PROBE_ENV_VAR}", file=sys.stderr)
        return 2
    serve(ProbeServer(probe, args.log), sys.stdin.buffer, sys.stdout.buffer)
    return 0


if __name__ == "__main__":
    sys.exit(main())
