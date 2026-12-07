# BENCH: Are Tools Better as Shell Commands Than as Tool Calls?

A recipe, not a result. No attempt with a real model has been run; the tooling has been checked without one
[state 2026-12-06].

## The Question

Does a model do the same work in fewer steps, with fewer lost attempts and a smaller prompt, when an MCP server's
tools are reached as commands in a directory (`mcpfs-dirfs`) than when the harness offers them as native tool
calls?

## Why It Might

Measured on 2026-12-06 in the sister project `cloud-and-local-coding-harness` (`toolmap.py`, `toolmap-repeats.py`,
about 31,000 tool calls from 18 model seats in OpenCode) [OBSERVED there]:

- Most seats send 80 to 98 % of their calls through `bash`, even with purpose-built tools on offer.
- At least seven attempts by GLM 5.4 and Qwen4 ended on a tool call the server or harness could not read.
- Reading (`sed -n`, `cat`, `ls`) outnumbers searching. For the seats that work, empty searches plus varied
  retries are about 2 % of steps, so a better search alone saves little.

That project's note `brain/todo/3-someday/014-tools-as-shell-commands.md` holds the background.

## Two Arms

Same harness (OpenCode 1.18.30, the version that project uses), same model, same tasks, same MCP server.

| Arm | How the model reaches the server's tools |
|---|---|
| A, native | The MCP server is configured in the harness; tools arrive as tool definitions in every request. |
| B, directory | `mcpfs-dirfs serve` writes the server into a directory in the workspace; the harness has no MCP configured; one line in the prompt names the directory and says `--help` works on every tool. |

## What to Use

- **MCP server:** `bench/outline_server.py` (stdio, Python standard library, written 2026-12-06 for this). Three
  read-only tools over the Python files under `--root`: `outline` (a file's classes and functions with line
  ranges), `function` (one definition with line numbers), `callers` (call sites of a name). It parses on every
  call, so answers follow the model's edits. On NoLlama's `nollama.py` (6,739 lines, 219 definitions) the full
  outline is about 10,000 characters and a call takes 0.1 to 0.5 s; all three tools answer through
  `mcpfs-dirfs` and the `.cmd` launchers from PowerShell [OBSERVED 2026-12-06]. Do not use the fixture in
  `tests/`: its tools do nothing useful.
- **Tasks:** the seven NoLlama bug tasks from the sister project, run natively (not in containers; container
  attempts on the RTX 5090 box stall, see that project's `brain/TODONT.md`).
- **Seats:** one strong and one weak at tool calls, for example RightNow Mini on the RTX 5090 and GLM 5.4 in the
  cloud. Host addresses are not written in this repo; pass them by parameter or environment.
- **Attempts:** at least five per task and arm. Three could not separate 17 from 18 of 21 in the sister project.

## What to Record per Attempt

- Passed or not (the task's hidden test), and wall time.
- Number of model steps and of tool calls, split into: calls to the MCP tools, shell reads, shell searches.
- Prompt tokens of the first request (arm A carries the tool definitions, arm B does not).
- Attempts lost to an unreadable tool call.
- Whether the model used the MCP tools at all. An arm where the tools sit unused measures nothing.

The sister project's `trace-proxy.py` records every request and answer, and `toolmap.py` counts calls by kind
from OpenCode's saved output. Both can be reused as they are.

## Harness Settings That Change the Result

Passed on by the sister project's session on 2026-12-06 [OBSERVED there; its `brain/TODONT.md`,
`bench-harbor.ps1` and `results/`]. Keep them the same in both arms.

- OpenCode stays at 1.18.30 so numbers remain comparable (Tommy's decision, 2026-12-06).
- The output limit is taken out of the window. On a 64K window, output 32768 gave 9 of 21 where 16384 gave 18.
  Use output 16384; `compaction.reserved` only counts when the model declares `limit.input`.
- An answer that ends at the output limit ends the attempt (finish reason "length"). Count it apart from an
  unreadable tool call.
- Models call OpenCode's `webfetch` and `skill` tools unprompted. Decide whether they are allowed and configure
  both arms alike.
- The sister project's native runs go through `run-native.sh` in WSL on the RTX 5090 box, 900 s per attempt.
  This experiment runs on Windows instead, with the OpenCode 1.18.30 installed there (Tommy, 2026-12-06): the
  comparison is arm against arm, and Windows is what `mcpfs-dirfs` was written for. Keep the 900 s limit.
- The RTX 5090 box serves one request at a time, so the two arms run one after the other, not side by side.
- Earlier numbers on the seven bugs, three attempts each, native: Inkling 2 Mini through RightNow Mini 18 of 21,
  median about 256 s; Claude Haiku 5.5 39 of 42, median 70 s.
- OpenCode 1.18.30 takes its working directory from the environment variable `PWD` when it is set, not from the
  process's own directory. Under WSL the launching shell's `PWD` is inherited, so the first WSL round (45 minutes,
  2026-12-07) had the model working in `~/mcpfs-wsl` and searching the disk for NoLlama; its rows are discarded.
  The runner now sets `PWD` to the attempt's tree. Check a new setup with the fake model and a `pwd` shell call
  before spending a seat on it [OBSERVED 2026-12-07]. Runs started from PowerShell were not affected.

## What OpenCode 1.18.30 Does on Windows

Checked on 2026-12-06 with `bench/fake_model.py`, a scripted endpoint that saves each request and answers with
fixed tool calls. No model was involved [all OBSERVED].

- **MCP tools in arm A** arrive as `outline_outline`, `outline_function` and `outline_callers` (server name,
  underscore, tool name), next to OpenCode's ten own tools. The three definitions are 1,645 characters of
  23,428 for all tools, and the server's `instructions` add a short block to the system prompt. A call through
  them works.
- **So the prompt-size part of the question is nearly empty with this server**: about 1,650 characters in a
  first request of about 32,000, while arm B's prompt line adds about 150. Steps, lost attempts and whether
  the tools get used are what this experiment can show. Prompt size needs a server with many tools.
- **The shell** OpenCode gives the model is Windows PowerShell 5.1 unless `SHELL` names another; with `SHELL`
  set to Git Bash's `bash.exe` the tool description says bash and `mcp/tools/outline --file ...` runs as
  written. The runner sets it for both arms, because the call counts above come from `sed -n`, `cat` and `grep`.
- **`~/.claude` leaks into the prompt**: by default OpenCode adds the user's `~/.claude/CLAUDE.md` and the list
  of Claude skills to the system prompt (30,044 characters against 10,925 without). The runner sets
  `OPENCODE_DISABLE_CLAUDE_CODE=1`. Without it, private notes go to whatever endpoint the seat uses.

## The Runner

`bench/run_bench.py` is the sister project's `run-native.sh` for Windows with the arm switch. Per attempt: a
fresh NoLlama tree at the task's commit (`git archive` from the local checkout), OpenCode with a 900 s limit,
then the hidden test with the packages of NoLlama's own `venv`, which match the task image's pins. Arms
alternate within a task. Each row has pass or fail, time, steps, calls by tool, calls to the MCP tools, the
first request's input tokens, the last finish reason and any error events.

```powershell
python bench\run_bench.py --self-check        # no model: each task fails untouched, passes with the owner's fix
python bench\run_bench.py --out results.jsonl --seat NAME --url http://HOST:PORT --model ID --attempts 5
```

The self-check passes for all seven tasks, and one attempt per arm against the fake model went through the
whole path, including grading and the row [OBSERVED 2026-12-06]. Differences from the WSL runs: the task text
says "The current directory" where it said `/app`, and the shell is Git Bash, not Linux bash.

## First Look: the Tools Sat Unused in Both Arms

One attempt per arm on `raw-reload-503`, Inkling 2 Mini through RightNow Mini (64K window, output 16384),
OpenCode on Windows with Git Bash, `webfetch` and `skill` available [OBSERVED 2026-12-06; rows in
`~\mcpfs-bench-runs\first-look.jsonl`, run directory `1206-232533`]. One attempt each: this says nothing about
which arm is better.

| | Arm A, native | Arm B, directory |
|---|---|---|
| Passed | yes | yes |
| Time | 650 s | 329 s |
| Steps | 176 | 106 |
| Calls to the outline tools | 0 | 0 (one `ls mcp/tools/`, no tool run) |
| Shell calls | 174: `sed` 99, `grep` 34, `python` 31 | 37: `grep` 12, `python` 10, `sed` 9; plus `read` 46, `grep` tool 16 |
| First request, input tokens | 9,340 | 8,825 |

- Neither arm used the tools, so the difference in steps is not an effect of the arms. In arm A the model read
  the file with 99 `sed` calls while `outline_function` sat in its tool list.
- The 515 tokens between the first requests match the three definitions plus the server's instructions.
- By "What Would Count as an Answer" this is the case "the model ignores the tools", and it holds for the
  native arm too. A full round as configured would measure nothing.

## Second Look: a Local Seat, Without and With a Hint

Qwen3-Coder-30B-A3B int4 served by NoLlama on the Arc Pro B60 of the same workstation (window declared 60,000,
output 16,384; 25 to 39 tokens per second). Same task, one attempt per arm and setting [OBSERVED 2026-12-07;
run directories `1207-062241` and `1207-064240`]. The hint is the runner's `--hint`: one sentence, the same in
both arms, naming the three tools and saying to use them instead of paging, then one saying where they are in
that arm.

| | A, no hint | B, no hint | A, hint | B, hint |
|---|---|---|---|---|
| Passed | no | no | no | no |
| Time | 900 s (limit) | 264 s | 193 s | 430 s |
| Steps | 28 | 20 | 16 | 28 |
| Calls to the outline tools | 0 | 0 | 3 (`outline` 1, `function` 2) | 0 |
| Other calls | `read` 20, `glob` 1 | `read` 10, `grep` 6 | `read` 5, `grep` 3, `edit` 1 | `read` 10, `grep` 8, `bash` 3, `edit` 4 |

- With the hint the model used the native tools and still ignored the directory: its three shell calls in arm
  B were `grep`. This model works through OpenCode's `read` and `grep` tools and hardly opens a shell, and arm
  B can only be reached through the shell. Inkling 2 Mini is the opposite kind (174 of 177 calls through
  `bash`), so the hint has to be tried on it before anything is concluded.
- This seat failed the task four times out of four, so it cannot show a difference in passes on this task.
- Without the hint arm A looped: the same three `read` offsets until the time limit.
- `function` on a class returns the whole class; `DeviceSlot` is 1,020 lines. A list of the class's methods
  would serve better there. Not changed, so that the looks stay comparable.
- The task tree holds `brain/todo/1-now/046-2h-idle-reload-stuck-loading.md`, the owner's note naming the
  cause; a `grep` for the error text finds it. That is a property of the sister project's task, in both arms.

## The Harness Decides More Than the Arm: OpenCode 1.18.30 against 2.4.5

Tommy, 2026-12-07: the aim here is something that works, not numbers comparable with the sister project, so
the harness is open: OpenCode 2.x, Qwen's CLI or any other open-source harness. OpenCode's source is cloned to
`D:\devel\ext\opencode` (branch `dev`, 2.4.5) and 2.4.5 is installed beside the global 1.18.30 in
`D:\devel\ext\opencode-v2` (use `node_modules\@opencode\cli-windows-x64\bin\opencode.exe`; npm blocked the
package's postinstall script, so the shim is empty). Both were probed with `bench/fake_model.py`, same
config, Git Bash as shell [OBSERVED 2026-12-07].

| | OpenCode 1.18.30 | OpenCode 2.4.5 |
|---|---|---|
| System prompt | 10,925 characters | 8,052, of which the Code Mode catalog is a part |
| Tool definitions | 23,428 characters, 13 tools | 14,094 characters, 12 tools |
| Shell tool | `bash`, 5,345 characters: "DO NOT use it for file operations", then a list of `cat`, `grep`, `sed`, `find` to avoid | `shell`, 1,636 characters: "Prefer dedicated tools over shell commands when possible" |
| MCP tools | one definition each, named `outline_function` and so on | none as definitions: listed in the system prompt and callable only as JavaScript inside one `execute` tool (Code Mode, the default for MCP tools) |

- 1.18.30 tells the model in two places not to read or search through the shell. A model that obeys
  (Qwen3-Coder) never meets a directory of commands; one that does not (Inkling 2 Mini) lives in the shell.
- 1.18.30 has the same Code Mode behind `OPENCODE_EXPERIMENTAL_CODE_MODE=1`: an `execute` tool of 3,678
  characters replaces the three definitions.
- Levers in 1.18.30 that need no source change: a plugin on the `tool.definition` hook can rewrite a tool's
  description before it is sent; `AGENTS.md` in the tree goes into the system prompt.
- In 2.x "native tool calls" for an MCP server no longer exist by default, so the comparison there is the
  mcpfs directory against Code Mode. `run_bench.py --opencode2 <exe>` runs the same attempts on 2.x.

## Third Look: the Hint on the Seat That Lives in the Shell, on Both OpenCode Versions

Inkling 2 Mini on the RightNow engine (RTX 5090, 64K window, output 16,384), `raw-reload-503`, `--hint`, one
attempt per arm and harness [OBSERVED 2026-12-07; run directories `1207-072736` (1.18.30) and `1207-073943`
(2.4.5)]. The outline server had by then been changed to return a long class as a method list.

| | 1.18.30, A | 1.18.30, B | 2.4.5, A (Code Mode) | 2.4.5, B |
|---|---|---|---|---|
| Passed | no | no | no | no |
| Time | 387 s | 201 s | 900 s (limit) | 900 s (limit) |
| Steps | 98 | 73 | 208 | 161 |
| Calls to the outline tools | 20 | 7 | 10 | 11 |
| Shell calls | 70 | 62 | 191, `sed` 135 | 160, `sed` 110 |
| First request, input tokens | 9,449 | 8,871 | 6,407 | 6,337 |
| Sudden drops in prompt size | not counted | not counted | 10 | 9 |

- With the hint this model uses the tools in both arms on both versions. In arm B on 1.18.30 it first tried
  `python mcp/tools/outline`; the hint now says they are Bash scripts and gives an example, and on 2.4.5 it
  called them directly. In Code Mode it guessed `tools.outline.list` once, got an error naming the nearest
  tool, used `search`, and was right from then on.
- 2.4.5 sends about 3,000 fewer tokens in the first request, and then did worse: the prompt grew to about
  49,500 tokens and fell back nine or ten times in each attempt, which is compaction at window minus output
  limit, and after each one the model paged the same file again with `sed`. Neither attempt made an edit.
  2.4.5 as configured here is not usable on a 64K window; its compaction settings are the thing to look at
  before trying it again.
- All four failed the hidden test, where both unhinted attempts passed the night before. The task passes
  about 6 times in 10 on this seat (sister project), so this is no evidence that the hint hurts.
- Nothing so far shows that the outline tools save steps or raise the pass rate. That needs several attempts
  per arm and a control without tools: `--arm all` adds arm N (no outline tools, no hint).

## Fourth Look: Linux (WSL2), Upstream's FUSE Mount, and Codex

WSL2 on the workstation (Ubuntu 24.04) [all OBSERVED 2026-12-07]:

- Upstream's unmodified `mcpfs-fusefs` builds and mounts there (`/dev/fuse` and `fusermount3` were present):
  the outline server appears read-only with `tools/outline`, `function`, `callers` and `search`, and the tools
  run from the mount. So on Linux the directory arm needs none of this branch's code.
- Grading works there: `raw-reload-503` fails untouched and passes with the owner's fix, with the task
  image's package pins in `~/nollama-venv`.
- OpenCode 1.18.30 for Linux is unpacked in `~/opencode-1.18.30` (release binary, no Node). Not yet run:
  the attempts need the 5090 seat, which round 1 holds.

Codex CLI 0.174.0 with its configured cloud model (`gpt-6.2-sol`), `raw-reload-503`, one attempt each,
through `bench/wsl_codex_look.sh` (run directories under `~/codex-looks/` in WSL):

| | MCP server, no hint | MCP server, hint | FUSE directory, hint |
|---|---|---|---|
| Time | 84 s | 125 s | 91 s |
| Shell commands | 9 | 8 | 22, of which the outline commands most |
| Calls to the outline tools | 0 | 23 MCP calls | through the shell, from the first command |
| Input tokens (of which cached) | 397,402 (364,288) | 535,300 (500,608) | 353,257 (323,456) |
| Hidden test | failed | failed | failed |

- Codex does not pick the MCP tools up unprompted either: without the hint it read the file with `rg` and
  multi-range `sed`, as every other model here did. With the hint it used them at once, in both forms.
- The directory attempt used the fewest input tokens and the native MCP attempt the most. One attempt each.
- All three fixed the reported behaviour (two of the hidden test's three checks pass) and failed the third,
  which constructs `_LoadProgress(..., still_loading=...)`: Codex removed that parameter each time. The hidden
  test is tied to the owner's internal interface, so a correct fix of another shape counts as a failure. That
  is a property of the task, worth knowing when a strong model "fails" it.

Across every harness and model tried (OpenCode 1.18.30 and 2.4.5, Codex; Inkling 2 Mini, Qwen3-Coder-30B,
`gpt-6.2-sol`): nobody uses purpose-built reading tools unless told to, however they are offered; told to,
all use them. How they are offered decided use only for the model that avoids the shell.

## Round 1 in WSL2: the Tools Are Used and Do Not Help

OpenCode 1.18.30 for Linux, Inkling 2 Mini through RightNow Mini on the RTX 5090 box (64K window, output
16384), three raw tasks, five attempts per arm and task, 900 s limit, 2026-12-07 09:36 to 14:46. Arm A: the
outline server in the harness's configuration, with the hint. Arm F: upstream's FUSE mount at `mcp/`, with the
hint. Arm N: no tools and no hint. Rows: `~/mcpfs-bench-runs/round1-wsl.jsonl` in WSL, run directories under
`1207-093603` [all OBSERVED 2026-12-07].

| Passed | A, native | F, mount | N, nothing |
|---|---|---|---|
| `raw-reload-503` | 3 of 5 | 3 of 5 | 4 of 5 |
| `raw-client-gone-loop` | 1 of 5 | 4 of 5 | 4 of 5 |
| `raw-zero-token-cancelled` | 5 of 5 | 5 of 5 | 5 of 5 |
| All | 9 of 15 | 12 of 15 | 13 of 15 |
| Median steps | 100 | 92 | 82 |
| Median seconds | 369 | 300 | 319 |
| Outline calls per attempt | 4 to 41 | 0 to 30 | none |
| First request, tokens (`raw-reload-503`) | 9,136 | 8,585 | 8,466 |
| Ran into the 900 s limit | 2 | 0 | 1 (passed anyway) |

- With the hint the model uses the tools in both forms: every A attempt, and 14 of 15 F attempts. On
  `raw-client-gone-loop` the F attempts made one or two outline calls and then worked as N does.
- Nothing got better for it. The arm without tools passes most often, in the fewest steps. Fifteen attempts per
  arm do not separate 12 from 13; they do make "the tools save steps" unlikely on this seat and these tasks.
- The native arm is the worst of the three, and all of the gap is one task (1 of 5 against 4 of 5). Its calls
  per attempt: 57 shell, 32 `read`, 10 `outline_function`, 8 `grep`. The mount arm: 80 shell, 6 `read`, the same
  as N apart from `read`. The native tool definitions seem to pull this model toward OpenCode's other native
  tools (`read`, `grep`) and away from the shell it otherwise lives in [INFERRED from the call mix].
- The native definitions cost about 670 tokens in the first request, the mount about 120 (the hint sentence).
- One timed-out A attempt (`A-raw-client-gone-loop-1`) left the tree: it searched `/mnt/c` for the Windows
  OpenCode installation and ran `strings` on its binary to find timeout defaults, and read its own event log.
  WSL attempts are not confined, and the Windows drives are mounted in them. The other timed-out A attempt was
  still reading the file at 940 s and started editing as the limit hit.
- These tasks are a poor test of reading tools for this model: it solves 13 of 15 with `grep` and `sed` on one
  7,125-line file. A task set where finding the place is the hard part (many files, or a window too small to
  page the file) could still come out differently [GUESS].

By the rule under "What Would Count as an Answer": the directory form is at least as good as the native form
here (12 against 9, smaller prompt), and neither beats having no such tools. See `TODONT.md`.

## Before the First Real Round

1. Repeat the hint look on the seat that lives in the shell (Inkling 2 Mini through RightNow Mini). If it runs
   the directory tools there, the two seats bracket the question; if not, arm B needs more than a sentence.
2. Decide whether `function` should return a method list for a class.
3. Decide whether `webfetch` and `skill` stay available; today they do, in both arms.
4. Only when both arms use the tools on at least one seat: the full round, with `--hint`.

## What Would Count as an Answer

- B passes at least as often as A and uses fewer steps or a smaller prompt: worth pursuing, especially for small
  context windows.
- B's model ignores the directory: the idea needs a stronger prompt or does not work for that model.
- No difference: record it in `TODONT.md` with the numbers and stop.
