#!/usr/bin/env bats
# Tests for scripts/check-home-details.sh, which refuses home and dev
# set-up details in a commit. Every address here is made up.

setup() {
    script="${BATS_TEST_DIRNAME}/../scripts/check-home-details.sh"
    work="${BATS_TEST_TMPDIR}"
    export KAIKU_HOME_DETAILS_DENYLIST="${work}/denylist"
    unset CI
    cd "${work}"
}

@test "a file with no home details passes" {
    printf 'Join the call at 2pm.\n' > notes.md

    run "${script}" notes.md

    [ "${status}" -eq 0 ]
}

@test "a private address is refused by line, without printing it" {
    printf 'first line\nssh to 192.168.1.20 for the box\n' > notes.md

    run "${script}" notes.md

    [ "${status}" -eq 1 ]
    [[ "${output}" == *"notes.md:2: home detail (private address)"* ]]
    [[ "${output}" != *"192.168.1.20"* ]]
}

@test "a subnet, and an address ending .0, pass" {
    printf 'the range 10.0.0.0/8 and the network 192.168.1.0\n' > notes.md

    run "${script}" notes.md

    [ "${status}" -eq 0 ]
}

@test "a tailnet name and a MAC address are refused" {
    printf 'box.tail1234.ts.net\n' > a.md
    printf 'aa:bb:cc:dd:ee:ff\n' > b.md

    run "${script}" a.md b.md

    [ "${status}" -eq 1 ]
    [[ "${output}" == *"a.md:1: home detail (tailnet name)"* ]]
    [[ "${output}" == *"b.md:1: home detail (MAC address)"* ]]
}

@test "a word in the denylist is refused, and its header is ignored" {
    printf '# a comment\n\nmy-laptop\n' > "${KAIKU_HOME_DETAILS_DENYLIST}"
    printf 'built on MY-LAPTOP last night\n' > notes.md

    run "${script}" notes.md

    [ "${status}" -eq 1 ]
    [[ "${output}" == *"notes.md:1: home detail (a literal from the home details denylist)"* ]]
}

@test "the denylist is made with its header the first time" {
    printf 'nothing here\n' > notes.md

    run "${script}" notes.md

    [ "${status}" -eq 0 ]
    grep -q '^# Home details this machine refuses' "${KAIKU_HOME_DETAILS_DENYLIST}"
}

@test "under CI the denylist is not read or made" {
    printf 'built on my-laptop\n' > notes.md

    CI=true run "${script}" notes.md

    [ "${status}" -eq 0 ]
    [ ! -e "${KAIKU_HOME_DETAILS_DENYLIST}" ]
}

@test "files under tests/ are left out, as their addresses are made up" {
    mkdir tests
    printf '192.168.1.20\n' > tests/fixture.md

    run "${script}" tests/fixture.md

    [ "${status}" -eq 0 ]
}
