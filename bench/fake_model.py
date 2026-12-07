"""A scripted stand-in for a model: an OpenAI-compatible endpoint that records what a harness sends.

For checking, without a model or a GPU, what a harness puts in its requests (system prompt, tool
definitions) and what its tools return. Every request body is saved as request-NN.json in --out.

The script, for requests that carry tools:
    1st: call the shell tool with a command that shows which shell it is
    2nd: call the first tool whose name contains --mcp-tool (if there is one) with --mcp-args
    then: answer "done"
Requests without tools (title generation and the like) get a one-word answer.

    python bench/fake_model.py --out DIR [--port 0] [--mcp-tool outline] [--mcp-args JSON] [--shell-command CMD]

Prints the port on the first line. Standard library only.
"""

import argparse
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

for _stream in (sys.stdout, sys.stderr):
    _stream.reconfigure(encoding="utf-8", errors="replace")

parser = argparse.ArgumentParser()
parser.add_argument("--out", required=True)
parser.add_argument("--port", type=int, default=0)
parser.add_argument("--mcp-tool", default="outline")
parser.add_argument("--mcp-args", default='{"file": "nollama.py", "match": "load_time"}')
parser.add_argument(
    "--shell-command",
    default='echo "zero=$0 bash=$BASH_VERSION ps=$PSVersionTable comspec=%COMSPEC%"; uname -a; pwd',
)
ARGS = parser.parse_args()
OUT = Path(ARGS.out)
OUT.mkdir(parents=True, exist_ok=True)
LOCK = threading.Lock()
COUNT = 0


def fill(schema, known):
    """Arguments for a tool: the known values, plus a placeholder for other required strings."""
    arguments = dict(known)
    for name in schema.get("required", []):
        arguments.setdefault(name, "probe")
    return arguments


def next_step(body):
    """Return ("call", tool name, arguments) or ("text", words) for this request."""
    tools = {tool["function"]["name"]: tool["function"] for tool in body.get("tools") or []}
    if not tools:
        return "text", "probe"
    results = sum(1 for message in body["messages"] if message.get("role") == "tool")
    shell = next((name for name in tools if name.lower() in {"bash", "shell"}), None)
    wanted = next((name for name in tools if ARGS.mcp_tool in name), None)
    steps = []
    if shell:
        steps.append((shell, {"command": ARGS.shell_command}))
    if wanted:
        steps.append((wanted, json.loads(ARGS.mcp_args)))
    if results < len(steps):
        name, known = steps[results]
        return "call", name, fill(tools[name].get("parameters") or {}, known)
    return "text", "done"


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        """Keep the console for the port line."""

    def do_GET(self):
        payload = json.dumps({"object": "list", "data": [{"id": "fake", "object": "model"}]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_POST(self):
        global COUNT
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        with LOCK:
            COUNT += 1
            number = COUNT
        (OUT / f"request-{number:02d}.json").write_text(
            json.dumps(body, indent=1, ensure_ascii=False), encoding="utf-8"
        )
        step = next_step(body)
        if step[0] == "call":
            call = {
                "index": 0,
                "id": f"call_{number}",
                "type": "function",
                "function": {"name": step[1], "arguments": json.dumps(step[2])},
            }
            delta, finish = {"role": "assistant", "tool_calls": [call]}, "tool_calls"
        else:
            delta, finish = {"role": "assistant", "content": step[1]}, "stop"
        base = {"id": f"fake-{number}", "object": "chat.completion.chunk", "created": 0, "model": body.get("model", "fake")}
        chunks = [
            {**base, "choices": [{"index": 0, "delta": delta, "finish_reason": None}]},
            {**base, "choices": [{"index": 0, "delta": {}, "finish_reason": finish}]},
            {**base, "choices": [], "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}},
        ]
        if not body.get("stream"):
            message = {"role": "assistant", "content": delta.get("content"), **({"tool_calls": [{k: v for k, v in call.items() if k != "index"}]} if step[0] == "call" else {})}
            payload = json.dumps({**base, "object": "chat.completion", "choices": [{"index": 0, "message": message, "finish_reason": finish}], "usage": chunks[2]["usage"]}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            return
        payload = "".join(f"data: {json.dumps(chunk)}\n\n" for chunk in chunks) + "data: [DONE]\n\n"
        encoded = payload.encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)


if __name__ == "__main__":
    with ThreadingHTTPServer(("127.0.0.1", ARGS.port), Handler) as server:
        print(server.server_port, flush=True)
        server.serve_forever()
