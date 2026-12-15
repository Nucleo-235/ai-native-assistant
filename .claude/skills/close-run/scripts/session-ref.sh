#!/usr/bin/env bash
# Prints a reference to the Claude Code session running this run, for the log
# summary JSON key "session" (the dashboard turns it into a link or a resume
# command). Prints nothing when it cannot tell. Never fails.
#   cloud (claude.ai/code): https://claude.ai/code/session_<id>
#   local CLI / desktop:    local:<session id>   (resume with: claude --resume <id>)
set -u
if [ -n "${CLAUDE_CODE_REMOTE_SDK_URL:-}" ]; then
  id="${CLAUDE_CODE_REMOTE_SDK_URL##*/}"          # cse_<id>
  case "$id" in cse_*) echo "https://claude.ai/code/session_${id#cse_}"; exit 0 ;; esac
fi
if [ -z "${CLAUDE_CODE_REMOTE_SDK_URL:-}" ] && [ -n "${CLAUDE_CODE_SESSION_ID:-}" ]; then
  echo "local:${CLAUDE_CODE_SESSION_ID}"
fi
exit 0
