#!/usr/bin/env python3
"""Checkpoint ohne Modell: python3 checkpoint.py --alle | <session_id> [...]
Schreibt je Session die Markdown-Datei (Kopf, Technik, Verlauf; der Uebergabe-Block von Claude bleibt), setzt
Status aktiv/pausiert nach Alter von Transkript und letztem Hook, und baut INDEX.md neu. Laeuft per Scheduler (z.B. launchd, siehe install.py --launchd) alle 10 Minuten."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hooklib as H  # noqa: E402


def einzeln(s: dict) -> str:
    try:
        if not s.get('aufgabe'):
            s['aufgabe'] = H.titel_aus_transkript(s.get('transcript_path'))
        pfad = H.session_datei_schreiben(s)
        return f'ok {H.kurz_id(s["session_id"])} {H.status_berechnen(s)} -> {os.path.relpath(pfad, H.ROOT)}'
    except Exception as e:
        H.protokoll(f'checkpoint {s.get("session_id")}: {e!r}')
        return f'FEHLER {H.kurz_id(s.get("session_id", ""))}: {e}'


def main(argv):
    if not argv or argv[0] in ('-h', '--help'):
        print(__doc__)
        return 0
    with H.Sperre('checkpoint'):
        if argv[0] == '--alle':
            sessions = H.alle_sessions()
            # Abgeschlossene und seit 7 Tagen beendete Sessions nicht mehr jedes Mal anfassen.
            for s in sessions:
                st = H.status_berechnen(s)
                a = H.alter_minuten(s.get('zuletzt_gesehen', '')) or 0
                if st == 'abgeschlossen' or (st.startswith('pausiert') and a > 7 * 24 * 60):
                    continue
                print(einzeln(s))
        else:
            for sid in argv:
                s = H.lade_session(sid)
                if not s:
                    print(f'unbekannt: {sid}')
                    continue
                print(einzeln(s))
        H.index_schreiben()
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
