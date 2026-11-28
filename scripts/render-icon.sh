#!/usr/bin/env bash
# Renders the icon's source, assets/kaiku.svg, to assets/kaiku.png at
# 1024 x 1024, the size of the other banner icons. mark-house-style copies
# the PNG for banners and terminal tabs, so the PNG is committed too.
#
# The box has no rsvg-convert or ImageMagick, so this uses a headless
# Chrome screenshot: a 512 x 512 window at twice the pixel density. Without
# Chrome it refuses, rather than falling back to something else.
#
# KAIKU_CHROME names the Chrome to run, for the tests. KAIKU_ICON_SVG and
# KAIKU_ICON_PNG name the files, for the same reason.
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

chrome="${KAIKU_CHROME:-google-chrome}"
svg="${KAIKU_ICON_SVG:-${root}/assets/kaiku.svg}"
png="${KAIKU_ICON_PNG:-${root}/assets/kaiku.png}"

if ! command -v "${chrome}" >/dev/null 2>&1; then
    echo "render-icon: ${chrome} is not installed. Install Google Chrome to render the icon." >&2
    exit 1
fi

if [[ ! -f "${svg}" ]]; then
    echo "render-icon: ${svg} does not exist." >&2
    exit 1
fi

svg="$(cd "$(dirname "${svg}")" && pwd)/$(basename "${svg}")"

"${chrome}" --headless=new --disable-gpu --hide-scrollbars \
    --force-device-scale-factor=2 --window-size=512,512 \
    --screenshot="${png}" "file://${svg}" >/dev/null 2>&1

if [[ ! -s "${png}" ]]; then
    echo "render-icon: ${chrome} made no picture at ${png}." >&2
    exit 1
fi

echo "Rendered ${png}"
