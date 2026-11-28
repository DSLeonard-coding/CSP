#!/bin/sh
set -eu

REPO_URL="https://github.com/DSLeonard-coding/DSLGetRepos"
REF="${DSL_GET_REPO_REF:-master}"
DEST="${1:-.}"

ensure_uv() {
    if command -v uv >/dev/null 2>&1; then
        return 0
    fi
    if [ -x "$HOME/.local/bin/uv" ]; then
        PATH="$HOME/.local/bin:$PATH"
        export PATH
        return 0
    fi
    echo "uv not found; installing..." >&2
    if command -v curl >/dev/null 2>&1; then
        curl -LsSf https://astral.sh/uv/install.sh | sh
    elif command -v wget >/dev/null 2>&1; then
        wget -qO- https://astral.sh/uv/install.sh | sh
    else
        echo "error: need curl or wget to install uv" >&2
        return 1
    fi
    PATH="$HOME/.local/bin:$PATH"
    export PATH
}

ensure_uv

TMP_DIR="$(mktemp -d)"
trap 'rm -rf "$TMP_DIR"' EXIT

wget -qO "$TMP_DIR/repo.tar.gz" "$REPO_URL/archive/$REF.tar.gz"
mkdir -p "$TMP_DIR/src" "$DEST"
tar -xz --strip-components=1 -f "$TMP_DIR/repo.tar.gz" -C "$TMP_DIR/src"

cp -r "$TMP_DIR/src/dist/." "$DEST/"