<!-- Not committed. Title and body for the pull request from branch `dirfs-adapter`. -->

Title: Add mcpfs-dirfs: write the catalog as a directory, for Windows without a driver

## What this adds

A fourth adapter, `mcpfs-dirfs`. It connects to the servers, writes every catalog entry as an ordinary file into
a directory, and stays running to answer tool calls over a localhost socket. It needs no FUSE, no WinFsp and no
administrator rights, so it runs on a stock Windows machine. It also runs on Linux, for places where a mount is
not allowed.

```powershell
cargo build --release -p mcpfs-dirfs
mkdir C:\tmp\mcp
target\release\mcpfs-dirfs.exe serve https://developers.openai.com/mcp C:\tmp\mcp
C:\tmp\mcp\tools\search_openai_docs.cmd --pretty --query 'Responses API streaming' --limit=1
```

## How it relates to #4

#4 offers a real mount through WinFsp. This is the small alternative: no driver to install, at the cost of the
properties only a mount has (see "Differences" below). The two do not conflict, and this one touches nothing
outside its own crate. If you prefer the WinFsp route alone, close this; no hard feelings.

## Design

- `vfs` is not changed. The adapter uses `parse_mount`, `Vfs::connect`, `readdir`, `open`, `read`, `invoke`,
  `tool_input` and `search_script` as the other adapters do.
- The generated Bash tool and search scripts are written unchanged; they call `mcpfs-dirfs invoke` where a mount
  calls the ioctl helper. They run from Git Bash on Windows and from bash on Linux.
- On Windows each script also gets a `.cmd` launcher for PowerShell and cmd. It calls `mcpfs-dirfs run`, which
  reads the option table out of the script and follows the argument handling of `vfs/src/tool.sh` (`--help`,
  `--pretty`, `--name VALUE`, exit status 2 on usage errors). The launchers do not start `bash`: on Windows the
  `bash` on `PATH` is usually the WSL launcher, which cannot open a Windows path.
- Names Windows rejects (`< > : " / \ | ? *`, control characters, a trailing dot or space) are percent-encoded.
  Names that differ only in case get a suffix.
- `.mcpfs/endpoint.json` holds the port and a 24-byte random token. It is written last and removed on Ctrl-C. The
  listener binds 127.0.0.1 only. On Unix the file has mode 600.
- `serve` only clears a directory that is empty or contains `.mcpfs`, so a mistyped path is not emptied.

## Differences from a mount

- Resources and skill files are fetched once, when the directory is written. Run `serve` again to refresh.
- The files are ordinary and writable; URI and tool name are not available as xattrs.
- Any process that can read the endpoint file can call the tools with the serving process's credentials.

## Cost

- One new crate, about 600 lines in one file, plus a README section.
- One new direct dependency, `getrandom` (for the token). It is already in `Cargo.lock` as a transitive
  dependency, so the lock file gains only the package entry.
- The workspace as a whole still builds on Linux only. On Windows, build with `-p mcpfs-dirfs`.
- `run` duplicates the argument handling of `tool.sh` in Rust and has to follow it when that script changes.
  The end-to-end test covers the common paths.

## Tested

- Windows 11 and Ubuntu 24.04 (WSL2): `cargo test -p mcpfs-dirfs` (four unit tests and an end-to-end test that
  serves `tests/mcp_server.py` over stdio, calls tools through `run`, checks exit statuses, search, and that a
  wrong token is refused).
- Linux: `cargo build --workspace --locked` still passes.
- Windows by hand: the `.cmd` launchers from PowerShell and the Bash scripts from Git Bash.
- Not tested: HTTP servers with bearer tokens through this adapter, and macOS.

I wrote this with Claude Code and have run and read it myself.
