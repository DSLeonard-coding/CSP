#!/bin/sh
set -eu

REPO_URL="https://github.com/DSLeonard-coding/CSP"
REF="${CSP_REF:-master}"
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

ensure_env_file() {
    mkdir -p "$HOME/.local/bin"
    if [ ! -f "$HOME/.local/bin/env" ]; then
        cat > "$HOME/.local/bin/env" <<'ENVEOF'
#!/bin/sh
case ":${PATH}:" in
    *:"$HOME/.local/bin":*)
        ;;
    *)
        export PATH="$HOME/.local/bin:$PATH"
        ;;
esac
ENVEOF
    fi
}

ensure_uv
ensure_env_file

TMP_DIR="$(mktemp -d)"
trap 'rm -rf "$TMP_DIR"' EXIT

wget -qO "$TMP_DIR/repo.tar.gz" "$REPO_URL/archive/$REF.tar.gz"
mkdir -p "$TMP_DIR/src" "$DEST"
tar -xz --strip-components=1 -f "$TMP_DIR/repo.tar.gz" -C "$TMP_DIR/src"

cp -r "$TMP_DIR/src/dist/." "$DEST/"

#Inject .gitignores:
IGNORE_DST="$DEST/.gitignore"
touch "$IGNORE_DST"
if [ -s "$IGNORE_DST" ] && [ -n "$(tail -c1 "$IGNORE_DST")" ]; then
    echo >> "$IGNORE_DST"
fi

added=0
while IFS= read -r line; do
    [ -n "$line" ] || continue
    if ! grep -qxF -- "$line" "$IGNORE_DST"; then
        if [ "$added" -eq 0 ]; then
            echo "# added by DSLeonard-coding/CSP" >> "$IGNORE_DST"
        fi
        printf '%s\n' "$line" >> "$IGNORE_DST"
        added=$((added + 1))
    fi
done <<'EOF'
.csp_build/
source-overrides.cmake
package-lock.local.cmake
.developing
EOF

if [ "$added" -gt 0 ]; then
    echo "added $added entries to $IGNORE_DST" >&2
fi
uv tool install "git+https://github.com/DSLeonard-coding/csp.git@${REF}"
echo "CSP package manager installed via uv (uv tool uninstall csp to remove).  Use csp -h for help"
echo "   You will use the csp cli tool to lock your project's dependencies before committing."

