"""A small MCP server (stdio) that outlines Python code, for the experiment in BENCH.md.

Three read-only tools over the Python files under a root directory:

    outline   list the classes and functions of one file with their line ranges
    function  return the source of one function, method or class, with line numbers
    callers   list the places that call a name

Files are parsed again on every call, so answers follow edits made during a task.
Standard library only.

    python bench/outline_server.py [--root DIR]      (default: the current directory)
"""

import ast
import json
import sys
from pathlib import Path

for _stream in (sys.stdout, sys.stderr):
    _stream.reconfigure(encoding="utf-8", errors="replace", newline="\n")
sys.stdin.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(sys.argv[sys.argv.index("--root") + 1] if "--root" in sys.argv else ".").resolve()
SKIPPED_DIRS = {"node_modules", "__pycache__", "venv", "env", "build", "dist", "site-packages"}
DEFS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
MAX_BODIES = 3
MAX_CLASS_LINES = 150  # A class longer than this comes back as a summary.
MAX_CLASS_HEAD = 40
MAX_CALL_SITES = 200

FILE = {"type": "string", "description": "Path of a Python file, relative to the project root."}
TOOLS = [
    {
        "name": "outline",
        "description": (
            "List the classes, functions and methods of one Python file with their line ranges, "
            "in file order. Cheaper than reading the file. Pass --match to keep only names that "
            "contain a text."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "file": FILE,
                "match": {
                    "type": "string",
                    "description": "Keep only names containing this text (case-insensitive).",
                },
            },
            "required": ["file"],
        },
    },
    {
        "name": "function",
        "description": (
            "Return the source of one function, method or class with line numbers. "
            "The name is as outline prints it: 'load_model' or 'Slot.reload'. "
            "A long class comes back as its opening lines and a list of its methods."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "file": FILE,
                "name": {
                    "type": "string",
                    "description": "Function, method or class name; 'Class.method' if ambiguous.",
                },
            },
            "required": ["file", "name"],
        },
    },
    {
        "name": "callers",
        "description": (
            "List every call of a function or method name: file, line, the enclosing function "
            "and the source line. Searches all Python files under the project root, or one file."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {
                    "type": "string",
                    "description": "The bare name called, for example 'reload' (not 'Slot.reload').",
                },
                "file": {**FILE, "description": "Search only this file. Default: all files."},
            },
            "required": ["name"],
        },
    },
]
for _tool in TOOLS:
    _tool["annotations"] = {"readOnlyHint": True}


class ToolError(Exception):
    """A message for the model; becomes a tool result with isError."""


def resolve(file):
    """Return the path of a file argument, refusing anything outside the root."""
    if not isinstance(file, str) or not file:
        raise ToolError("'file' must be a path relative to the project root.")
    path = (ROOT / file).resolve()
    if not path.is_relative_to(ROOT):
        raise ToolError(f"{file} is outside the project root.")
    if not path.is_file():
        raise ToolError(f"No such file: {file}")
    return path


def parse(path):
    """Return (tree, lines) for a Python file."""
    text = path.read_text(encoding="utf-8", errors="replace")
    try:
        return ast.parse(text), text.splitlines()
    except SyntaxError as exc:
        raise ToolError(
            f"{path.relative_to(ROOT).as_posix()} does not parse: {exc.msg} at line {exc.lineno}"
        ) from exc


def definitions(tree):
    """Yield (qualified name, depth, node) for every class and function, in file order."""

    def walk(node, prefix, depth):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, DEFS):
                name = prefix + child.name
                yield name, depth, child
                yield from walk(child, name + ".", depth + 1)
            else:
                yield from walk(child, prefix, depth)

    yield from walk(tree, "", 0)


def first_line(node):
    """Line where a definition starts, counting its decorators."""
    return min([node.lineno, *(d.lineno for d in node.decorator_list)])


def signature(node):
    if isinstance(node, ast.ClassDef):
        bases = ", ".join(ast.unparse(base) for base in node.bases)
        return f"class {node.name}({bases})" if bases else f"class {node.name}"
    keyword = "async def" if isinstance(node, ast.AsyncFunctionDef) else "def"
    return f"{keyword} {node.name}({ast.unparse(node.args)})"


def tool_outline(args):
    tree, lines = parse(resolve(args.get("file")))
    wanted = str(args.get("match") or "").lower()
    out = []
    for name, depth, node in definitions(tree):
        if wanted and wanted not in name.lower():
            continue
        indent = "" if wanted else "  " * depth
        label = name if wanted else signature(node)
        out.append(f"{first_line(node):>5}-{node.end_lineno:<5} {indent}{label}")
    if not out:
        return "No classes or functions" + (f" matching '{wanted}'." if wanted else ".")
    return "\n".join([f"{args['file']}: {len(lines)} lines, {len(out)} definitions", *out])


def class_summary(file, name, node, lines):
    """A long class as its opening lines and a list of its members, not its whole body.

    Why: DeviceSlot in NoLlama is 1,020 lines; returning it whole costs what the tool exists to save.
    """
    start = first_line(node)
    members = [child for child in node.body if isinstance(child, DEFS)]
    head_end = min([first_line(member) for member in members] + [node.end_lineno + 1]) - 1
    head_end = min(head_end, start + MAX_CLASS_HEAD - 1)
    head = "\n".join(f"{number:>5}: {line}" for number, line in enumerate(lines[start - 1 : head_end], start))
    listing = "\n".join(
        f"{first_line(member):>5}-{member.end_lineno:<5} {name}.{member.name}" for member in members
    )
    return (
        f"{file}:{start}-{node.end_lineno}  {name}  ({node.end_lineno - start + 1} lines; too long to return whole)\n"
        f"{head}\n\nMembers, {len(members)}. Ask for one by its full name, for example {name}.{members[0].name if members else '...'}:\n"
        f"{listing}"
    )


def tool_function(args):
    wanted = args.get("name")
    if not isinstance(wanted, str) or not wanted:
        raise ToolError("'name' must be a function, method or class name.")
    tree, lines = parse(resolve(args.get("file")))
    found = list(definitions(tree))
    matches = [(n, node) for n, _, node in found if n == wanted]
    if not matches:
        matches = [(n, node) for n, _, node in found if n.rsplit(".", 1)[-1] == wanted]
    if not matches:
        near = [n for n, _, _ in found if wanted.lower() in n.lower()][:20]
        hint = " Similar: " + ", ".join(near) if near else " Run outline to see the names."
        raise ToolError(f"No definition named '{wanted}' in {args['file']}.{hint}")
    if len(matches) > MAX_BODIES:
        listing = "\n".join(f"{first_line(node):>5}-{node.end_lineno:<5} {n}" for n, node in matches)
        raise ToolError(f"'{wanted}' matches {len(matches)} definitions; give the full name:\n{listing}")
    parts = []
    for name, node in matches:
        start = first_line(node)
        if isinstance(node, ast.ClassDef) and node.end_lineno - start >= MAX_CLASS_LINES:
            parts.append(class_summary(args["file"], name, node, lines))
            continue
        body = "\n".join(
            f"{number:>5}: {line}"
            for number, line in enumerate(lines[start - 1 : node.end_lineno], start)
        )
        parts.append(f"{args['file']}:{start}-{node.end_lineno}  {name}\n{body}")
    return "\n\n".join(parts)


def python_files():
    for path in sorted(ROOT.rglob("*.py")):
        parts = path.relative_to(ROOT).parts[:-1]
        if not any(part.startswith(".") or part in SKIPPED_DIRS for part in parts):
            yield path


def tool_callers(args):
    wanted = args.get("name")
    if not isinstance(wanted, str) or not wanted:
        raise ToolError("'name' must be the name that is called.")
    wanted = wanted.rsplit(".", 1)[-1]
    paths = [resolve(args["file"])] if args.get("file") else list(python_files())
    out, unparsed = [], []
    for path in paths:
        shown = path.relative_to(ROOT).as_posix()
        try:
            tree, lines = parse(path)
        except ToolError:
            unparsed.append(shown)
            continue
        owner = {}
        for name, _, node in definitions(tree):
            for inner in ast.walk(node):
                owner[inner] = name  # Later, deeper definitions overwrite outer ones.
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            called = node.func
            name = getattr(called, "attr", None) or getattr(called, "id", None)
            if name == wanted:
                where = owner.get(node, "<module>")
                out.append((shown, node.lineno, f"{shown}:{node.lineno}  in {where}:  {lines[node.lineno - 1].strip()}"))
    out.sort()
    text = [line for _, _, line in out[:MAX_CALL_SITES]]
    if not text:
        text = [f"No calls of '{wanted}' found in {len(paths) - len(unparsed)} file(s)."]
    elif len(out) > MAX_CALL_SITES:
        text.append(f"... {len(out) - MAX_CALL_SITES} more; pass --file to narrow.")
    if unparsed:
        text.append("Skipped (do not parse): " + ", ".join(unparsed))
    return "\n".join(text)


HANDLERS = {"outline": tool_outline, "function": tool_function, "callers": tool_callers}


def call_tool(params):
    handler = HANDLERS.get(params.get("name"))
    if handler is None:
        raise KeyError(f"unknown tool: {params.get('name')}")
    arguments = params.get("arguments") or {}
    try:
        text, failed = handler(arguments), False
    except ToolError as exc:
        text, failed = str(exc), True
    # The newline is for arm B: mcpfs prints a text result exactly as it arrives.
    return {"content": [{"type": "text", "text": text + "\n"}], "isError": failed}


def dispatch(method, params):
    if method == "initialize":
        return {
            "protocolVersion": params.get("protocolVersion", "2025-06-18"),
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "outline", "version": "1"},
            "instructions": "Outline, read and cross-reference Python code without paging files.",
        }
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools": TOOLS}
    if method == "tools/call":
        return call_tool(params)
    raise KeyError(f"method not found: {method}")


def main():
    for line in sys.stdin:
        if not line.strip():
            continue
        request = json.loads(line)
        if "id" not in request or "method" not in request:
            continue  # A notification, or a reply to something this server never asks.
        reply = {"jsonrpc": "2.0", "id": request["id"]}
        try:
            reply["result"] = dispatch(request["method"], request.get("params") or {})
        except KeyError as exc:
            reply["error"] = {"code": -32601, "message": str(exc.args[0])}
        except Exception as exc:  # Keep serving; one bad call must not end the session.
            reply["error"] = {"code": -32603, "message": f"{type(exc).__name__}: {exc}"}
        print(json.dumps(reply, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
