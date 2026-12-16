#!/usr/bin/env python3
"""Schreibt die von Claude verfasste Uebergabe in die Session-Datei (Fall A des Skills).
  uebergabe.py schreiben <session_id> --datei <markdown> [--aufgabe "..."] [--projekt <NAME>] [--status aktiv|pausiert|abgeschlossen]
  uebergabe.py zuordnen <session_id> --projekt <NAME>      Projekt setzen (wenn die Erkennung unklar war)
  uebergabe.py status <session_id> <status>
  uebergabe.py registrieren <session_id> --werkzeug codex [--cwd <Ordner>]   Session ohne Claude-Hooks anmelden (z.B. Codex)
Alles andere (Kopf, Technik, Verlauf, INDEX) erzeugt das Skript selbst."""
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hooklib as H  # noqa: E402


def arg(a, name, standard=None):
    return a[a.index(name) + 1] if name in a and a.index(name) + 1 < len(a) else standard


def main(a):
    if len(a) < 2:
        print(__doc__)
        return 1
    befehl, sid = a[0], a[1]
    if befehl == 'registrieren':
        # Fuer Werkzeuge ohne Claude-Hooks (Codex): Session anlegen wie beim SessionStart, Projekt aus dem Ordner erkennen.
        cwd = os.path.abspath(os.path.expanduser(arg(a, '--cwd', os.getcwd())))
        s = H.session_anlegen_oder_laden({'session_id': sid, 'cwd': cwd})
        s['werkzeug'] = arg(a, '--werkzeug', s.get('werkzeug') or 'codex')
        H.speichere_session(s)
        H.verlauf_schreiben(sid, 'hinweis', f'Session registriert ({s["werkzeug"]}) in {cwd}', 200)
        H.session_datei_schreiben(s)
        H.index_schreiben()
        print(f'ok: Session {sid} registriert, Projekt {s.get("projekt") or "UNKLAR"}, Ordner {cwd}')
        return 0
    s = H.lade_session(sid)
    if not s:
        print(f'FEHLER: Session {sid} ist nicht registriert (Hooks aktiv? ~/.claude/settings.json).')
        return 2
    proj = arg(a, '--projekt')
    if proj:
        if proj not in H.config()['projekte']:
            print(f'FEHLER: unbekanntes Projekt {proj}; erlaubt: {", ".join(H.config()["projekte"])}')
            return 3
        alt = H.session_datei(s)
        s['projekt'], s['projekt_sicher'] = proj, True
        neu = H.session_datei(s)
        if os.path.exists(alt) and alt != neu:
            os.makedirs(os.path.dirname(neu), exist_ok=True)
            shutil.move(alt, neu)
    if befehl == 'zuordnen':
        H.speichere_session(s)
        H.session_datei_schreiben(s)
        H.index_schreiben()
        print(f'ok: Session {H.kurz_id(sid)} gehoert zu {s["projekt"]}')
        return 0
    if befehl == 'status':
        st = a[2] if len(a) > 2 else ''
        if st not in ('aktiv', 'pausiert', 'abgeschlossen'):
            print('FEHLER: status aktiv|pausiert|abgeschlossen')
            return 3
        s['status'] = st
        H.speichere_session(s)
        H.session_datei_schreiben(s)
        H.index_schreiben()
        print(f'ok: Status {st}')
        return 0
    if befehl == 'schreiben':
        datei = arg(a, '--datei')
        if not datei or not os.path.exists(datei):
            print('FEHLER: --datei <markdown> fehlt')
            return 3
        with open(datei) as f:
            text = f.read()
        if len(text.strip()) < 40:
            print('FEHLER: Uebergabe zu kurz')
            return 3
        aufg = arg(a, '--aufgabe')
        if aufg:
            s['aufgabe'] = H.kuerzen(aufg, 90)
        st = arg(a, '--status')
        if st in ('aktiv', 'pausiert', 'abgeschlossen'):
            s['status'] = st
        if not s.get('projekt'):
            print('FEHLER: Projekt unklar; zuerst `uebergabe.py zuordnen <id> --projekt NAME`')
            return 4
        pfad = H.uebergabe_block_setzen(s, text)
        H.verlauf_schreiben(sid, 'hinweis', 'Uebergabe von Claude gespeichert', 100)
        H.index_schreiben()
        print(f'ok: Uebergabe gespeichert in {pfad}')
        print(f'Fortsetzen spaeter mit: {H.fortsetzen_befehl(s)}')
        return 0
    print(__doc__)
    return 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
