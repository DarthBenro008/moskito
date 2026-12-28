#!/bin/sh
# Builds the moskito command from this checkout and links it into ~/.local/bin.
# To update: git pull, then run this again. Set MOSKITO_BIN to link it elsewhere.
set -eu
root=$(cd "$(dirname "$0")" && pwd)
bin=${MOSKITO_BIN:-$HOME/.local/bin}
command -v blood >/dev/null || { echo "Install Blood first: https://github.com/anomalyco/blood#get-started" >&2; exit 1; }
if [ -e "$bin/moskito" ] && [ ! -L "$bin/moskito" ]; then
    echo "$bin/moskito exists and is not a link made by this script. Move it or set MOSKITO_BIN." >&2
    exit 1
fi
mkdir -p "$root/dist" "$bin"
(cd "$root" && blood pkg fetch && blood build moskito.cli.main --release -o dist/moskito)
ln -sf "$root/dist/moskito" "$bin/moskito"
echo "Installed $bin/moskito"
case ":$PATH:" in *":$bin:"*) ;; *) echo "Add $bin to PATH to run it by name." ;; esac
