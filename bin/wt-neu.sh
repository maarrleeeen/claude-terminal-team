#!/bin/bash
# Neuer Worktree fuer ein Tool: wt-neu.sh <projekt> <claude|codex|cursor> <thema>
# Projekte und Pfade kommen aus config.json (Felder hauptrepo, basis, worktree_ordner, dateien_kopieren, nach_worktree).
# nach_worktree ist ein Shell-Befehl; dieses Skript zeigt ihn nur an, bin/neu fuehrt ihn aus.
# Ergebnis: <worktree_ordner>/<tool>-<thema>, Branch <tool>/<thema>
set -euo pipefail
BIN="$(cd "$(dirname "$0")" && pwd)"
PY="${PYTHON:-python3}"
feld() { "$PY" "$BIN/hooklib.py" feld "$P" "$1"; }
P="${1:-}"; T="${2:-}"; S="${3:-}"
if [ -z "$P" ] || ! "$PY" "$BIN/hooklib.py" feld "$P" hauptrepo >/dev/null 2>&1; then
  echo "Projekt unbekannt. Vorhanden laut config.json:"; "$PY" "$BIN/hooklib.py" projekte | sed 's/^/  /'; exit 1
fi
case "$T" in claude|codex|cursor) ;; *) echo "Tool: claude, codex oder cursor"; exit 1 ;; esac
[[ "$S" =~ ^[a-z0-9][a-z0-9-]*$ ]] || { echo "Thema: nur a-z, 0-9 und Bindestrich, z.B. 42-fix"; exit 1; }
REPO="$(feld hauptrepo)"
BASE="$(feld basis)"; BASE="${BASE:-origin/main}"
WTO="$(feld worktree_ordner)"; WTO="${WTO:-$REPO-wt}"
[ -d "$REPO" ] || { echo "Hauptrepo fehlt: $REPO (config.json, Feld hauptrepo)"; exit 1; }
ZIEL="$WTO/$T-$S"
[ -e "$ZIEL" ] && { echo "Existiert schon: $ZIEL"; exit 1; }
git -C "$REPO" fetch origin --quiet || echo "Warnung: fetch fehlgeschlagen, Basis $BASE ist der lokale Stand"
mkdir -p "$WTO"
git -C "$REPO" worktree add --no-track "$ZIEL" -b "$T/$S" "$BASE"
# Je Zeile ein Pfad relativ zum Repo; absolute Pfade und .. werden abgelehnt, damit nichts ausserhalb von Repo und Worktree landet.
while IFS= read -r d; do
  [ -n "$d" ] || continue
  case "/$d/" in
    //*|*/../*) echo "Uebersprungen (nur relative Pfade ohne ..): $d"; continue ;;
  esac
  if [ -f "$REPO/$d" ]; then cp "$REPO/$d" "$ZIEL/$d"; fi
done <<< "$(feld dateien_kopieren)"
echo "Fertig: $ZIEL (Branch $T/$S von $BASE)"
NACH="$(feld nach_worktree)"
[ -n "$NACH" ] && echo "Danach: cd \"$ZIEL\" && $NACH"
exit 0
