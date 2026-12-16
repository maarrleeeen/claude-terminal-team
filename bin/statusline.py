#!/usr/bin/env python3
"""Statusline fuer Claude Code: zeigt Projekt, Branch, Nutzungslimits (5 h, Woche) und Kontextfuellung.
Schreibt die Limits nach <Basisordner>/.state/limits.json (einziger dokumentierter Weg zum Limitstand).
Ab Schwelle 'vorbereiten' (90 %) Flag; ab Schwelle 'sichern' (97 %) ein vollstaendiger Checkpoint je Session.
Nutzungslimit (rate_limits) und Kontextfenster (context_window) werden getrennt gefuehrt."""
import datetime as dt
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hooklib as H  # noqa: E402


def pct(x):
    try:
        return int(round(float(x)))
    except Exception:
        return None


def reset_text(ts):
    try:
        d = dt.datetime.fromtimestamp(float(ts)).astimezone()
        heute = dt.datetime.now().astimezone().date()
        return d.strftime('%H:%M') if d.date() == heute else d.strftime('%a %H:%M')
    except Exception:
        return ''


def hintergrund(sid: str):
    # Checkpoint abgekoppelt (git status kann auf iCloud-Ordnern 10 bis 20 s dauern; die Statusline darf nicht warten).
    subprocess.Popen([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'checkpoint.py'), sid],
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True, close_fds=True)


def main():
    try:
        d = json.load(sys.stdin)
    except Exception:
        print('keine Statusdaten')
        return
    sid = d.get('session_id') or ''
    cwd = d.get('cwd') or (d.get('workspace') or {}).get('current_dir') or ''
    s = H.lade_session(sid) if sid else {}
    proj = s.get('projekt') or H.erkenne_projekt(cwd).get('name') or '?'
    branch = s.get('branch') or ''
    rl = d.get('rate_limits') or {}
    fh, sd = rl.get('five_hour') or {}, rl.get('seven_day') or {}
    fh_p, sd_p = pct(fh.get('used_percentage')), pct(sd.get('used_percentage'))
    cw = d.get('context_window') or {}
    cw_p = pct(cw.get('used_percentage'))
    teile = [proj]
    if branch:
        teile.append(branch)
    if fh_p is not None:
        teile.append(f'5h {fh_p}%' + (f' bis {reset_text(fh.get("resets_at"))}' if fh.get('resets_at') else ''))
    if sd_p is not None:
        teile.append(f'Wo {sd_p}%' + (f' bis {reset_text(sd.get("resets_at"))}' if sd.get('resets_at') else ''))
    if cw_p is not None:
        teile.append(f'Kontext {cw_p}%')
    name = d.get('session_name')
    if name:
        teile.append(H.kuerzen(str(name), 28))
    warn = ''
    try:
        c = H.config()
        if fh_p is not None or sd_p is not None:
            alt = H.lies_json(H.LIMITS, {}) or {}
            neu = {
                'zeit': H.iso(),
                'session_id': sid,
                'five_hour': {'pct': fh_p, 'reset': reset_text(fh.get('resets_at')), 'resets_at': fh.get('resets_at')},
                'seven_day': {'pct': sd_p, 'reset': reset_text(sd.get('resets_at')), 'resets_at': sd.get('resets_at')},
            }
            # Nur schreiben, wenn sich etwas geaendert hat oder der Stand aelter als 2 Minuten ist (Statusline laeuft oft).
            a = H.alter_minuten(alt.get('zeit', '')) if alt.get('zeit') else None
            if alt.get('five_hour', {}).get('pct') != fh_p or alt.get('seven_day', {}).get('pct') != sd_p or a is None or a > 2:
                H.schreibe_json(H.LIMITS, neu)
            hoch = max([p for p in (fh_p, sd_p) if p is not None] or [0])
            if hoch >= c['schwellen']['sichern']:
                warn = ' !! LIMIT: /uebergabe'
                if sid and s and not s.get('limit_checkpoint'):
                    s['limit_checkpoint'] = H.iso()
                    H.speichere_session(s)
                    H.verlauf_schreiben(sid, 'hinweis', f'Limit {hoch} %: automatischer Checkpoint', 120)
                    hintergrund(sid)
            elif hoch >= c['schwellen']['vorbereiten']:
                warn = ' ! Limit bald'
                if sid and s and not s.get('limit_vorbereitet'):
                    s['limit_vorbereitet'] = H.iso()
                    H.speichere_session(s)
                    hintergrund(sid)
        # Session-Name (per /rename) als Aufgabenbezeichnung uebernehmen, wenn noch keine da ist.
        if sid and s and name and not s.get('aufgabe'):
            s['aufgabe'] = H.kuerzen(str(name), 90)
            H.speichere_session(s)
    except Exception as e:
        H.protokoll(f'statusline: {e!r}')
    print(' · '.join(teile) + warn)


if __name__ == '__main__':
    main()
