#!/usr/bin/env bats
# Tests for scripts/render-icon.sh, which renders the icon with Chrome.

setup() {
    script="${BATS_TEST_DIRNAME}/../scripts/render-icon.sh"
    work="${BATS_TEST_TMPDIR}"
}

@test "without Chrome, it refuses and says to install it" {
    KAIKU_CHROME="no-such-chrome" run "${script}"

    [ "${status}" -eq 1 ]
    [[ "${output}" == *"no-such-chrome is not installed"* ]]
    [[ "${output}" == *"Install Google Chrome"* ]]
}

@test "a missing SVG is refused, and Chrome is not run" {
    printf '#!/usr/bin/env bash\ntouch "%s/chrome-ran"\n' "${work}" > "${work}/fake-chrome"
    chmod +x "${work}/fake-chrome"

    KAIKU_CHROME="${work}/fake-chrome" KAIKU_ICON_SVG="${work}/missing.svg" \
        KAIKU_ICON_PNG="${work}/out.png" run "${script}"

    [ "${status}" -eq 1 ]
    [[ "${output}" == *"missing.svg does not exist"* ]]
    [ ! -e "${work}/chrome-ran" ]
}

@test "Chrome is given the SVG and the PNG's path" {
    printf '<svg xmlns="http://www.w3.org/2000/svg"/>\n' > "${work}/icon.svg"
    printf '#!/usr/bin/env bash\nprintf "%%s\\n" "$@" > "%s/args"\nfor a in "$@"; do case "$a" in --screenshot=*) printf png > "${a#--screenshot=}";; esac; done\n' "${work}" > "${work}/fake-chrome"
    chmod +x "${work}/fake-chrome"

    KAIKU_CHROME="${work}/fake-chrome" KAIKU_ICON_SVG="${work}/icon.svg" \
        KAIKU_ICON_PNG="${work}/out.png" run "${script}"

    [ "${status}" -eq 0 ]
    grep -qx -- "--screenshot=${work}/out.png" "${work}/args"
    grep -qx -- "file://${work}/icon.svg" "${work}/args"
    grep -qx -- "--window-size=512,512" "${work}/args"
}

@test "a Chrome that makes no picture is reported" {
    printf '<svg xmlns="http://www.w3.org/2000/svg"/>\n' > "${work}/icon.svg"
    printf '#!/usr/bin/env bash\nexit 0\n' > "${work}/fake-chrome"
    chmod +x "${work}/fake-chrome"

    KAIKU_CHROME="${work}/fake-chrome" KAIKU_ICON_SVG="${work}/icon.svg" \
        KAIKU_ICON_PNG="${work}/out.png" run "${script}"

    [ "${status}" -eq 1 ]
    [[ "${output}" == *"made no picture"* ]]
}
