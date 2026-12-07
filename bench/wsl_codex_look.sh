#!/bin/bash
# One Codex attempt on a NoLlama bug task in WSL, with the outline tools offered in one of three ways.
# A first look, not the runner: it answers "does Codex pick the tools up?" and grades the attempt.
#   wsl_codex_look.sh <arm> <task> [hint]
#     arm A: outline_server.py as an MCP server in Codex (native tool calls)
#     arm F: upstream mcpfs-fusefs mounts it at <tree>/mcp (commands in a directory)
#     arm N: no outline tools
#     hint: any third argument adds the sentence that says the tools exist and how to call them
# Needs: ~/mcpfs-wsl built (mcpfs-fusefs), ~/nollama-venv, Codex logged in.
set -uo pipefail
ARM=$1; TASK=$2; HINT=${3:-}
TASKS=/mnt/c/devel/aweussom/python/cloud-and-local-coding-harness/tasks/nollama
NOLLAMA=/mnt/c/devel/aweussom/python/NoLlama
REPO=$HOME/mcpfs-wsl
VENV=$HOME/nollama-venv
T=$TASKS/$TASK
D=$HOME/codex-looks/$(date +%m%d-%H%M%S)-$ARM-$TASK
APP=$D/app
mkdir -p "$APP"
commit=$(grep -o 'checkout [0-9a-f]*' "$T/environment/Dockerfile" | cut -d' ' -f2)
hidden=$(ls "$T/tests" | grep '^test_.*\.py$')
git -c safe.directory='*' -C "$NOLLAMA" archive "$commit" | tar -x -C "$APP"

prompt=$(sed 's#`/app` holds#The current directory holds#' "$T/instruction.md")
if [ -n "$HINT" ] && [ "$ARM" != N ]; then
  prompt+=$'\n\nCode-outline tools are available for this project: `outline` lists a file\'s functions with their line ranges, `function` returns one function by name, `callers` lists the places that call a name. Use them instead of paging through `nollama.py`, which is several thousand lines long. '
  if [ "$ARM" = A ]; then prompt+='They are MCP tools of the server `outline`.'
  else prompt+='They are Bash scripts in the directory `mcp/tools/`. Run them directly, for example `mcp/tools/function --file nollama.py --name DeviceSlot.load`; `--help` shows a tool'"'"'s options.'; fi
fi

config=()
mount_pid=
if [ "$ARM" = A ]; then
  config=(-c 'mcp_servers.outline.command="python3"' -c "mcp_servers.outline.args=[\"$REPO/bench/outline_server.py\", \"--root\", \"$APP\"]")
elif [ "$ARM" = F ]; then
  mkdir "$APP/mcp"
  "$REPO/target/debug/mcpfs-fusefs" mount stdio:// "$APP/mcp" -- python3 "$REPO/bench/outline_server.py" --root "$APP" > "$D/mount.log" 2>&1 &
  mount_pid=$!
  for _ in $(seq 50); do [ -e "$APP/mcp/tools/outline" ] && break; sleep 0.1; done
  [ -e "$APP/mcp/tools/outline" ] || { echo "mount failed"; cat "$D/mount.log"; exit 1; }
fi

start=$(date +%s)
(cd "$APP" && PATH="$VENV/bin:$PATH" timeout 900 codex exec --json --ephemeral --skip-git-repo-check -s workspace-write \
   "${config[@]}" "$prompt" > "$D/codex.jsonl" 2> "$D/codex.err" < /dev/null); status=$?
secs=$(( $(date +%s) - start ))
if [ -n "$mount_pid" ]; then fusermount3 -u -- "$APP/mcp"; wait "$mount_pid" 2>/dev/null; fi

cp "$T/tests/$hidden" "$APP/tests/$hidden"
(cd "$APP" && PATH="$VENV/bin:$PATH" timeout 240 python "tests/$hidden" > "$D/grade.out" 2>&1); g=$?
echo "arm=$ARM task=$TASK hint=${HINT:+yes} reward=$([ $g -eq 0 ] && echo 1 || echo 0) agent_s=$secs codex_exit=$status dir=$D"
