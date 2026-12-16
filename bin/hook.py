#!/usr/bin/env python3
"""Claude-Code-Hook-Einstieg: python3 hook.py <Event>. Liest das Hook-JSON von stdin.
Events: SessionStart, UserPromptSubmit, Stop, PreCompact, PostCompact, SessionEnd, StopFailure, CwdChanged.
Nie blockierend ausser dem bewussten Limit-Nudge im Stop-Hook. Fehler landen im Automatik-Log, nie bei Claude."""
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hooklib as H  # noqa: E402

CHECKPOINT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'checkpoint.py')


def checkpoint_hintergrund(session_id: str):
    """Session-Datei + INDEX abgekoppelt neu schreiben (git status dauert auf iCloud-Ordnern bis 20 s; der Hook wartet nicht)."""
    try:
        subprocess.Popen([sys.executable, CHECKPOINT, session_id], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True, close_fds=True)
    except Exception as e:
        H.protokoll(f'checkpoint_hintergrund {session_id}: {e!r}')


def lies_stdin() -> dict:
    try:
        roh = sys.stdin.read()
        return json.loads(roh) if roh.strip() else {}
    except Exception as e:
        H.protokoll(f'hook stdin unlesbar: {e}')
        return {}


def session_start(h: dict):
    s = H.session_anlegen_oder_laden(h)
    quelle = h.get('source') or 'startup'
    if h.get('session_title') and not s.get('aufgabe'):
        s['aufgabe'] = H.kuerzen(h['session_title'], 90)
    if not s.get('aufgabe'):
        s['aufgabe'] = H.titel_aus_transkript(s.get('transcript_path'))
    H.speichere_session(s)
    H.verlauf_schreiben(s['session_id'], 'hinweis', f'Session gestartet ({quelle}) in {s["cwd"]}', 200)
    checkpoint_hintergrund(s['session_id'])
    # Kurzer Kontext fuer Claude (stdout geht in den Kontext). Klein halten.
    proj = s.get('projekt')
    zeilen = [f'[Uebergabesystem {H.ROOT}]']
    zeilen.append(f'Diese Session: {s["session_id"]} ({quelle}); Projekt: {proj or "UNKLAR, bei /uebergabe nachfragen, nie raten"}; '
                  f'Branch {s.get("branch") or "-"}; Arbeitsordner {s["cwd"]}.')
    if proj:
        andere = [x for x in H.alle_sessions() if x.get('projekt') == proj and x['session_id'] != s['session_id']]
        andere.sort(key=lambda x: x.get('zuletzt_gesehen', ''), reverse=True)
        offen = [x for x in andere if H.status_berechnen(x) != 'abgeschlossen'][:4]
        if offen:
            zeilen.append(f'Andere dokumentierte Sessions in {proj} (neueste zuerst, nur Kopfzeilen):')
            for x in offen:
                zeilen.append(f'- {H.status_berechnen(x)} · {x.get("aufgabe") or "ohne Bezeichnung"} · {H.kurz_id(x["session_id"])} · Branch {x.get("branch") or "-"} · zuletzt {H.kurzzeit(x.get("zuletzt_gesehen", ""))}')
        if quelle in ('resume', 'fork') and s.get('datei') and os.path.exists(s['datei']):
            zeilen.append(f'Deine Session-Datei mit Uebergabe und Verlauf: {s["datei"]} (bei Bedarf lesen).')
    lim = H.limits_lesen()
    if lim.get('five_hour', {}).get('pct') is not None:
        zeilen.append(f'Nutzungslimit zuletzt: 5h {lim["five_hour"]["pct"]} %, Woche {lim.get("seven_day", {}).get("pct", "?")} % (Stand {H.kurzzeit(lim.get("zeit", ""))}).')
    zeilen.append('Regel: Mit /uebergabe sicherst du den Stand (Fall A) oder setzt dokumentierte Arbeit fort (Fall B). Kontext klein halten; Session-Dateien nur bei Bedarf lesen.')
    print('\n'.join(zeilen))


def user_prompt(h: dict):
    s = H.session_anlegen_oder_laden(h)
    prompt = str(h.get('prompt') or '')
    if H.ist_menschlicher_prompt(prompt):
        H.verlauf_schreiben(s['session_id'], 'prompt', prompt, 400)
        if not s.get('aufgabe'):
            s['aufgabe'] = H.titel_aus_transkript(s.get('transcript_path')) or H.kuerzen(prompt, 90)
    elif prompt.strip():
        H.verlauf_schreiben(s['session_id'], 'hinweis', 'Systemnachricht an Claude: ' + prompt, 160)
    H.speichere_session(s)
    # Kein stdout: bei UserPromptSubmit wuerde Text in den Kontext gelangen.


def stop(h: dict):
    s = H.session_anlegen_oder_laden(h)
    antwort = str(h.get('last_assistant_message') or '')
    if antwort.strip():
        H.verlauf_schreiben(s['session_id'], 'antwort', antwort, 900)
    H.speichere_session(s)
    # Leichter Checkpoint hoechstens alle 5 Minuten (git status im grossen Repo kostet ~1 s).
    a = H.alter_minuten(s.get('letzter_checkpoint') or '') if s.get('letzter_checkpoint') else None
    if a is None or a >= 5:
        s['letzter_checkpoint'] = H.iso()
        H.speichere_session(s)
        checkpoint_hintergrund(s['session_id'])
    # Bewusster, einmaliger Modell-Nudge: Limit fast erreicht -> Claude soll die Uebergabe schreiben.
    if h.get('stop_hook_active'):
        return
    lim = H.limits_lesen()
    pct = max([v.get('pct') or 0 for k, v in lim.items() if isinstance(v, dict)] or [0])
    schwelle = H.config()['schwellen']['sichern']
    frisch = H.alter_minuten(lim.get('zeit', '')) if lim.get('zeit') else None
    # 27.10.: auch nach einer frueheren Uebergabe wieder erinnern (lange Sessions, Wochenlimit): hoechstens einmal pro Stunde
    # und nur, wenn die letzte Uebergabe aelter als 30 Minuten ist.
    nudge_alt = H.alter_minuten(s['limit_nudge']) if s.get('limit_nudge') else None
    uebergabe_alt = H.alter_minuten(s['uebergabe_geschrieben']) if s.get('uebergabe_geschrieben') else None
    darf = (nudge_alt is None or nudge_alt >= 60) and (uebergabe_alt is None or uebergabe_alt >= 30)
    if pct >= schwelle and frisch is not None and frisch <= 30 and darf:
        s['limit_nudge'] = H.iso()
        H.speichere_session(s)
        H.verlauf_schreiben(s['session_id'], 'hinweis', f'Limit {pct} %: Claude um Uebergabe gebeten', 200)
        print(json.dumps({'decision': 'block', 'reason': f'Nutzungslimit bei {pct} % (Schwelle {schwelle} %). Schreibe JETZT die Uebergabe: rufe den Skill uebergabe auf (Fall A: laufende Arbeit sichern, Session-ID {s["session_id"]}), knapp und vollstaendig. Danach stoppe sofort ohne weitere Arbeit.'}))


def pre_compact(h: dict):
    s = H.session_anlegen_oder_laden(h)
    H.verlauf_schreiben(s['session_id'], 'hinweis', f'Kompaktierung ({h.get("trigger") or "?"}) beginnt', 120)
    checkpoint_hintergrund(s['session_id'])


def post_compact(h: dict):
    s = H.session_anlegen_oder_laden(h)
    zs = str(h.get('compact_summary') or '')
    if zs.strip():
        H.verlauf_schreiben(s['session_id'], 'kompakt', zs, 2500)
    H.speichere_session(s)
    checkpoint_hintergrund(s['session_id'])


def session_end(h: dict):
    s = H.session_anlegen_oder_laden(h)
    grund = h.get('reason') or 'other'
    if s.get('status') != 'abgeschlossen':
        s['status'] = 'pausiert (beendet)' if grund in ('prompt_input_exit', 'logout', 'other') else 'pausiert'
    s['beendet'] = H.iso()
    s['beendet_grund'] = grund
    H.verlauf_schreiben(s['session_id'], 'hinweis', f'Session beendet ({grund})', 120)
    H.speichere_session(s)
    checkpoint_hintergrund(s['session_id'])


def stop_failure(h: dict):
    s = H.session_anlegen_oder_laden(h)
    fehler = str(h.get('error') or '')
    if 'rate' in fehler.lower() or 'limit' in str(h.get('last_assistant_message') or '').lower():
        s['status'] = 'pausiert (Limit)'
        H.verlauf_schreiben(s['session_id'], 'hinweis', f'Abbruch durch Limit/Fehler: {H.kuerzen(str(h.get("error_details") or h.get("last_assistant_message") or fehler), 300)}', 400)
    else:
        H.verlauf_schreiben(s['session_id'], 'hinweis', f'Stop-Fehler {fehler}: {H.kuerzen(str(h.get("error_details") or ""), 200)}', 300)
    H.speichere_session(s)
    checkpoint_hintergrund(s['session_id'])


def cwd_changed(h: dict):
    s = H.session_anlegen_oder_laden(h)
    H.speichere_session(s)


EVENTS = {
    'SessionStart': session_start, 'UserPromptSubmit': user_prompt, 'Stop': stop, 'PreCompact': pre_compact,
    'PostCompact': post_compact, 'SessionEnd': session_end, 'StopFailure': stop_failure, 'CwdChanged': cwd_changed,
}

if __name__ == '__main__':
    ev = sys.argv[1] if len(sys.argv) > 1 else ''
    h = lies_stdin()
    ev = ev or h.get('hook_event_name') or ''
    fn = EVENTS.get(ev)
    if not fn:
        H.protokoll(f'unbekanntes Event {ev}')
        sys.exit(0)
    if not h.get('session_id'):
        H.protokoll(f'{ev}: keine session_id im Hook-JSON')
        sys.exit(0)
    try:
        fn(h)
    except Exception as e:
        H.protokoll(f'{ev} Fehler: {e!r}')
    sys.exit(0)
