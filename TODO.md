# TODO

Open work on branch `windows-dirfs`. State as of 2026-12-06.

## Done

- `mcpfs-dirfs serve` writes the catalog and serves tool calls; `invoke`, `run`, `search` work.
- Checked on Windows 11 against `tests/mcp_server.py` over stdio: named options, JSON argument, JSON on stdin,
  `--pretty`, `--help`, failing tool and protocol error (exit 1), search, resource and skill files, from PowerShell;
  named option, `--help`, search, resource, skill from Git Bash [OBSERVED 2026-12-06].
- `bench/outline_server.py`, the MCP server for the experiment: `outline`, `function`, `callers`. Checked over
  stdio and through `mcpfs-dirfs` against NoLlama's `nollama.py`, including a missing name (exit 1) and a path
  outside the root [OBSERVED 2026-12-06]. No automated test.
- Tool scripts are written with LF. A checkout with `core.autocrlf=true` compiled `vfs/src/tool.sh` in with CRLF,
  so every script body had CRLF; Git Bash ran them anyway. `serve` now converts executable files; resources are
  left byte-exact. Re-checked from Git Bash and through `cmd /c` on one tool [OBSERVED 2026-12-06].
- Linux, in WSL (Ubuntu 24.04, Rust 1.100.1, `libssl-dev` needed for the build; copy of the checkout with LF
  line endings in `~/mcpfs-wsl`): build and unit tests pass. Against the outline server and the fixture over
  stdio: named options, JSON argument, JSON on stdin, `--pretty`, `--help`, usage error (exit 2), failing tool
  and protocol error (exit 1), search, skill file, `endpoint.json` removed on Ctrl-C [OBSERVED 2026-12-06].
  Two faults found there and fixed: scripts were written without the execute bit, and `.cmd` launchers were
  written on Linux. `serve` now sets mode 755 on Unix and writes launchers only on Windows.
- Benchmark tooling for Windows: `bench/fake_model.py` (scripted endpoint that records requests) and
  `bench/run_bench.py` (the two-arm runner with a model-free self-check). What they showed about OpenCode
  1.18.30 on Windows is in `BENCH.md` [OBSERVED 2026-12-06].
- Nothing is committed.

## Not Yet Tested

- [ ] An HTTP server (`tests/mcp_server.py` has an HTTP mode; the public OpenAI docs server is the README example).
- [ ] A bearer token (`MCPFS_BEARER_TOKEN`, `--bearer-token-env`).
- [ ] Several servers in one directory (`--server NAME URI ...`), including a name collision, which produces
      `docs:search` and so the encoded file `docs%3Asearch`.
- [ ] A real MCP server with many tools and large resources: time to write the directory, and its size.
- [ ] Arguments with spaces, quotes and non-ASCII text through the `.cmd` launcher. cmd's `%*` quoting is the
      likely weak spot [GUESS].
- [ ] From cmd.exe itself, not only PowerShell.
- [ ] Two tool calls at the same time.
- [x] Linux (WSL), see Done. macOS is untested.

## Known Gaps

- `search` prints catalog paths; where a name was percent-encoded for Windows the printed path is not the file
  path. Fix: have `serve` rewrite the paths in the search script's catalog, or print encoded paths in `search`.
- Tool scripts have no automated test for the `run` argument parser against `vfs/src/tool.sh`. Upstream has
  `vfs/src/tool/tests.rs`; mirror the cases that concern argument parsing.
- A killed `serve` leaves `endpoint.json` behind. A tool call then fails with "cannot reach mcpfs-dirfs serve",
  which is the right message, but the stale file stays.
- Resources are fetched once. No refresh without restarting `serve`.
- No approvals: a tool is a plain executable.

## Next

- [x] One real attempt per arm, read by hand: both passed, neither used the outline tools (`BENCH.md`, "First
      Look") [OBSERVED 2026-12-06].
- [x] Local seat (Qwen3-Coder-30B on the B60 through NoLlama), without and with `--hint`: failed the task four
      times of four; with the hint it used the native tools and not the directory [OBSERVED 2026-12-07].
- [x] The hint look on Inkling 2 Mini (RightNow engine), on OpenCode 1.18.30 and 2.4.5: tools used in both
      arms; 2.4.5 thrashes on compaction at 64K [OBSERVED 2026-12-07].
- [x] WSL2: upstream `mcpfs-fusefs` mounts and works; Codex looks done (`BENCH.md`, "Fourth Look").
- [x] `run_bench.py` runs on Linux too, with arm F (upstream's FUSE mount). In WSL: self-check passes for all
      seven tasks, and a dry run of arms A, B, F and N against the fake model went through; OpenCode tells
      the model "OS: linux, Shell: bash" there [OBSERVED 2026-12-07].
- The first WSL round (08:50 to 09:35) is invalid: OpenCode takes its working directory from `PWD`, the runner
  did not set it, and the model worked in `~/mcpfs-wsl`. Fixed in `run_bench.py` and checked with the fake model;
  the rows are kept as `round1-wsl-INVALID-wrong-cwd.jsonl`. Windows runs were not affected [OBSERVED 2026-12-07].
- [x] Round 1 in WSL on the 5090 seat (2026-12-07 09:36 to 14:46): A 9 of 15, F 12 of 15, N 13 of 15. Written up
      in `BENCH.md` ("Round 1 in WSL2") and `TODONT.md`. The Windows round (A, B, N) was stopped after five
      attempts to free the seat; its rows are in `~\mcpfs-bench-runs\round1.jsonl` on the Windows side.
- **Parked 2026-12-07 (Tommy):** the experiment is abandoned for the time being. What would reopen it is in
  `TODONT.md`. A Windows pull request to upstream for `dirfs/` would still be nice; it does not depend on the
  experiment, and nothing goes upstream without his word.
- **Upstream pull request, prepared 2026-12-07:** branch `dirfs-adapter` is one commit on upstream `main` with
  only `dirfs/`, the workspace manifest, the lock file and the README section. The text is in `UPSTREAM-PR.md`
  (not committed). Upstream has no contribution guide and had merged none of its 20-odd open pull requests by
  that date; issue #4 offers Windows through WinFsp [OBSERVED 2026-12-07]. Opened as openai/mcpfs#40 from the fork `aweussom/mcpfs` (remote `fork`). Was left to do:
  fork, push the branch, open the pull request. The notes and `bench/` stay untracked in the working tree.
- [ ] WSL attempts are not confined: one left its tree and read `/mnt/c`. Confine them (container, or WSL
      without the Windows drives mounted) before another round.
- [ ] OpenCode 2.x compaction settings for a 64K window, before trying 2.x again.
- [ ] The model server's address comes on the command line, never in a file.
- [ ] Decide after that whether this is worth offering upstream. Not before, and not without Tommy's word.
