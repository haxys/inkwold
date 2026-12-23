#!/bin/sh
# Installs Inkwold for whoever runs it, or brings it up to date. It needs no administrator.
#   curl -LsSf @LATEST@/install.sh | sh
# Worlds and saves are never touched. To take it off again: uv tool uninstall inkwold
set -eu

main() {
    from='@FROM@'

    uv=$(find_uv)
    if [ -z "$uv" ]; then
        echo 'Inkwold needs uv, which looks after Python for it. Installing uv first.'
        { script=$(curl -LsSf 'https://astral.sh/uv/@UV@/install.sh') && printf '%s\n' "$script" | sh; } || true
        uv=$(find_uv)
        [ -n "$uv" ] || stop 'uv could not be installed. See https://docs.astral.sh/uv, then run this again.'
    fi

    echo 'Installing Inkwold @VERSION@...'
    "$uv" tool install --quiet --force --no-config --python 3.15 \
        --constraints "$from/constraints.txt" "inkwold @ $from/@WHEEL@" ||
        stop 'Inkwold was not installed. What went wrong is above. If uv is old, try: uv self update'

    bin=$("$uv" tool dir --bin)
    echo
    echo 'Inkwold @VERSION@ is installed.'
    case ":$PATH:" in
        *":$bin:"*) ;;
        *)
            "$uv" tool update-shell --quiet || true
            echo 'Open a new terminal first, so that it can find the command.'
            ;;
    esac
    echo 'Play an example:   inkwold serve cairnhold'
    echo 'Make your own:     inkwold init "My World"'
}

find_uv() {
    command -v uv 2>/dev/null && return
    for place in "${XDG_BIN_HOME:-}" "${XDG_DATA_HOME:-$HOME/.local/share}/../bin" "$HOME/.local/bin" "$HOME/.cargo/bin"; do
        if [ -x "$place/uv" ]; then
            echo "$place/uv"
            return
        fi
    done
}

stop() {
    echo "$1" >&2
    exit 1
}

# Called last, so that half a download does nothing.
main
