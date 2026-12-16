# claude-terminal-team

Version 0.1.0 (siehe `CHANGELOG.md`).

**Nur macOS.** Voraussetzungen: [Claude Code](https://docs.claude.com/en/docs/claude-code), Python 3.9 oder neuer, git.

Mehrere Claude-Code-Terminals parallel führen, ohne den Überblick zu verlieren. Nur Standard-Python und git (lesend),
keine API-Kosten, keine Modellaufrufe in der Automatik.

- **Übergabesystem:** Jede Session wird automatisch dokumentiert (Prompts, Claudes letzte Antworten, Kompaktierungen, git-Stand).
  Mit `/uebergabe` schreibt Claude eine inhaltliche Übergabe (Fall A) oder zeigt alle offenen Sessions mit Fortsetzen-Befehl (Fall B).
- **Team-Seite:** `terminals.html` zeigt live, welches Terminal arbeitet, fertig ist, eine Frage hat oder eine Freigabe braucht,
  dazu Übergaben zwischen den Terminals als Pfeile. Ton und macOS-Mitteilung, wenn dich ein Terminal braucht.
- **Statusline:** Projekt, Branch, 5-Stunden- und Wochenlimit, Kontextfüllung. Kurz vor dem Limit bittet der Stop-Hook Claude,
  die Übergabe zu schreiben.
- **Skills:** `kommandozentrale` (ein Terminal sammelt Fragen aller anderen und gibt Antworten wörtlich weiter) und `uebergabe`.
- **Worktrees:** `neu` (interaktiv) und `bin/wt-neu.sh <projekt> <claude|codex|cursor> <thema>` legen je Tool und Thema einen Worktree an.

## In 3 Minuten startklar

```bash
# 1. Holen
git clone https://github.com/maarrleeeen/claude-terminal-team.git
cd claude-terminal-team

# 2. Vorschau: zeigt nur, was in ~/.claude/settings.json käme, ändert nichts
python3 install.py --nur-anzeigen

# 3. Installieren: kopiert nach ~/.claude-handoffs, Skills nach ~/.claude/skills,
#    trägt Hooks und Statusline in ~/.claude/settings.json ein (vorher Backup)
#    und fragt, ob die Befehle team und neu angelegt werden sollen
python3 install.py

# 4. Wieder entfernen: Hooks, Statusline, die Befehle team und neu und die beiden Skills raus (vorher Backup), deine Daten bleiben
python3 install.py --raus
```

Nach der Installation:
1. `~/.claude-handoffs/config.json` anpassen: `inhaber` (dein Name auf der Team-Seite) und `projekte` mit Repo-Pfad und Mustern
   zur Erkennung (Vorlage: `config.example.json`).
2. Claude Code neu starten. `team` öffnet die Team-Seite, `team liste` zeigt sie als Text.
   Den Befehl `team` (und `neu`) legt `install.py` auf Nachfrage als Link in `~/.local/bin` an. Steht dieser Ordner nicht
   im `PATH`, bietet es zusätzlich Aliase in `~/.zshrc` an (vorher Backup). `--befehle` legt sie ohne Rückfrage an,
   `--ohne-befehle` gar nicht. Ohne Befehl geht es mit vollem Pfad: `~/.claude-handoffs/bin/team`.
3. Terminals per `/rename Terminal 2` benennen oder den ersten Auftrag mit „Du bist Terminal 2“ beginnen.

Optional: `python3 install.py --launchd` schreibt einen LaunchAgent, der alle 10 Minuten einen Checkpoint schreibt
(gestartet wird er erst mit dem angezeigten `launchctl`-Befehl).
Anderer Basisordner: `CLAUDE_HANDOFFS_DIR=/pfad python3 install.py` (wird in die Hook-Befehle übernommen).

## Wo nutze ich das?

Überall, wo Claude Code im Terminal läuft. Die Hooks, Skills und die Statusline gelten dann automatisch.

| Wo | Wie |
|---|---|
| Mac-Terminal (Terminal, iTerm, Ghostty …) | je Aufgabe ein Fenster oder Tab, darin `claude` |
| Cursor | integriertes Terminal oder die Claude-Code-Erweiterung, je Aufgabe ein Tab |
| VS Code | genauso: integriertes Terminal oder die Claude-Code-Erweiterung, je Aufgabe ein Tab |

Hinweis: Cursors eigener Agent nutzt Skills und Hooks nicht und erscheint nicht auf der Team-Seite. Er kann aber
mitarbeiten, ohne den anderen in die Quere zu kommen: `neu` → Cursor legt ihm einen eigenen Worktree an.

## So sieht ein Arbeitstag aus

1. **Plan schreiben lassen:** Terminal 1 starten und `/kommandozentrale start` eingeben. Es klärt mit dir Ziel und
   Erfolgskriterien, legt `WORKPLAN-<thema>.md` im Projekt an (Vorlage `templates/WORKPLAN.example.md`), schlägt
   Aufgabenpakete und Rollen vor und trägt sie erst nach deinem Ok ein. Ab dann sammelt es die Fragen aller anderen.
2. **Weitere Terminals öffnen und benennen:** je Aufgabe eins, per `/rename Terminal 2` oder mit einem ersten Auftrag,
   der mit „Du bist Terminal 2“ beginnt. Die Starttexte dafür liefert `team befehle`. Jedes Terminal liest beim Start
   den Plan und schreibt seinen Stand nur in seinen eigenen Abschnitt.
3. **`team` öffnen:** Die Seite zeigt, wer arbeitet, wer fertig ist und wer dich braucht.
4. **Fragen in Terminal 1 beantworten:** Es gibt deine Antworten wörtlich an das zuständige Terminal weiter.
5. **Vor Feierabend `/uebergabe`** in jedem Terminal: Der Stand ist gesichert, und am nächsten Tag geht es mit dem
   angezeigten Fortsetzen-Befehl weiter.

## Was automatisch passiert

| Wann | Was | Wo |
|---|---|---|
| Session-Start | Session registrieren, Projekt erkennen, kurzen Kontext an Claude geben | `.state/aktiv/<id>.json` |
| Jeder Prompt / jede Antwort | Prompt (400 Zeichen) und Claudes letzte Antwort (900 Zeichen) in den Verlauf; Team-Seite aktualisieren | `.state/verlauf/<id>.jsonl`, `terminals.json` |
| Kompaktierung | Zusammenfassung (2500 Zeichen) in den Verlauf | Hook PostCompact |
| alle 10 Minuten (optional) | Technischer Stand und Verlauf in die Session-Datei, `INDEX.md` neu | `bin/checkpoint.py --alle` |
| Session-Ende, Limit-Abbruch | Status pausiert, Checkpoint | Hooks SessionEnd, StopFailure |
| Statusline | Limits anzeigen und merken; ab `schwellen.sichern` höchstens einmal je Stunde die Bitte an Claude, `/uebergabe` zu schreiben | `bin/statusline.py`, Stop-Hook |

Session-Dateien liegen unter `<Basisordner>/<projekt>/sessions/<id>.md`, unklare unter `_UNKLAR/`.

## Sicherheit und Datenschutz

- **Prompts und Antworten bleiben lokal.** Sie liegen nur im Basisordner (`~/.claude-handoffs`). Die Skripte legen ihre
  Dateien mit den Rechten 600 an (nur dein Benutzer kann sie lesen und schreiben). Typische Schlüssel
  (JWTs mit allen drei Teilen, API-Keys von Anthropic/OpenAI, Stripe, Google, Supabase, GitHub, GitLab, npm, AWS und Slack,
  private Schlüssel im PEM-Block, Passwörter in URLs, Zuweisungen wie `secret=…`, `token: …` oder `*_API_KEY=…`, Authorization-Header) werden durch
  `[SECRET]` ersetzt, bevor etwas gespeichert oder angezeigt wird: Verlauf, Aufgabe und Session-Titel, `INDEX.md`,
  Session-Dateien, `terminals.json`, Team-Seite, Mitteilung.
  Das prüft `tests/test_schwaerzung.py` (siehe „Testen“). Sicherheitsprobleme bitte wie in `SECURITY.md` beschrieben melden.
- **Handy-Push über ntfy.sh ist standardmäßig aus.** Erst `bin/melden.py handy an` schaltet ihn ein. Dann geht bei einer
  Meldung nur „Terminal X braucht dich“ bzw. „Terminal X ist fertig“ an den öffentlichen Server ntfy.sh, kein Text aus
  Prompts, Antworten oder Fragen. X ist die Nummer aus „Terminal N“; heißt eine Sitzung anders, steht dort ihre Kurz-ID
  statt des Namens oder Ordners. Der Kanalname ist zufällig erzeugt, aber nicht verschlüsselt: Wer ihn kennt, sieht diese Meldungen.
- **Die Team-Seite lädt eine Schrift von Google Fonts.** Beim Öffnen von `terminals.html` fragt der Browser also bei Google an.
- **`nach_worktree` in `config.json` ist ein Shell-Befehl.** `neu` führt ihn im neuen Worktree aus, `bin/wt-neu.sh` zeigt
  ihn nur an. Trag dort nur Befehle ein, denen du vertraust (z.B. `npm ci`). `dateien_kopieren` nimmt nur relative Pfade
  innerhalb des Repos; absolute Pfade und `..` werden übersprungen.
- **Vor jeder Änderung an `~/.claude/settings.json` wird ein Backup angelegt** (`settings.json.bak-<Datum>-<Uhrzeit>`),
  durch `install.py` und `bin/melden-einrichten.py`.

## Testen

```bash
python3 tests/test_schwaerzung.py
```

Prüft jedes erkannte Schlüsselformat einzeln mit erfundenen Platzhaltern. Installiert außerdem in einen Wegwerf-Ordner
(eigenes `HOME`, eigener Basisordner), ruft die Hooks mit erfundenen Schlüsseln auf und prüft, dass sie in keiner Datei unter
dem Basisordner vorkommen. Dein `~/.claude` und dein Basisordner bleiben unberührt.

## Grenzen

- Die inhaltliche Übergabe schreibt nur Claude selbst (`/uebergabe`). Ist das Limit schon erschöpft, bleiben Verlauf und git-Stand.
- Limit-Prozente kommen nur aus der Statusline und erst nach der ersten Antwort einer Session.
- Das Transkript-Format (Titel, Session-Name) ist intern und kann sich ändern; es wird nur als Hilfsname gelesen.

## Lizenz

MIT, siehe `LICENSE`.
