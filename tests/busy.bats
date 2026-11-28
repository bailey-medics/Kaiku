#!/usr/bin/env bats
# Tests for .claude/hooks/busy.sh, which keeps the Kaiku session's busy flag.

setup() {
    hook="${BATS_TEST_DIRNAME}/../.claude/hooks/busy.sh"
    export XDG_STATE_HOME="${BATS_TEST_TMPDIR}/state"
    flag="${XDG_STATE_HOME}/kaiku/busy"
}

@test "set writes the time the turn began, and prints nothing" {
    run bash -c "echo '{}' | '${hook}' set"

    [ "${status}" -eq 0 ]
    [ -z "${output}" ]
    [[ "$(cat "${flag}")" =~ ^[0-9]+$ ]]
}

@test "clear removes the flag, and prints nothing" {
    echo '{}' | "${hook}" set

    run bash -c "echo '{}' | '${hook}' clear"

    [ "${status}" -eq 0 ]
    [ -z "${output}" ]
    [ ! -e "${flag}" ]
}

@test "an unknown action or a missing state folder still exits 0" {
    run bash -c "echo '{}' | '${hook}' wobble"
    [ "${status}" -eq 0 ]

    XDG_STATE_HOME=/proc/no-such-place run bash -c "echo '{}' | '${hook}' set"
    [ "${status}" -eq 0 ]
    [ -z "${output}" ]
}

@test "ready writes the time a clear finished, apart from the busy flag" {
    run bash -c "echo '{}' | '${hook}' ready"

    [ "${status}" -eq 0 ]
    [ -z "${output}" ]
    [[ "$(cat "${XDG_STATE_HOME}/kaiku/ready")" =~ ^[0-9]+$ ]]
    [ ! -e "${flag}" ]
}
