# TODONT

Things tried on branch `windows-dirfs` that did not work, or work but are not worth doing. Read before proposing
anything structural.

## Do Not Start Tool Scripts Through `bash` in the `.cmd` Launchers

### What Was Tried

The first launcher beside each tool was `bash "%~dpn0" %*`, so PowerShell and cmd would run upstream's generated
Bash script.

### Verdict

Do not.

### Why Not

On Windows 11 with WSL installed, `bash` on PATH from PowerShell is `C:\Windows\System32\bash.exe`, the WSL
launcher. It received the Windows path and answered `/bin/bash: C:\...\tools\do_stuff: No such file or directory`,
exit 127, for every tool and for `search` [OBSERVED 2026-12-06]. Git Bash is only first on PATH inside a Git Bash
session, where the script runs by its shebang anyway.

### What Is Done Instead

The launcher calls `mcpfs-dirfs.exe run <script>`, which reads the option table from the script and parses the
arguments itself. No Bash needed from PowerShell or cmd.

### Would Change This Decision

Nothing short of a reliable way to find Git Bash on every machine, and even then the direct call is one process
fewer per tool call.

## Do Not Build the Whole Workspace or Use `--locked` on Windows

### What Was Tried

Not tried as such; noted because the upstream README says `cargo build --workspace --locked --release`.

### Verdict

Do not, on Windows.

### Why Not

`fusefs`, `ioctl`, `virtiofs` and the root package depend on `fuser`, `nix` and Linux ioctls [DOCUMENTED their
`Cargo.toml` files]. The new workspace member changed `Cargo.lock`, so `--locked` refuses [INFERRED from Cargo's
rules; `cargo build -p mcpfs-vfs --locked` passed before the member was added, OBSERVED 2026-12-06].
Use `cargo build -p mcpfs-dirfs`.

## Not Chosen: a Real Mount (WinFsp, Projected File System) or a PowerShell Provider

### What Was Considered

Three ways to show MCP servers as files on Windows: write real files; a PowerShell drive provider; a real mount
through WinFsp or Windows' Projected File System.

### Verdict

Real files. The other two were not built.

### Why Not

A provider is visible only inside PowerShell, and a harness that shells out through cmd or Git Bash never sees it.
A real mount needs a driver installed or a Windows feature enabled, and is the most work [INFERRED; neither was
tried]. The purpose is that a model in any shell sees tools as commands and data as files, and a written
directory delivers that.

### Would Change This Decision

Resources that are large or change often, where fetching everything once at start is wrong. Then fetch-on-open
matters and a real mount earns its cost.

## Do Not Expect the Outline Tools to Help Inkling 2 Mini on the NoLlama Bug Tasks

### What Was Tried

A code-outline MCP server (`bench/outline_server.py`: `outline`, `function`, `callers`) offered to OpenCode
1.18.30 in WSL2, as native tools (arm A) and as upstream's FUSE mount (arm F), each with a sentence in the task
telling the model to use it, against no tools and no sentence (arm N). Inkling 2 Mini through RightNow Mini, 64K
window, three raw NoLlama bug tasks, five attempts each [OBSERVED 2026-12-07; `BENCH.md`, "Round 1 in WSL2"].

### Verdict

No benefit. Do not repeat this round hoping for a different result; change the tasks or the model first.

### Why Not

- Passed: A 9 of 15, F 12 of 15, N 13 of 15. Median steps 100, 92, 82. Median seconds 369, 300, 319.
- The tools were used (A in every attempt, F in 14 of 15), so this is not the earlier "ignored" result.
- The model already finds its way in one 7,125-line file with `grep` and `sed`; there is little left to save.
- Without the sentence nobody uses the tools at all, on any harness or model tried (`BENCH.md`, earlier looks).

### Would Change This Decision

- Tasks where locating the code is the hard part: many files, or a window too small to page through the file.
- A model that fails these tasks without help. Qwen3-Coder-30B on the B60 failed 4 of 4 in the second look, but
  it also failed with the tools; that seat was not run in a full round.
- Only the comparison of the two forms is undecided: the mount did no worse than native definitions and cost
  550 fewer prompt tokens. That alone does not justify the tools.
