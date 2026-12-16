# Änderungen

## 0.1.0

Erste veröffentlichte Fassung.

- Übergabesystem: Sessions automatisch dokumentieren, `/uebergabe` schreibt die inhaltliche Übergabe.
- Team-Seite `terminals.html` mit Zuständen aller Terminals, Ton und macOS-Mitteilung.
- Statusline mit Limits und Kontextfüllung, Erinnerung an die Übergabe kurz vor dem Limit.
- Skills `kommandozentrale` und `uebergabe`, Worktree-Helfer `neu` und `bin/wt-neu.sh`.
- Schwärzung typischer Schlüssel in allem, was aus Prompts, Titeln und Antworten gespeichert oder angezeigt wird
  (Aufgabe, Session-Titel, INDEX.md, Session-Dateien, Verlauf, terminals.json, Team-Seite, Mitteilung, Handy-Text, Log).
- `install.py` bietet die Befehle `team` und `neu` an (Link in `~/.local/bin`, sonst Alias in `~/.zshrc` mit Backup);
  `--raus` entfernt sie wieder.
- Plan zuerst: Vorlage `templates/WORKPLAN.example.md`, Skill `kommandozentrale` legt vor dem Start der Terminals mit dem
  Inhaber Ziel, Pakete und Rollen fest; jedes Terminal schreibt nur in seinen eigenen Abschnitt.
- Test `tests/test_schwaerzung.py`.
