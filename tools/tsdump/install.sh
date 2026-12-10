#!/usr/bin/env bash
# Installs tsdump into ~/.local/bin and puts that folder on PATH. No sudo needed.
#   curl -fsSL https://raw.githubusercontent.com/stazsh/pr-media/<ref>/tools/tsdump/install.sh | TSDUMP_REF=<ref> bash
set -euo pipefail

REF="${TSDUMP_REF:-main}"
BIN="$HOME/.local/bin"
URL="https://raw.githubusercontent.com/stazsh/pr-media/$REF/tools/tsdump/tsdump.py"

fail() { echo "tsdump install: $*" >&2; exit 1; }

command -v python3 >/dev/null || fail "python3 is needed; install it and run this again."
python3 -c 'import sys; sys.exit(sys.version_info < (3, 9))' || fail "python3 3.9 or newer is needed."
command -v curl >/dev/null || fail "curl is needed."

mkdir -p "$BIN"
curl -fsSL "$URL" -o "$BIN/tsdump.download" || fail "couldn't download $URL"
head -n 1 "$BIN/tsdump.download" | grep -q python3 || fail "the download isn't the tsdump script: $URL"
mv "$BIN/tsdump.download" "$BIN/tsdump"
chmod 755 "$BIN/tsdump"
echo "Installed $BIN/tsdump ($REF)"

case "$(basename "${SHELL:-}")" in
	zsh) rc="$HOME/.zshrc" ;;
	bash) rc="$HOME/.bashrc"; [[ "$(uname)" == Darwin ]] && rc="$HOME/.bash_profile" ;;
	*) rc="" ;;
esac
line='export PATH="$HOME/.local/bin:$PATH"'
if [[ ":$PATH:" == *":$BIN:"* ]]; then
	echo "$BIN is already on PATH."
elif [[ -z "$rc" ]]; then
	echo "Add $BIN to PATH in your shell's startup file yourself: your shell is ${SHELL:-unknown}."
elif grep -qsF "$line" "$rc"; then
	echo "$rc already adds $BIN to PATH; open a new terminal."
else
	printf '\n# tsdump\n%s\n' "$line" >> "$rc"
	echo "Added $BIN to PATH in $rc; open a new terminal, or run: source $rc"
fi

command -v frappectl >/dev/null || echo "Note: tsdump reads through frappectl, which isn't on PATH yet."
echo "Run: tsdump --help"
