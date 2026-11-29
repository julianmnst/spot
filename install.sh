#!/bin/sh
# Install or update spot on Linux and WSL. No sudo, nothing to prepare:
#   curl -fsSL https://raw.githubusercontent.com/julianmnst/spot/master/install.sh | sh
# SPOT_REF=branch installs another branch, SPOT_NO_LAUNCH=1 does not start spot.
set -eu

main() {
    ref="${SPOT_REF:-master}"
    source="${SPOT_SOURCE:-https://github.com/julianmnst/spot/archive/${ref}.zip}"

    say() { printf '\033[1m%s\033[0m\n' "$*"; }
    die() { printf 'spot could not be installed: %s\n' "$*" >&2; exit 1; }

    [ "$(uname -s)" = Linux ] || die "this installer is for Linux and WSL. On Windows use install.ps1."

    # uv installs spot apart from everything else, and brings Python if there is none
    PATH="$HOME/.local/bin:$PATH"; export PATH
    if ! command -v uv >/dev/null 2>&1; then
        say "Getting uv (installs Python programs)"
        command -v curl >/dev/null 2>&1 || die "curl is missing"
        tmp="$(mktemp)"
        curl -fsSL https://astral.sh/uv/install.sh -o "$tmp" || die "could not download uv, check your connection"
        UV_INSTALL_DIR="$HOME/.local/bin" UV_NO_MODIFY_PATH=1 sh "$tmp" -q || die "uv did not install"
        rm -f "$tmp"
    fi

    say "Installing spot"
    uv tool install --quiet --force --reinstall --python '>=3.12' "spot @ $source" || die "see the message above"
    bin="$(uv tool dir --bin)"
    uv tool update-shell --quiet >/dev/null 2>&1 || true
    say "Done. $("$bin/spot" --version)"

    if [ -z "${SPOT_NO_LAUNCH:-}" ] && [ -t 1 ] && [ -t 2 ] && (: </dev/tty) 2>/dev/null; then
        exec "$bin/spot" </dev/tty
    fi
    echo "Open a new terminal and run: spot"
}

main
