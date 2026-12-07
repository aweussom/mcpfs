"""Run the BENCH.md experiment: OpenCode on the NoLlama bug tasks, natively, on Windows or Linux (WSL).

The outline tools reach the model in one of these ways, the "arm":

    A  outline_server.py is an MCP server configured in OpenCode (native tool calls; Code Mode on 2.x)
    B  mcpfs-dirfs writes the server into <tree>/mcp as ordinary files (this branch; Windows and Linux)
    F  upstream's mcpfs-fusefs mounts the server at <tree>/mcp (Linux only)
    N  no outline tools and no hint: the control

A port of the sister project's box-5090/run-native.sh. Per attempt: a fresh NoLlama tree at the
task's commit, OpenCode with a 900 s limit, then the task's hidden test. One JSON row per attempt
is appended to --out. The arm that goes first rotates within each task, so drift in the model
server touches all alike. One attempt runs at a time.

    python bench/run_bench.py --self-check
    python bench/run_bench.py --out results.jsonl --seat NAME --url http://HOST:PORT --model ID \
        --context 65536 --attempts 5 [--arm A,B,N] [--hint] [--tasks NAME ...] [--api-key-env VAR]

--self-check needs no model: every task must fail on the untouched tree and pass with the owner's
fix applied. Run it once before a round. Host addresses and keys are never written to the rows.
On Linux the defaults point at the Windows checkouts through /mnt/c, at ~/nollama-venv and at
~/opencode-1.18.30/opencode.
"""

import argparse
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

for _stream in (sys.stdout, sys.stderr):
    _stream.reconfigure(encoding="utf-8", errors="replace")

WINDOWS = os.name == "nt"
HERE = Path(__file__).resolve().parent
REPO = HERE.parent
DEVEL = Path(r"C:\devel\aweussom\python") if WINDOWS else Path("/mnt/c/devel/aweussom/python")
SISTER = DEVEL / "cloud-and-local-coding-harness"
NOLLAMA = DEVEL / "NoLlama"
EXE = ".exe" if WINDOWS else ""
ARM_B_LINE = (
    "\n\nCode-reading tools for this project are commands in the directory `mcp/tools/` "
    "(`outline`, `function`, `callers`); run one with `--help` to see its options.\n"
)

# --hint: the same sentence in every arm with tools, then one sentence saying where they are in this arm.
HINT = (
    "\n\nCode-outline tools are available for this project: `outline` lists a file's functions with their "
    "line ranges, `function` returns one function by name, `callers` lists the places that call a name. "
    "Use them instead of paging through `nollama.py`, which is several thousand lines long. "
)
HINT_A = "They are in your tool list as `outline_outline`, `outline_function` and `outline_callers`.\n"
HINT_B = (
    "They are Bash scripts in the directory `mcp/tools/`. Run them directly, for example "
    "`mcp/tools/function --file nollama.py --name DeviceSlot.load`; `--help` shows a tool's options.\n"
)
# OpenCode 2.x offers MCP tools only inside its `execute` tool (Code Mode), not as tool definitions.
HINT_A_V2 = (
    "Call them as JavaScript inside the `execute` tool, for example "
    "`return await tools.outline.function({file: \"nollama.py\", name: \"DeviceSlot.load\"})`.\n"
)
ARM_SETS = {"both": "A,B", "all": "A,B,N" if WINDOWS else "A,F,N"}

parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
parser.add_argument("--self-check", action="store_true")
parser.add_argument("--out")
parser.add_argument("--seat")
parser.add_argument("--url", help="model server without /v1")
parser.add_argument("--model")
parser.add_argument("--context", type=int, default=65536)
parser.add_argument("--output-limit", type=int, default=16384)
parser.add_argument("--attempts", type=int, default=5)
parser.add_argument("--arm", default="both", help="arms, comma-separated, from A B F N; or both (A,B) or all (A,B,N; on Linux A,F,N)")
parser.add_argument("--hint", action="store_true", help="tell the model in the task text, in every arm with tools, to use them")
parser.add_argument("--tasks", nargs="*")
parser.add_argument("--opencode", help="path to the opencode binary (default: the installed 1.18.30)")
parser.add_argument("--opencode2", help="path to an OpenCode 2.x binary; its run command takes other flags")
parser.add_argument("--api-key-env", help="name of the environment variable holding the API key")
parser.add_argument("--agent-timeout", type=int, default=900)
parser.add_argument("--work", default=str(Path.home() / "mcpfs-bench-runs"))
parser.add_argument("--tasks-dir", default=str(SISTER / "tasks" / "nollama"))
parser.add_argument("--nollama", default=str(NOLLAMA), help="NoLlama git checkout holding the task commits")
parser.add_argument("--venv", help="virtual environment with the task image's packages")
parser.add_argument("--git-bash", default=r"C:\Program Files\Git\bin\bash.exe", help="Windows only")
parser.add_argument("--dirfs", default=str(REPO / "target" / "debug" / f"mcpfs-dirfs{EXE}"))
parser.add_argument("--fusefs", default=str(REPO / "target" / "debug" / "mcpfs-fusefs"))
ARGS = parser.parse_args()

TASKS_DIR = Path(ARGS.tasks_dir)
if ARGS.venv:
    VENV = Path(ARGS.venv)
else:
    VENV = Path(ARGS.nollama) / "venv" if WINDOWS else Path.home() / "nollama-venv"
VENV_BIN = VENV / ("Scripts" if WINDOWS else "bin")
VENV_PYTHON = VENV_BIN / f"python{EXE}"
BASH = ARGS.git_bash if WINDOWS else "bash"
OUTLINE = HERE / "outline_server.py"
HARNESS = "opencode"
# The checkouts under /mnt/c belong to the Windows user, which git in WSL refuses without this.
GIT = ["git"] if WINDOWS else ["git", "-c", "safe.directory=*"]


def child_env(extra=None):
    """The environment for OpenCode, the grader and the tools: the task venv's python first on PATH."""
    env = dict(os.environ)
    env["PATH"] = f"{VENV_BIN}{os.pathsep}{env['PATH']}"
    env["PYTHONUTF8"] = "1"
    env.update(extra or {})
    return env


def start(command, cwd=None, env=None, out=None):
    """Start a process in its own group, so that kill_tree reaches its children on Linux too."""
    return subprocess.Popen(
        command, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT,
        start_new_session=not WINDOWS,
    )


def kill_tree(proc):
    if WINDOWS:
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True, check=False)
    else:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    proc.wait(30)


def run_limited(command, cwd, env, log, seconds):
    """Run a command with output to a file; kill its whole process tree at the time limit (status 124)."""
    with open(log, "w", encoding="utf-8", errors="replace") as out:
        proc = start(command, cwd, env, out)
        try:
            return proc.wait(seconds)
        except subprocess.TimeoutExpired:
            kill_tree(proc)
            return 124


def task_parts(task):
    """Return (commit, hidden test file name, instruction text) of a task."""
    folder = TASKS_DIR / task
    docker = (folder / "environment" / "Dockerfile").read_text(encoding="utf-8")
    commit = re.search(r"checkout ([0-9a-f]{40})", docker).group(1)
    hidden = [p.name for p in (folder / "tests").glob("test_*.py")]
    assert len(hidden) == 1, f"{task}: expected one hidden test, found {hidden}"
    text = (folder / "instruction.md").read_text(encoding="utf-8")
    # /app is the task image's path; here OpenCode starts in the tree, and the text says so instead.
    return commit, hidden[0], text.replace("`/app` holds", "The current directory holds")


def fresh_tree(commit, app):
    """Unpack NoLlama at a commit, without git history, into an empty directory."""
    app.mkdir(parents=True)
    archive = app.parent / "tree.tar"
    subprocess.run([*GIT, "-C", ARGS.nollama, "archive", "-o", str(archive), commit], check=True)
    subprocess.run(["tar", "-xf", str(archive), "-C", str(app)], check=True)
    archive.unlink()


def grade(task, hidden, app, log):
    """Copy the hidden test over the tree and run it. Return True when it passes."""
    shutil.copyfile(TASKS_DIR / task / "tests" / hidden, app / "tests" / hidden)
    status = run_limited([str(VENV_PYTHON), f"tests/{hidden}"], app, child_env(), log, 240)
    return status == 0


def self_check(tasks):
    """Without a model: each task fails untouched and passes with the owner's fix."""
    work = Path(ARGS.work) / time.strftime("selfcheck-%m%d-%H%M%S")
    good = True
    for task in tasks:
        commit, hidden, _ = task_parts(task)
        results = []
        for label in ("untouched", "fixed"):
            app = work / f"{task}-{label}" / "app"
            fresh_tree(commit, app)
            if label == "fixed":
                solve = (TASKS_DIR / task / "solution" / "solve.sh").read_text(encoding="utf-8")
                script = app.parent / "solve.sh"
                script.write_text(solve.replace("\r\n", "\n").replace("cd /app\n", ""), encoding="utf-8", newline="\n")
                done = subprocess.run([BASH, str(script)], cwd=app, capture_output=True, encoding="utf-8", errors="replace", check=False)
                if done.returncode:
                    print(f"  {task}: the owner's fix did not apply:\n{done.stdout}{done.stderr}")
            results.append(grade(task, hidden, app, app.parent / "grade.out"))
        ok = results == [False, True]
        good &= ok
        print(f"{'ok  ' if ok else 'FAIL'} {task:<30} untouched passes={results[0]}  fixed passes={results[1]}")
    print(f"run directories: {work}")
    return good


def read_events(file, arm):
    """Count what happened in an attempt from OpenCode's --format=json stream."""
    steps, calls, mcp_calls, first_input, reason, errors = 0, {}, 0, None, None, []
    for line in file.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if not isinstance(event, dict):
            continue
        part = event.get("part") or {}
        kind = event.get("type")
        if kind == "step_start":
            steps += 1
        elif kind == "step_finish":
            reason = part.get("reason")
            if first_input is None:
                first_input = (part.get("tokens") or {}).get("input")
        elif kind == "tool_use":
            tool = part.get("tool", "?")
            calls[tool] = calls.get(tool, 0) + 1
            command = str(((part.get("state") or {}).get("input") or {}).get("command", ""))
            given = json.dumps((part.get("state") or {}).get("input") or {})
            native = tool.startswith("outline_") or (tool == "execute" and "tools.outline" in given)
            by_shell = bool(re.search(r"mcp[/\\]+tools[/\\]", command))
            used = {"A": native, "N": False}.get(arm, by_shell)
            if used:
                mcp_calls += 1
        elif kind == "error":
            errors.append(json.dumps(event.get("error", event), ensure_ascii=False)[:300])
    return {
        "steps": steps,
        "tool_calls": sum(calls.values()),
        "calls_by_tool": calls,
        "mcp_calls": mcp_calls,
        "first_input_tokens": first_input,
        "last_finish_reason": reason,
        "errors": errors[:5],
    }


def offer_directory(arm, app, folder):
    """Arms B and F: put the outline server at <tree>/mcp. Return (process, log file, how to wait for it)."""
    target = app / "mcp"
    target.mkdir()
    server = [sys.executable, str(OUTLINE), "--root", str(app)]
    if arm == "B":
        command = [ARGS.dirfs, "serve", "stdio://", str(target), "--", *server]
        ready = target / ".mcpfs" / "endpoint.json"
    else:
        command = [ARGS.fusefs, "mount", "stdio://", str(target), "--", *server]
        ready = target / "tools" / "outline"
    log = open(folder / "serve.log", "w", encoding="utf-8")
    proc = start(command, out=log)
    deadline = time.monotonic() + 30
    while not ready.exists():
        if proc.poll() is not None or time.monotonic() > deadline:
            raise RuntimeError(f"{Path(command[0]).name} did not come up, see {folder / 'serve.log'}")
        time.sleep(0.1)
    return proc, log


def withdraw_directory(arm, app, proc, log):
    if arm == "F":
        # Unmounting ends the mount process; kill only if it does not.
        subprocess.run(["fusermount3", "-u", "--", str(app / "mcp")], capture_output=True, check=False)
        try:
            proc.wait(15)
        except subprocess.TimeoutExpired:
            kill_tree(proc)
    else:
        kill_tree(proc)
    log.close()


def attempt(arm, task, number, work, opencode):
    commit, hidden, prompt = task_parts(task)
    folder = work / f"{arm}-{task}-{number}"
    app = folder / "app"
    fresh_tree(commit, app)
    key = os.environ.get(ARGS.api_key_env, "") if ARGS.api_key_env else "ollama"
    config = {
        "provider": {
            "sub": {
                "npm": "@ai-sdk/openai-compatible",
                "options": {"baseURL": f"{ARGS.url}/v1", "apiKey": key, "chunkTimeout": 1800000, "headerTimeout": 1800000},
                "models": {ARGS.model: {"limit": {"context": ARGS.context, "output": ARGS.output_limit}}},
            }
        }
    }
    served = None
    if ARGS.hint and arm != "N":
        prompt += HINT + (HINT_B if arm in "BF" else HINT_A_V2 if ARGS.opencode2 else HINT_A)
    if arm == "A":
        config["mcp"] = {"outline": {"type": "local", "enabled": True, "command": [sys.executable, str(OUTLINE), "--root", str(app)]}}
    elif arm in "BF":
        if not ARGS.hint:
            prompt += ARM_B_LINE
        served = offer_directory(arm, app, folder)
    # The config holds the key, so it stays outside the tree the model works in.
    (folder / "opencode.json").write_text(json.dumps(config, indent=1), encoding="utf-8")
    extra = {
        "OPENCODE_CONFIG": str(folder / "opencode.json"),
        "XDG_DATA_HOME": str(folder / "xdg-data"),
        "XDG_STATE_HOME": str(folder / "xdg-state"),
        "OPENCODE_DISABLE_CLAUDE_CODE": "1",  # Keep ~/.claude/CLAUDE.md and skills out of the prompt.
        # OpenCode takes its working directory from PWD when it is set, not from the process. Popen(cwd=)
        # leaves the launching shell's PWD in place, and the model then works in that directory: a WSL
        # round ran in the mcpfs checkout this way [OBSERVED 2026-12-07].
        "PWD": str(app),
    }
    if WINDOWS:
        extra["SHELL"] = ARGS.git_bash  # Without it OpenCode 1.18.30 gives the model Windows PowerShell 5.1.
    if ARGS.opencode2:
        command = [opencode, "run", "--standalone", "--auto", "--archived", "--format", "json", "--thinking",
                   "--model", f"sub/{ARGS.model}", prompt]
    else:
        command = [opencode, f"--model=sub/{ARGS.model}", "run", "--log-level", "INFO", "--format=json", "--thinking",
                   "--dangerously-skip-permissions", "--", prompt]
    started = time.monotonic()
    try:
        status = run_limited(command, app, child_env(extra), folder / "opencode.txt", ARGS.agent_timeout)
    finally:
        if served:
            withdraw_directory(arm, app, *served)
    seconds = round(time.monotonic() - started)
    passed = grade(task, hidden, app, folder / "grade.out")
    row = {
        "seat": ARGS.seat, "arm": arm, "hint": ARGS.hint, "harness": HARNESS, "native": "windows" if WINDOWS else "wsl",
        "task": f"nollama/{task}", "trial": f"{arm}-{task}-{number}",
        "reward": 1.0 if passed else 0.0, "agent_s": seconds, "opencode_exit": status,
        **read_events(folder / "opencode.txt", arm),
    }
    with open(ARGS.out, "a", encoding="utf-8") as out:
        out.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(f"{time.strftime('%H:%M:%S')} {arm} {task} {number} reward={int(passed)} agent_s={seconds} exit={status} "
          f"steps={row['steps']} tool_calls={row['tool_calls']} mcp_calls={row['mcp_calls']}", flush=True)


def find_opencode():
    """Return the opencode binary to run."""
    if ARGS.opencode2 or ARGS.opencode:
        return Path(ARGS.opencode2 or ARGS.opencode)
    if not WINDOWS:
        return Path.home() / "opencode-1.18.30" / "opencode"
    shim = shutil.which("opencode")  # The npm shim is a .cmd; its quoting breaks a multi-line prompt.
    return Path(shim).parent / "node_modules" / "opencode-ai" / "bin" / "opencode.exe" if shim else Path("opencode.exe")


def main():
    tasks = ARGS.tasks or sorted(p.name for p in TASKS_DIR.iterdir() if p.is_dir())
    if not VENV_PYTHON.exists():
        sys.exit(f"no python in {VENV_BIN}")
    if ARGS.self_check:
        sys.exit(0 if self_check(tasks) else 1)
    for name in ("out", "seat", "url", "model"):
        if not getattr(ARGS, name):
            sys.exit(f"--{name} is required for a round")
    global HARNESS
    opencode = find_opencode()
    if not opencode.exists():
        sys.exit(f"opencode not found at {opencode}")
    version = subprocess.run([str(opencode), "--version"], capture_output=True, encoding="utf-8", check=False).stdout.strip()
    HARNESS = f"opencode {version.removeprefix('opencode ').removeprefix('v')}"
    if not ARGS.opencode2 and version != "1.18.30":
        sys.exit(f"OpenCode is {version}; without --opencode2 the runner expects 1.18.30")
    arms = ARM_SETS.get(ARGS.arm, ARGS.arm).split(",")
    if not arms or any(arm not in ("A", "B", "F", "N") for arm in arms):
        sys.exit(f"--arm {ARGS.arm}: use A, B, F, N, a comma-separated list of them, both or all")
    if "F" in arms and WINDOWS:
        sys.exit("arm F is upstream's FUSE mount and needs Linux")
    for arm, binary, package in (("B", ARGS.dirfs, "mcpfs-dirfs"), ("F", ARGS.fusefs, "mcpfs-fusefs")):
        if arm in arms and not Path(binary).exists():
            sys.exit(f"{binary} is missing: cargo build -p {package}")
    work = Path(ARGS.work) / time.strftime("%m%d-%H%M%S")
    print(f"run directories: {work}", flush=True)
    for task in tasks:
        for number in range(1, ARGS.attempts + 1):
            # Rotate which arm goes first, so none always runs on a warmer server.
            shift = (number - 1) % len(arms)
            for arm in arms[shift:] + arms[:shift]:
                attempt(arm, task, number, work, str(opencode))
    print(f"DONE {work}")


if __name__ == "__main__":
    main()
