# CLAUDE.md

Guidance for Claude Code in this checkout.

## What this is

A checkout of `openai/mcpfs` (Apache 2.0, upstream commit 48b359f, "Initial public release") with one local
addition on branch `windows-dirfs`: the crate `dirfs/`, binary `mcpfs-dirfs`. Upstream exposes MCP servers as a
read-only filesystem through Linux FUSE or virtio-fs. `mcpfs-dirfs` writes the same catalog as ordinary files into
a directory and answers tool calls over a localhost socket, so it runs on Windows without a filesystem driver.

Read `TODONT.md` before changing how tools are launched. `TODO.md` has the open work, `BENCH.md` the recipe for
the experiment this branch exists for. The README section "Write a directory" is the user-facing description.

## Layout

- `vfs/` is upstream and platform-neutral: MCP sessions, the name tree, caches, tool script generation, search.
  It compiles on Windows unchanged [OBSERVED 2026-12-06]. Do not edit it for Windows reasons; adapt in `dirfs/`.
- Branch `dirfs-adapter` holds the adapter as one commit on upstream `main`, meant for a pull request; the notes
  (`BENCH.md`, `TODO.md`, `TODONT.md`, this file, `UPSTREAM-PR.md`) and `bench/` stay untracked on purpose.
- `dirfs/tests/directory.rs` is the end-to-end test against the fixture server; it needs Python on `PATH`.
- `dirfs/src/main.rs` is the whole adapter: `serve` (connect, write files, serve), `invoke` (what the Bash tool
  scripts call), `run` (what the `.cmd` launchers call), `search`.
- `fusefs/`, `ioctl/`, `virtiofs/` and the root package `mcpfs` are Linux only and do not build on Windows.
- `bench/` is ours, Python standard library only, for the experiment in `BENCH.md`: `outline_server.py` (the
  code-outline MCP server), `fake_model.py` (a scripted model endpoint that records what a harness sends),
  `run_bench.py` (the runner for Windows, arms A, B and N; `--self-check` needs no model),
  `wsl_codex_look.sh` (one Codex attempt in WSL with the tools as MCP server or as upstream's FUSE mount).
- `tests/mcp_server.py` is upstream's fixture server (stdio and HTTP), standard library only.

## Build and test on Windows

```powershell
cargo build -p mcpfs-dirfs          # never the whole workspace on Windows; no --locked, the lock file changed
cargo test -p mcpfs-dirfs
cargo fmt -p mcpfs-dirfs; cargo clippy -p mcpfs-dirfs
```

Manual check against the fixture (two terminals; the directory must be empty or from an earlier run):

```powershell
mkdir $env:TEMP\mcp-out
target\debug\mcpfs-dirfs.exe serve stdio:// $env:TEMP\mcp-out -- python tests\mcp_server.py
& $env:TEMP\mcp-out\tools\do_stuff.cmd --foo 7        # {"foo":7}, exit 0
& $env:TEMP\mcp-out\tools\fail.cmd '{}'               # isError result, exit 1
& $env:TEMP\mcp-out\search.cmd --skills demo          # skills/org/demo/SKILL.md
```

A running `serve` locks `mcpfs-dirfs.exe`: stop it before rebuilding.

Linux check, in WSL: the build needs `libssl-dev`, and the Windows working tree has CRLF (`core.autocrlf`), so
build from a copy with LF line endings (`~/mcpfs-wsl` on this machine), not from `/mnt/d` [OBSERVED 2026-12-06].
On Unix `serve` sets mode 755 on the scripts and writes no `.cmd` launchers.

## Invariants

- The Bash tool scripts are upstream's, written unchanged. `run` must behave as `vfs/src/tool.sh` does (option
  parsing, `--pretty`, `--help`, exit status 2 on usage errors); when upstream changes that script, `run_tool` and
  `read_script` follow.
- `.cmd` launchers call the adapter directly and never `bash` (see `TODONT.md`).
- `serve` only clears a directory that contains `.mcpfs`. Keep that check; it is what stops a mistyped path from
  being emptied.
- `.mcpfs/endpoint.json` is written last and removed on Ctrl-C. The token in it is the only check on a tool call.
- No new third-party crates without a reason written here. Today: `getrandom` (the token), already in upstream's
  lock file as a transitive dependency.

## Working rules

- Tommy's conventions: he says "harness"; single-thread and interactive, no multi-agent orchestration unless he
  asks; maintain `TODONT.md`; every Python script sets UTF-8 explicitly.
- Claims in these files carry `[OBSERVED <date>]`, `[DOCUMENTED <source>]`, `[INFERRED]` or `[GUESS]`.
- Commit and push only when asked. This is a local branch of someone else's project: nothing goes upstream, and no
  pull request, without his word.
- Ask before downloading anything beyond crates already in `Cargo.lock`.
