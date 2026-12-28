#!/bin/sh
# Builds the moskito command and links it into ~/.local/bin. Run it again to update.
#   curl -fsSL https://raw.githubusercontent.com/DarthBenro008/moskito/main/install.sh | sh
# In a checkout it builds that checkout. Otherwise it keeps one in ~/.moskito.
# MOSKITO_BIN, MOSKITO_HOME and MOSKITO_REF (a branch, tag or commit) change where and what.
set -eu
main() {
    stop() { echo "moskito: $1" >&2; exit 1; }
    bin=${MOSKITO_BIN:-$HOME/.local/bin}
    command -v blood >/dev/null || stop "install Blood first: https://github.com/anomalyco/blood#get-started"
    command -v clang >/dev/null || stop "install clang first, for example with: sudo apt install clang"
    if [ -e "$bin/moskito" ] && [ ! -L "$bin/moskito" ]; then
        stop "$bin/moskito exists and is not a link made by this script. Move it or set MOSKITO_BIN."
    fi
    root=$(cd "$(dirname "$0")" && pwd)
    if [ ! -f "$0" ] || [ ! -f "$root/cli/main.blood" ]; then
        root=${MOSKITO_HOME:-$HOME/.moskito}
        command -v git >/dev/null || stop "install git first"
        [ -d "$root/.git" ] || git init -q "$root"
        git -C "$root" fetch -q --depth 1 "${MOSKITO_REPO:-https://github.com/DarthBenro008/moskito.git}" "${MOSKITO_REF:-main}"
        # Refuses to overwrite local edits.
        git -C "$root" checkout -q --detach FETCH_HEAD
    fi
    mkdir -p "$root/dist" "$bin"
    echo "Building moskito. This takes about a minute."
    # The compiler version comes from workspace.blood and is downloaded when missing.
    (cd "$root" && export BLOOD_TOOLCHAIN_AUTO=1 && blood pkg fetch && blood build moskito.cli.main --release -o dist/moskito) </dev/null
    ln -sf "$root/dist/moskito" "$bin/moskito"
    echo "Installed $bin/moskito. Start with: moskito new blog"
    case ":$PATH:" in *":$bin:"*) ;; *) echo "Add $bin to PATH to run it by name." ;; esac
}
main
