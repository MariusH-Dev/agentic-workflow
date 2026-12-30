#!/bin/sh
# Zeigt ein Dokument im Popup-Pane: ohne Argument docs/cheatsheet.md,
# mit "setup" docs/setup.md, mit "workflow" docs/workflow.md.
# Mit glow formatiert, sonst roh in less.
set -eu
ROOT="$(cd "$(dirname "$0")" && pwd)"
case "${1:-cheatsheet}" in
  setup) DOC="$ROOT/docs/setup.md" ;;
  workflow) DOC="$ROOT/docs/workflow.md" ;;
  *) DOC="$ROOT/docs/cheatsheet.md" ;;
esac
[ -f "$DOC" ] || DOC="$ROOT/README.md"
if command -v glow >/dev/null 2>&1; then
  glow -p "$DOC"
else
  less -R "$DOC"
fi
