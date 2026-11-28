#!/usr/bin/env bats
# Tests that Kaiku's gh calls really use KAIKU_GITHUB_TOKEN, through
# `kaiku gh-check`. A wrapper in front of gh that swaps GH_TOKEN for a
# token of its own once made every issue fail with "Resource not accessible
# by personal access token", while the token in .env was never sent.

setup() {
    repo="${BATS_TEST_DIRNAME}/.."
    work="${BATS_TEST_TMPDIR}"
    mkdir -p "${work}/real" "${work}/wrapped"

    # The real gh: `gh auth token` prints the token it was given.
    cat > "${work}/real/gh" <<'EOF'
#!/usr/bin/env bash
if [ "$1 $2" = "auth token" ] && [ -n "${GH_TOKEN:-}" ]; then
    printf '%s\n' "${GH_TOKEN}"
    exit 0
fi
exit 4
EOF

    # A wrapper like the dev box's: it throws GH_TOKEN away and runs the
    # real gh with a token of its own.
    cat > "${work}/wrapped/gh" <<EOF
#!/usr/bin/env bash
unset GH_TOKEN GITHUB_TOKEN
GH_TOKEN=the-wrappers-token exec "${work}/real/gh" "\$@"
EOF

    chmod +x "${work}/real/gh" "${work}/wrapped/gh"
}

gh_check() {
    run uv run --project "${repo}" kaiku gh-check
}

@test "a gh that swaps the token is caught, without showing either token" {
    PATH="${work}/wrapped:${PATH}" KAIKU_GH=gh KAIKU_GITHUB_TOKEN=made-up-token gh_check

    [ "${status}" -eq 1 ]
    [[ "${output}" == *"gh does not use KAIKU_GITHUB_TOKEN"* ]]
    [[ "${output}" == *"Set KAIKU_GH to the real gh"* ]]
    [[ "${output}" != *"made-up-token"* ]]
    [[ "${output}" != *"the-wrappers-token"* ]]
}

@test "KAIKU_GH naming the real gh gets past the wrapper" {
    PATH="${work}/wrapped:${PATH}" KAIKU_GH="${work}/real/gh" \
        KAIKU_GITHUB_TOKEN=made-up-token gh_check

    [ "${status}" -eq 0 ]
    [[ "${output}" == *"${work}/real/gh uses KAIKU_GITHUB_TOKEN."* ]]
}

@test "a KAIKU_GH that does not exist is named" {
    KAIKU_GH="${work}/no-such-gh" KAIKU_GITHUB_TOKEN=made-up-token gh_check

    [ "${status}" -eq 1 ]
    [[ "${output}" == *"no-such-gh cannot be run"* ]]
}

@test "with no token, gh keeps its own sign-in and nothing is checked" {
    PATH="${work}/wrapped:${PATH}" KAIKU_GH=gh KAIKU_GITHUB_TOKEN= gh_check

    [ "${status}" -eq 0 ]
    [[ "${output}" == *"KAIKU_GITHUB_TOKEN is empty, so gh uses its own sign-in."* ]]
}

@test "this machine's .env gives gh the token it holds" {
    if ! grep -qE '^KAIKU_GITHUB_TOKEN=.+' "${repo}/.env" 2>/dev/null; then
        skip "no KAIKU_GITHUB_TOKEN in .env, as in CI"
    fi

    cd "${repo}"
    gh_check

    [ "${status}" -eq 0 ]
    [[ "${output}" == *"uses KAIKU_GITHUB_TOKEN."* ]]
}
