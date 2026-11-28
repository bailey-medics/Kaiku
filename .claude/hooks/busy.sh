#!/usr/bin/env bash
# Keeps the Kaiku session's busy flag: set when a turn begins, cleared when
# it ends, as Digest's does.
#
# Usage: busy.sh <set|clear>
#
# Wired in .claude/settings.json as a UserPromptSubmit hook (set) and a Stop
# hook (clear). `kaiku process` reads the flag before it types a meeting into
# the session, and waits for it to clear. The flag holds the time the turn
# began, in seconds since the epoch, so a flag left by a crash can be told
# from a live one.
#
# Unlike Digest's, it is not gated on an environment variable: the `kaiku`
# session is started by the shared scripts, and any turn in a Kaiku session
# is busy, which is what the handover needs to know. Always exits 0 and
# prints nothing: a UserPromptSubmit hook that exits 2 blocks the prompt,
# and one that prints adds to the context.
set -uo pipefail

main() {
    local action="${1:-}"
    local state_dir="${XDG_STATE_HOME:-${HOME}/.local/state}/kaiku"
    local flag="${state_dir}/busy"

    # The hook's JSON payload is not needed, but is read so the hook never
    # leaves its writer blocked on a full pipe.
    cat >/dev/null 2>&1 || true

    case "${action}" in
        set)
            mkdir -p "${state_dir}" 2>/dev/null &&
                date +%s >"${flag}.tmp" 2>/dev/null &&
                mv "${flag}.tmp" "${flag}" 2>/dev/null
            ;;
        clear)
            rm -f "${flag}" 2>/dev/null
            ;;
    esac

    return 0
}

main "$@"
exit 0
