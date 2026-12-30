#!/usr/bin/env bash
# Verlinkt jeden Skill unter skills/ in die Skill-Verzeichnisse beider Harnesses:
#   ~/.claude/skills  Claude Code
#   ~/.agents/skills  Codex und andere Agent-Skills-kompatible Harnesses (Codex folgt Symlinks)
# Jeder Eintrag ist ein Symlink in dieses Repo; ein git pull aktualisiert beide.
# Idempotent: ein zweiter Lauf aendert nichts. Links in dieses Repo, deren Ziel es nicht
# mehr gibt (entfernte Skills), werden entfernt. Mit --unlink werden alle Links entfernt.
set -euo pipefail

REPO="$(cd "$(dirname "$0")/.." && pwd)"
DESTS=("$HOME/.claude/skills" "$HOME/.agents/skills")
MODE="${1:-link}"

names=(); srcs=()
while IFS= read -r -d '' skill_md; do
  src="$(dirname "$skill_md")"
  names+=("$(basename "$src")"); srcs+=("$src")
done < <(find "$REPO/skills" -mindepth 2 -maxdepth 2 -name SKILL.md -print0)

for DEST in "${DESTS[@]}"; do
  if [ -L "$DEST" ]; then
    resolved="$(readlink -f "$DEST")"
    case "$resolved" in "$REPO"|"$REPO"/*)
      echo "Fehler: $DEST ist ein Symlink in dieses Repo ($resolved). Entfernen und neu starten." >&2; exit 1;;
    esac
  fi
  mkdir -p "$DEST"
  for link in "$DEST"/*; do
    [ -L "$link" ] || continue
    case "$(readlink "$link")" in "$REPO/skills/"*)
      [ -e "$link" ] || { rm "$link"; echo "entfernt $link (Skill gibt es nicht mehr)"; };;
    esac
  done
  for i in "${!names[@]}"; do
    name="${names[$i]}"; src="${srcs[$i]}"; target="$DEST/$name"
    if [ "$MODE" = "--unlink" ]; then
      [ -L "$target" ] && rm "$target" && echo "entfernt $target" || true
      continue
    fi
    if [ -e "$target" ] && [ ! -L "$target" ]; then
      echo "Fehler: $target existiert als echtes Verzeichnis, nicht als Link. Von Hand entscheiden." >&2; exit 1
    fi
    if [ "$(readlink "$target" 2>/dev/null || true)" = "$src" ]; then
      echo "ok      $name ($DEST)"
    else
      ln -sfn "$src" "$target"; echo "verlinkt $name -> $src ($DEST)"
    fi
  done
done
