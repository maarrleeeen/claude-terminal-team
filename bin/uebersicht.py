#!/usr/bin/env python3
"""Uebersicht fuer den Skill /uebergabe.
  uebersicht.py                     Text: alle Projekte, offene Sessions, Terminal-Empfehlung
  uebersicht.py --json              dasselbe als JSON
  uebersicht.py --projekt <cwd>     Projekt fuer ein Verzeichnis (JSON)
  uebersicht.py --session <id>      Kopfdaten + Dateipfad einer Session (JSON)
  uebersicht.py --fuer-cwd <cwd>    aktive Sessions in genau diesem Verzeichnis (JSON), neueste zuerst"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hooklib as H  # noqa: E402


def kopf(s: dict) -> dict:
    return {
        'session_id': s['session_id'], 'kurz': H.kurz_id(s['session_id']), 'projekt': s.get('projekt') or 'UNKLAR',
        'aufgabe': s.get('aufgabe') or '', 'status': H.status_berechnen(s), 'cwd': s.get('cwd'), 'repo': s.get('haupt_repo') or s.get('repo'),
        'worktree': s.get('repo') if s.get('ist_worktree') else None, 'branch': s.get('branch'), 'gestartet': s.get('gestartet'),
        'zuletzt': s.get('zuletzt_gesehen'), 'uebergabe': s.get('uebergabe_geschrieben'), 'datei': H.session_datei(s),
        'fortsetzen': H.fortsetzen_befehl(s),
    }


def alles() -> dict:
    c = H.config()
    sessions = [kopf(s) for s in H.alle_sessions()]
    sessions.sort(key=lambda k: k['zuletzt'] or '', reverse=True)
    out = {'ordner': H.ROOT, 'limits': H.limits_lesen(), 'projekte': {}}
    for name in list(c['projekte'].keys()) + ['UNKLAR']:
        meine = [k for k in sessions if k['projekt'] == name]
        if name == 'UNKLAR' and not meine:
            continue
        offen = [k for k in meine if k['status'] != 'abgeschlossen']
        out['projekte'][name] = {'offen': offen, 'abgeschlossen': len(meine) - len(offen),
                                 'empfehlung_terminals': len([k for k in offen if k['status'] in ('aktiv', 'pausiert', 'pausiert (Limit)', 'pausiert (beendet)')])}
    return out


def text(d: dict) -> str:
    z = [f'Uebergabeordner: {d["ordner"]}']
    lim = d.get('limits') or {}
    if lim.get('zeit'):
        z.append(f'Nutzungslimit (Stand {H.kurzzeit(lim["zeit"])}): 5h {lim.get("five_hour", {}).get("pct", "?")} %, Woche {lim.get("seven_day", {}).get("pct", "?")} %')
    gesamt = 0
    for name, p in d['projekte'].items():
        z.append('')
        z.append(f'{name}: {len(p["offen"])} offene Sessions, {p["abgeschlossen"]} abgeschlossen')
        for i, k in enumerate(p['offen'][:12], 1):
            z.append(f'  {i}. [{k["status"]}] {k["aufgabe"] or "(ohne Bezeichnung)"} · {k["kurz"]} · Branch {k["branch"] or "-"} · zuletzt {H.kurzzeit(k["zuletzt"] or "")} · Uebergabe {"ja" if k["uebergabe"] else "nein"}')
            z.append(f'     Ordner: {k["cwd"]}')
            z.append(f'     Fortsetzen: {k["fortsetzen"]}')
        gesamt += p['empfehlung_terminals']
    z.append('')
    z.append(f'Empfehlung: {gesamt} getrennte Terminals, falls alle offenen Aufgaben parallel weiterlaufen sollen (je Terminal: Ordner oeffnen, Befehl "Fortsetzen" ausfuehren).')
    return '\n'.join(z)


def main(a):
    if a[:1] == ['--json']:
        print(json.dumps(alles(), ensure_ascii=False, indent=1))
    elif a[:1] == ['--projekt'] and len(a) > 1:
        cwd = os.path.abspath(a[1])
        print(json.dumps({'cwd': cwd, **H.erkenne_projekt(cwd), 'git': H.git_info(cwd)}, ensure_ascii=False, indent=1))
    elif a[:1] == ['--session'] and len(a) > 1:
        s = H.lade_session(a[1])
        print(json.dumps(kopf(s) if s else {'fehler': 'unbekannte Session'}, ensure_ascii=False, indent=1))
    elif a[:1] == ['--fuer-cwd'] and len(a) > 1:
        cwd = os.path.realpath(a[1])
        treffer = [kopf(s) for s in H.alle_sessions() if os.path.realpath(s.get('cwd') or '') == cwd]
        treffer.sort(key=lambda k: k['zuletzt'] or '', reverse=True)
        print(json.dumps(treffer, ensure_ascii=False, indent=1))
    else:
        print(text(alles()))


if __name__ == '__main__':
    main(sys.argv[1:])
