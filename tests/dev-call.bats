#!/usr/bin/env bats
# Tests for scripts/dev-call.sh and the recipes that use it. systemd is a
# stand-in, and the script and justfile are copies, so no call is joined.

bats_require_minimum_version 1.5.0

setup() {
    export HOME="${BATS_TEST_TMPDIR}/home"
    export RAN="${BATS_TEST_TMPDIR}/ran"
    export UNITS="${BATS_TEST_TMPDIR}/units"
    export STARTED="@1000000000"
    project="${BATS_TEST_TMPDIR}/kaiku"
    bin="${BATS_TEST_TMPDIR}/bin"
    script="${project}/scripts/dev-call.sh"

    mkdir -p "${HOME}" "${UNITS}" "${project}/scripts" "${bin}"
    cp "${BATS_TEST_DIRNAME}/../justfile" "${project}/justfile"
    cp "${BATS_TEST_DIRNAME}/../scripts/dev-call.sh" "${script}"
    touch "${RAN}"

    cat >"${bin}/systemd-run" <<'EOF'
#!/usr/bin/env bash
echo "systemd-run $*" >>"${RAN}"
EOF

    # A unit's state is in a file named after it, and is inactive without one.
    cat >"${bin}/systemctl" <<'EOF'
#!/usr/bin/env bash
unit="${!#}"
unit="${unit%.service}"
state="$(cat "${UNITS}/${unit}" 2>/dev/null || echo inactive)"

case "$*" in
    *ExecMainStartTimestamp*) echo "${STARTED}" ;;
    *ActiveState*) echo "${state}" ;;
    *is-active*) [ "${state}" = active ] ;;
    *" stop "*) echo "stopped ${unit}" >>"${RAN}" ;;
    *) exit 9 ;;
esac
EOF

    chmod +x "${bin}/systemd-run" "${bin}/systemctl"
    export PATH="${bin}:${PATH}"
    cd "${project}"
}

# Makes a meeting with a purpose, last written at a time.
meeting() {
    local name="$1"
    local purpose="$2"
    local written="$3"

    mkdir -p "recordings/${name}"
    echo "{\"purpose\": \"${purpose}\"}" >"recordings/${name}/meeting.json"
    touch -d "${written}" "recordings/${name}/meeting.json"
}

@test "a dev call starts in the background, and opens its issues afterwards" {
    run "${script}" start

    [ "${status}" -eq 0 ]
    grep -q -- "--unit kaiku-dev " "${RAN}"
    grep -q -- "--working-directory=${project} " "${RAN}"
    grep -q -- "run kaiku join --purpose dev --after$" "${RAN}"
}

@test "a live call says so instead" {
    run "${script}" start --live

    [ "${status}" -eq 0 ]
    grep -q -- "--purpose dev --live$" "${RAN}"
}

@test "a dry run is passed on" {
    run "${script}" start --dry-run

    [ "${status}" -eq 0 ]
    grep -q -- "--purpose dev --after --dry-run$" "${RAN}"
}

@test "a live dry run passes on both" {
    run "${script}" start --live --dry-run

    [ "${status}" -eq 0 ]
    grep -q -- "--purpose dev --live --dry-run$" "${RAN}"
}

@test "nothing starts when it is given anything else" {
    local flag

    for flag in --purpose business --hours live ""; do
        run "${script}" start "${flag}"

        [ "${status}" -eq 2 ]
        [[ "${output}" == *"takes only --live and --dry-run"* ]]
    done

    [ ! -s "${RAN}" ]
}

@test "nothing starts while any call is running, starting, stopping or unreadable" {
    local unit
    local state

    for unit in kaiku-dev kaiku-business kaiku-join; do
        for state in active activating deactivating ""; do
            echo "${state}" >"${UNITS}/${unit}"

            run "${script}" start

            [ "${status}" -eq 1 ]
            [[ "${output}" == *"already running a call (${unit}"* ]]
        done

        echo inactive >"${UNITS}/${unit}"
    done

    [ ! -s "${RAN}" ]
}

@test "a call that failed does not stop the next one" {
    echo failed >"${UNITS}/kaiku-dev"

    run "${script}" start

    [ "${status}" -eq 0 ]
    grep -q -- "--unit kaiku-dev " "${RAN}"
}

@test "stop ends only this dev call, never an older one or a business one" {
    echo active >"${UNITS}/kaiku-dev"
    meeting 2001-01-01-0900 dev 2001-01-01
    meeting 2026-12-04-1400 dev 2026-12-04
    meeting 2026-12-05-1400 business 2026-12-05

    run "${script}" stop

    [ "${status}" -eq 0 ]
    [ "$(find recordings -name STOP)" = "recordings/2026-12-04-1400/STOP" ]
    [ ! -s "${RAN}" ]
}

@test "stop ends the wait when nobody has joined, and leaves older calls alone" {
    echo active >"${UNITS}/kaiku-dev"
    meeting 2001-01-01-0900 dev 2001-01-01

    run "${script}" stop

    [ "${status}" -eq 0 ]
    [[ "${output}" == *"Nobody had joined"* ]]
    [ "$(cat "${RAN}")" = "stopped kaiku-dev" ]
    [ -z "$(find recordings -name STOP)" ]
}

@test "stop ends the wait when the only newer meeting is a business one" {
    echo active >"${UNITS}/kaiku-dev"
    meeting 2026-12-05-1400 business 2026-12-05

    run "${script}" stop

    [ "${status}" -eq 0 ]
    [[ "${output}" == *"Nobody had joined"* ]]
    [ "$(cat "${RAN}")" = "stopped kaiku-dev" ]
    [ -z "$(find recordings -name STOP)" ]
}

@test "stop leaves the call alone when the recordings cannot be searched" {
    echo active >"${UNITS}/kaiku-dev"
    meeting 2026-12-04-1400 dev 2026-12-04
    printf '#!/usr/bin/env bash\nexit 1\n' >"${bin}/find"
    chmod +x "${bin}/find"

    run "${script}" stop

    [ "${status}" -eq 1 ]
    [[ "${output}" == *"was not stopped"* ]]
    [ ! -s "${RAN}" ]
}

@test "stop leaves the call alone when a newer meeting cannot be read" {
    echo active >"${UNITS}/kaiku-dev"
    meeting 2026-12-04-1400 dev 2026-12-04
    printf '#!/usr/bin/env bash\nexit 2\n' >"${bin}/grep"
    chmod +x "${bin}/grep"

    run "${script}" stop

    [ "${status}" -eq 1 ]
    [[ "${output}" == *"was not stopped"* ]]
    [ ! -s "${RAN}" ]
}

@test "stop works before there is a recordings folder" {
    echo active >"${UNITS}/kaiku-dev"

    run "${script}" stop

    [ "${status}" -eq 0 ]
    [ "$(cat "${RAN}")" = "stopped kaiku-dev" ]
}

@test "stop leaves the call alone when its start cannot be read" {
    echo active >"${UNITS}/kaiku-dev"
    export STARTED=""

    run "${script}" stop

    [ "${status}" -eq 1 ]
    [[ "${output}" == *"was not stopped"* ]]
    [ ! -s "${RAN}" ]
}

@test "stop says so when no dev call is running, even during a business one" {
    echo active >"${UNITS}/kaiku-business"

    run "${script}" stop

    [ "${status}" -eq 1 ]
    [[ "${output}" == *"No dev call is running."* ]]
    [ ! -s "${RAN}" ]
}

@test "an unknown command does nothing and says how to use it" {
    run "${script}" wobble

    [ "${status}" -eq 2 ]
    [[ "${output}" == *"Usage: dev-call.sh"* ]]
    [ ! -s "${RAN}" ]
}

@test "just dev passes its flags on" {
    run just dev --live --dry-run

    [ "${status}" -eq 0 ]
    grep -q -- "--purpose dev --live --dry-run$" "${RAN}"
}

@test "just dev-stop stops the dev call" {
    echo active >"${UNITS}/kaiku-dev"

    run just dev-stop

    [ "${status}" -eq 0 ]
    [ "$(cat "${RAN}")" = "stopped kaiku-dev" ]
}

@test "just business starts when no call is running" {
    run just business

    [ "${status}" -eq 0 ]
    grep -q -- "--unit kaiku-business .*--purpose business$" "${RAN}"
}

@test "just business starts nothing during a dev call" {
    echo active >"${UNITS}/kaiku-dev"

    run just business

    [ "${status}" -ne 0 ]
    [[ "${output}" == *"already running a call (kaiku-dev"* ]]
    [ ! -s "${RAN}" ]
}

@test "just on its own still lists the recipes" {
    run just

    [ "${status}" -eq 0 ]
    [[ "${output}" == *"Available recipes"* ]]
    [ ! -s "${RAN}" ]
}

@test "Claude may run only the exact commands it is told to" {
    run jq -r '.permissions.allow[] | select(startswith("Bash(just dev"))' \
        "${BATS_TEST_DIRNAME}/../.claude/settings.json"

    [ "${status}" -eq 0 ]
    [ "${lines[*]}" = "Bash(just dev) Bash(just dev --live) Bash(just dev --dry-run) Bash(just dev --live --dry-run) Bash(just dev-stop)" ]
}
