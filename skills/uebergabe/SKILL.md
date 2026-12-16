---
name: uebergabe
description: Übergabe zwischen Claude-Code-Sessions und Accounts. Fall A sichert die laufende Arbeit im Übergabeordner (Standard ~/.claude-handoffs); Fall B zeigt alle dokumentierten Sessions und setzt eine fort. Nutzen bei "/uebergabe", "Übergabe schreiben", "wo war ich", "Session fortsetzen", "Accountwechsel", vor dem Nutzungslimit.
argument-hint: "[sichern|fortsetzen|<Session-ID oder Nummer>] [Notiz]"
---

# /uebergabe

Du arbeitest mit dem Übergabesystem im Basisordner `${CLAUDE_HANDOFFS_DIR:-~/.claude-handoffs}` (Skripte in `bin/`, nur Standard-Python,
keine API-Kosten). Unten steht `$ROOT` für diesen Ordner.
Die Session-ID dieser Session steht im SessionStart-Kontext ("Diese Session: <id>"). Fehlt sie, finde sie mit
`python3 $ROOT/bin/uebersicht.py --fuer-cwd "$PWD"` (neueste aktive Session in diesem Ordner); sind es mehrere oder keine, frag nach.

Argumente: `$ARGUMENTS` (leer = selbst entscheiden: läuft hier eine Aufgabe mit Gesprächsverlauf, ist es Fall A; frische Session ohne Arbeit = Fall B).

## Regeln
- Nichts im Anwendungscode ändern, nichts committen oder pushen, keine Prozesse beenden, nichts aus dem Repo löschen.
- Keine Secrets, Keys, Tokens, Passwörter in die Übergabe (auch nicht gekürzt).
- Projekte nie vermischen. Steht im Kontext "Projekt: UNKLAR", frag zuerst, zu welchem Projekt die Session gehört (Liste in
  `$ROOT/config.json`), und setze es mit `python3 $ROOT/bin/uebergabe.py zuordnen <session_id> --projekt <NAME>`.
- Knapp und konkret. Keine Selbstbeschreibung des Vorgehens, nur Inhalt.

## Fall A: laufende Arbeit sichern (`sichern` oder laufende Aufgabe)
1. Stand erfassen: Gesprächsverlauf dieser Session (was wollte der Nutzer, was ist getan, was ist offen), dazu `git status --short`,
   `git log -5 --oneline`, Branch, Worktree, laufende Hintergrundagenten/-befehle, offene Fragen, Entscheidungen mit Begründung.
   Vorhandene Arbeitspläne und Issue-Listen dieser Aufgabe nennen (Pfad), nicht abschreiben.
2. Schreibe die Übergabe als Markdown in eine Temp-Datei (z.B. `/tmp/uebergabe-<session_id>.md`) mit genau diesen Abschnitten:
   `## Aktuelle Aufgabe` (ein Absatz: Ziel in den Worten des Nutzers, Stand in einem Satz)
   `## Bereits umgesetzt` (Liste, mit Commits/Dateien)
   `## Architekturentscheidungen` (Liste: Entscheidung, Grund)
   `## Betroffene Dateien` (Liste mit Pfaden relativ zum Repo)
   `## Offene Bugs` (Liste mit Beleg oder "keine bekannt")
   `## Testergebnisse` (was lief, Ergebnis mit Zahlen; "nicht getestet" ehrlich benennen)
   `## Nächste Schritte` (nummeriert, konkret, in Reihenfolge; erster Schritt so, dass eine neue Session sofort loslegen kann)
   `## Wichtig für eine neue Session` (Fallen, Absprachen mit anderen Sessions, Freigaben, Deploy-Stand, was der Nutzer entscheiden muss)
3. Speichern: `python3 $ROOT/bin/uebergabe.py schreiben <session_id> --datei /tmp/uebergabe-<session_id>.md --aufgabe "<kurze Aufgabenbezeichnung, max 80 Zeichen>" --status <aktiv|pausiert|abgeschlossen>`
   (pausiert, wenn der Nutzer jetzt wechselt oder aufhört; abgeschlossen nur, wenn die Aufgabe wirklich fertig und abgenommen ist).
4. Wenn die Aufgabe ein Projektthema dauerhaft verändert (neue Architektur, neue Regel, neuer Dauerzustand), ergänze 1 bis 3 Zeilen in
   `$ROOT/<PROJEKT>/PROJECT.md` unter "Dauerhafte Themen" (nur ergänzen, nichts löschen; Datei anlegen, wenn sie fehlt).
5. Antworte in zwei bis vier Zeilen: Datei gespeichert (Pfad), Status, der Befehl zum Fortsetzen (steht in der Ausgabe von uebergabe.py),
   und falls andere Sessions oder Agenten parallel laufen, der Hinweis, dass deren Stand nur in ihren eigenen Sessions gesichert ist.

## Fall B: Arbeit fortsetzen (`fortsetzen`, neue Session ohne Aufgabe, oder eine Session-ID/Nummer als Argument)
1. `python3 $ROOT/bin/uebersicht.py` ausführen und dessen Text wiedergeben (alle Projekte, offene Sessions mit Status, Aufgabe,
   Branch, Ordner, Fortsetzen-Befehl, Terminal-Empfehlung). Das aktuell geöffnete Projekt zuerst nennen. Zahl der dokumentierten Sessions je Projekt nennen.
2. Empfehlung: ein Terminal je offener Aufgabe, die parallel weiterlaufen soll; je Terminal Projekt, Arbeitsordner (Worktree!) und Aufgabe.
   Beispiel-Form:
   `projekt-a: 2 Sessions / Terminal 1: Suche verbessern (Ordner ..., Befehl ...) / Terminal 2: ... / projekt-b: 1 Session / Terminal 3: ...`
   Hinweis: ein Fortsetzen-Befehl `claude --resume <id>` öffnet die alte Session mit Verlauf; wer nur die Übergabe lesen will, liest die Datei.
3. Nennt der Nutzer eine Nummer oder Session-ID: lies deren Datei (`uebersicht.py --session <id>` liefert den Pfad), gib "Aktuelle Aufgabe" und
   "Nächste Schritte" wieder und frag, ob du HIER weitermachen sollst (dann lies auch `<PROJEKT>/PROJECT.md`, die genannten Pläne
   und arbeite den ersten nächsten Schritt ab) oder ob die Session im richtigen Terminal mit dem Fortsetzen-Befehl geöffnet wird.
   Liegt die Session in einem anderen Worktree/Ordner als dieser, sag das deutlich und nenne den Befehl, statt im falschen Ordner zu arbeiten.
4. Doppelte Terminals vermeiden: ist eine Session laut Übersicht gerade "aktiv" (anderes Terminal arbeitet), nicht dieselbe Aufgabe hier nochmal starten.

## Accountwechsel (Kurzanleitung, auf Nachfrage)
Fall A ausführen, dann im Terminal `/logout`, dann `claude` neu starten und `/login` mit dem anderen Account. `~/.claude` (Skills, Hooks,
Statusline) und der Übergabeordner bleiben lokal und gelten für beide Accounts. Danach in jedem Terminal `/uebergabe` (Fall B).
