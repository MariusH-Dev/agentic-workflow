#!/usr/bin/env bash
# Installiert die Skills fuer Claude Code und Codex. Nur eigene Links werden entfernt.
set -euo pipefail

REPO="$(cd "$(dirname "$0")/.." && pwd -P)"
: "${HOME:?HOME fehlt}"
DESTS=("$HOME/.claude/skills" "$HOME/.agents/skills")
MODE="${1:-link}"
if [[ $# -gt 1 || ( "$MODE" != "link" && "$MODE" != "--unlink" ) ]]; then
  echo "Aufruf: $0 [--unlink]" >&2
  exit 2
fi

# Erst beide Ziele pruefen, damit ein Namenskonflikt keine halbe Installation erzeugt.
for dest in "${DESTS[@]}"; do
  if [[ -d "$dest" ]]; then
    resolved="$(cd "$dest" && pwd -P)"
    case "$resolved" in
      "$REPO"|"$REPO"/*) echo "Abbruch: $dest liegt im Projekt." >&2; exit 1 ;;
    esac
  elif [[ -L "$dest" || -e "$dest" ]]; then
    echo "Abbruch: $dest ist kein nutzbares Verzeichnis." >&2
    exit 1
  fi
  [[ "$MODE" == "link" ]] || continue
  for skill in "$REPO"/skills/*/SKILL.md; do
    [[ -f "$skill" ]] || continue
    src="$(dirname "$skill")"
    target="$dest/${src##*/}"
    if [[ -e "$target" || -L "$target" ]]; then
      [[ -L "$target" && "$(readlink "$target")" == "$src" ]] && continue
      echo "Abbruch: $target ist bereits belegt. Bestehende Skills bleiben erhalten." >&2
      exit 1
    fi
  done
done

for dest in "${DESTS[@]}"; do
  if [[ "$MODE" == "link" ]]; then
    mkdir -p "$dest"
  fi
  for target in "$dest"/*; do
    [[ -L "$target" ]] || continue
    src="$REPO/skills/${target##*/}"
    [[ "$(readlink "$target")" == "$src" ]] || continue
    if [[ "$MODE" == "--unlink" || ! -f "$src/SKILL.md" ]]; then
      unlink "$target"
      echo "entfernt $target"
    fi
  done
  [[ "$MODE" == "link" ]] || continue
  for skill in "$REPO"/skills/*/SKILL.md; do
    [[ -f "$skill" ]] || continue
    src="$(dirname "$skill")"
    target="$dest/${src##*/}"
    [[ -L "$target" ]] && continue
    ln -s "$src" "$target"
    echo "verlinkt $target -> $src"
  done
done
