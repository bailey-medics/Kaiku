#!/usr/bin/env bash
# Starts and stops a dev call in a service of its own, and checks no call is running.
#
# Usage: dev-call.sh free | start [--live] [--dry-run] | stop
#
#   free   fail if any call is running. `just business` runs this too.
#   start  join the room, and return at once. Issues open after the call,
#          whatever KAIKU_MODE says, unless --live is given.
#   stop   end this dev call's recording, as if everyone had left.
#
# Every call uses the same room and the same Claude session, so only one
# runs at a time. In the foreground a call would wait on that session, which
# is also where Claude runs this. A `kaiku join` run by hand is not seen.
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

readonly DEV_UNIT="kaiku-dev"
readonly CALL_UNITS=("${DEV_UNIT}" kaiku-business kaiku-join)

# A service that is starting or stopping counts as running, and so does one
# whose state cannot be read.
check_free() {
    local unit
    local state

    for unit in "${CALL_UNITS[@]}"; do
        state="$(systemctl --user show --property=ActiveState --value "${unit}.service")"

        case "${state}" in
            inactive | failed) ;;
            *)
                echo "Kaiku is already running a call (${unit}: ${state}), so nothing was started." >&2
                return 1
                ;;
        esac
    done
}

start_call() {
    local timing="--after"
    local extra=()
    local flag

    for flag in "$@"; do
        case "${flag}" in
            --live) timing="--live" ;;
            --dry-run) extra=(--dry-run) ;;
            *)
                echo "A dev call takes only --live and --dry-run, so nothing was started." >&2
                return 2
                ;;
        esac
    done

    check_free

    systemd-run --user --unit "${DEV_UNIT}" --collect \
        --working-directory="${root}" \
        --setenv=PATH="${HOME}/.local/bin:/usr/local/bin:/usr/bin:/bin" \
        "${HOME}/.local/bin/uv" run kaiku join --purpose dev "${timing}" "${extra[@]}"

    echo "Starting the dev call (${timing} ${extra[*]}). 'just dev-stop' ends it early; 'journalctl --user -u ${DEV_UNIT}' shows its progress."
}

# The running call's folder, or nothing when nobody has joined. meeting.json
# is first written when somebody joins, so one last written before this
# service started belongs to an earlier meeting. It fails when it cannot
# tell. Bash turns `set -e` off inside "$(...)", so each step is checked.
current_folder() {
    local started="$1"
    local manifests
    local manifest
    local matched
    local folder=""

    if [ ! -d "${root}/recordings" ]; then
        return 0
    fi

    manifests="$(find "${root}/recordings" -mindepth 2 -maxdepth 2 -name meeting.json \
        -newermt "${started}" | sort)" || return 1

    if [ -z "${manifests}" ]; then
        return 0
    fi

    while IFS= read -r manifest; do
        matched=0
        grep -q '"purpose": "dev"' "${manifest}" || matched=$?

        # 1 is no match. Anything higher means the file could not be read.
        case "${matched}" in
            0) folder="$(dirname "${manifest}")" ;;
            1) ;;
            *) return 1 ;;
        esac
    done <<<"${manifests}"

    echo "${folder}"
}

stop_call() {
    local started
    local folder

    if ! systemctl --user is-active --quiet "${DEV_UNIT}.service"; then
        echo "No dev call is running." >&2
        return 1
    fi

    started="$(systemctl --user show --property=ExecMainStartTimestamp --value \
        --timestamp=unix "${DEV_UNIT}.service")"

    if [[ ! "${started}" =~ ^@[0-9]+$ ]]; then
        echo "When the dev call started could not be read, so it was not stopped." >&2
        return 1
    fi

    if ! folder="$(current_folder "${started}")"; then
        echo "Whether anybody had joined could not be read, so the dev call was not stopped." >&2
        return 1
    fi

    if [ -z "${folder}" ]; then
        systemctl --user stop "${DEV_UNIT}.service"
        echo "Nobody had joined, so nothing was recorded. Kaiku has stopped waiting."
        return 0
    fi

    touch "${folder}/STOP"

    echo "Asked the dev call in ${folder} to stop recording. Kaiku then processes it."
}

main() {
    local command="${1:-}"

    if [ "$#" -gt 0 ]; then
        shift
    fi

    case "${command}" in
        free) check_free ;;
        start) start_call "$@" ;;
        stop) stop_call ;;
        *)
            echo "Usage: dev-call.sh free | start [--live] [--dry-run] | stop" >&2
            return 2
            ;;
    esac
}

if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
    main "$@"
fi
