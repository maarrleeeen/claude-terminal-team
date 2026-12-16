#!/usr/bin/env python3
"""Gemeinsame Bausteine des Claude-Code-Uebergabesystems.

Basisordner: Umgebungsvariable CLAUDE_HANDOFFS_DIR, sonst ~/.claude-handoffs.
Ohne Modellaufrufe. Alle Schreibzugriffe atomar (tmp + os.replace), INDEX unter Dateisperre.
Nutzt nur die Standardbibliothek von Python 3.9 (macOS-System-Python).
"""
import datetime as _dt
import fcntl
import json
import os
import re
import subprocess
import sys

HOME = os.path.expanduser('~')
ROOT = os.environ.get('CLAUDE_HANDOFFS_DIR') or os.path.join(HOME, '.claude-handoffs')
STATE = os.path.join(ROOT, '.state')
AKTIV = os.path.join(STATE, 'aktiv')
VERLAUF = os.path.join(STATE, 'verlauf')
LOG = os.path.join(STATE, 'log')
CONFIG = os.path.join(ROOT, 'config.json')
LIMITS = os.path.join(STATE, 'limits.json')

os.umask(0o077)

# Werte enden vor " und \, damit geschwaerztes JSON (terminals.json, Verlauf) gueltig bleibt.
# Gruppen url, env, wert bleiben stehen (Nutzer in der URL, Name der Variable), nur der Wert dahinter wird zu [SECRET].
GEHEIM = re.compile(
    r'-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----(?:[^"]*?-----END [A-Z0-9 ]*PRIVATE KEY-----|(?:[A-Za-z0-9+/=\s:,.-]|\\[nr])*)'
    r'|eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]*|eyJ[A-Za-z0-9_-]{20,}'
    r'|sk-[A-Za-z0-9_-]{10,}|[sr]k_(?:live|test)_[A-Za-z0-9]{10,}|sb_secret_[A-Za-z0-9_-]+|sb_publishable_[A-Za-z0-9_-]+'
    r'|ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|glpat-[A-Za-z0-9_-]{20,}|npm_[A-Za-z0-9]{30,}|AIza[0-9A-Za-z_-]{30,}'
    r'|AKIA[0-9A-Z]{16}|xox[baprs]-[A-Za-z0-9-]{10,}|Bearer\s+[A-Za-z0-9._~+/-]{20,}=*'
    r'|(?P<url>://[^\s:/@"\\]+:)[^\s/@"\\]+(?=@)'
    r'|(?P<env>[A-Z0-9_]*_API_KEY=)[^\s"\\]+'
    r'|(?P<wert>(?i:password|passwd|pwd|secret|token|api_key|apikey|access_key)\s*[=:]\s*)[^\s"\\]+')


def jetzt() -> _dt.datetime:
    return _dt.datetime.now().astimezone()


def iso(d=None) -> str:
    return (d or jetzt()).isoformat(timespec='seconds')


def kurzzeit(s: str) -> str:
    try:
        return _dt.datetime.fromisoformat(s).astimezone().strftime('%d.%m. %H:%M')
    except Exception:
        return s or '?'


def alter_minuten(s: str):
    try:
        return (jetzt() - _dt.datetime.fromisoformat(s).astimezone()).total_seconds() / 60
    except Exception:
        return None


def ohne_geheimnisse(t: str) -> str:
    return GEHEIM.sub(lambda m: (m.group('url') or m.group('env') or m.group('wert') or '') + '[SECRET]', str(t or ''))



SYSTEMTEXT = re.compile(r'^\s*(<[a-z-]+[ >]|\[SYSTEM NOTIFICATION|\[Cross-session|\[Subagent|Another Claude session sent)|<task-notification>|<cross-session-message|\[SYSTEM NOTIFICATION', re.I)


def ist_menschlicher_prompt(p: str) -> bool:
    """Von Claude Code eingespeiste Systemtexte (Aufgaben-Benachrichtigungen, Nachrichten anderer Sessions) kommen auch als Prompt an."""
    p = (p or '').strip()
    return bool(p) and not SYSTEMTEXT.search(p) and not p.startswith('/')


def kuerzen(t: str, n: int) -> str:
    # Erst schwaerzen, dann kuerzen: ein abgeschnittener Schluessel wuerde das Muster nicht mehr treffen.
    t = re.sub(r'\s+', ' ', ohne_geheimnisse(t)).strip()
    return t if len(t) <= n else t[:n - 1] + '…'


def protokoll(text: str):
    """Fehler und Hinweise der Automatik, damit nichts still scheitert."""
    try:
        os.makedirs(LOG, exist_ok=True)
        with open(os.path.join(LOG, 'automatik.log'), 'a') as f:
            f.write(f'{iso()} {ohne_geheimnisse(text)}\n')
    except Exception:
        pass


def schreibe_atomar(pfad: str, inhalt: str, modus=0o600):
    """Jede Datei des Systems geht hier durch; Prompts und Antworten koennen Schluessel enthalten, deshalb immer geschwaerzt."""
    inhalt = ohne_geheimnisse(inhalt)
    os.makedirs(os.path.dirname(pfad), exist_ok=True)
    tmp = f'{pfad}.tmp.{os.getpid()}'
    with open(tmp, 'w') as f:
        f.write(inhalt)
    os.chmod(tmp, modus)
    os.replace(tmp, pfad)


def lies_json(pfad: str, standard=None):
    try:
        with open(pfad) as f:
            return json.load(f)
    except Exception:
        return standard


def schreibe_json(pfad: str, daten):
    schreibe_atomar(pfad, json.dumps(daten, ensure_ascii=False, indent=1))


class Sperre:
    """Dateisperre (flock) fuer INDEX und andere geteilte Dateien."""

    def __init__(self, name='index'):
        os.makedirs(STATE, exist_ok=True)
        self.pfad = os.path.join(STATE, f'{name}.lock')

    def __enter__(self):
        self.f = open(self.pfad, 'w')
        fcntl.flock(self.f, fcntl.LOCK_EX)
        return self

    def __exit__(self, *a):
        fcntl.flock(self.f, fcntl.LOCK_UN)
        self.f.close()


def config() -> dict:
    c = lies_json(CONFIG, {})
    c.setdefault('projekte', {})
    c.setdefault('inhaber', 'Du')
    c.setdefault('schwellen', {'vorbereiten': 90, 'sichern': 97})
    c.setdefault('aktiv_minuten', 20)
    c.setdefault('verlauf_eintraege_in_datei', 30)
    return c


def git(cwd: str, *args, timeout=8) -> str:
    try:
        r = subprocess.run(['git', *args], cwd=cwd, capture_output=True, text=True, timeout=timeout)
        return r.stdout.strip() if r.returncode == 0 else ''
    except Exception:
        return ''


def git_info(cwd: str) -> dict:
    """Repo-Wurzel, Remote, Branch, Worktree-Zugehoerigkeit. Nur lesend."""
    if not cwd or not os.path.isdir(cwd):
        return {}
    wurzel = git(cwd, 'rev-parse', '--show-toplevel')
    if not wurzel:
        return {'cwd': cwd}
    gemeinsam = git(cwd, 'rev-parse', '--git-common-dir')
    if gemeinsam and not os.path.isabs(gemeinsam):
        gemeinsam = os.path.normpath(os.path.join(wurzel, gemeinsam))
    haupt = os.path.dirname(gemeinsam) if gemeinsam.endswith('/.git') else wurzel
    return {
        'cwd': cwd,
        'repo': wurzel,
        'haupt_repo': haupt,
        'ist_worktree': os.path.realpath(haupt) != os.path.realpath(wurzel),
        'remote': git(cwd, 'remote', 'get-url', 'origin'),
        'branch': git(cwd, 'branch', '--show-current') or git(cwd, 'rev-parse', '--short', 'HEAD'),
    }


def erkenne_projekt(cwd: str, ginfo: dict = None) -> dict:
    """Ordnet ein Arbeitsverzeichnis einem Projekt zu. Unklar -> name None (nie raten)."""
    c = config()
    ginfo = ginfo if ginfo is not None else git_info(cwd)
    texte = ' '.join([cwd or '', ginfo.get('repo', ''), ginfo.get('haupt_repo', ''), ginfo.get('remote', '')]).lower()
    treffer = []
    for name, p in c['projekte'].items():
        for muster in p.get('muster', []):
            if re.search(muster, texte, re.I):
                treffer.append(name)
                break
    treffer = sorted(set(treffer))
    if len(treffer) == 1:
        return {'name': treffer[0], 'sicher': True}
    return {'name': None, 'sicher': False, 'kandidaten': treffer}


def projekt_ordner(name: str) -> str:
    return os.path.join(ROOT, name)


def sessions_ordner(name: str) -> str:
    return os.path.join(ROOT, name, 'sessions')


# ---------------------------------------------------------------- Session-Register

def register_pfad(session_id: str) -> str:
    return os.path.join(AKTIV, f'{session_id}.json')


def lade_session(session_id: str) -> dict:
    return lies_json(register_pfad(session_id), {}) or {}


def speichere_session(s: dict):
    schreibe_json(register_pfad(s['session_id']), s)


def alle_sessions() -> list:
    out = []
    if not os.path.isdir(AKTIV):
        return out
    for n in os.listdir(AKTIV):
        if n.endswith('.json'):
            d = lies_json(os.path.join(AKTIV, n))
            if d and d.get('session_id'):
                out.append(d)
    return out


def status_berechnen(s: dict) -> str:
    """aktiv: Transkript oder Hook innerhalb aktiv_minuten; pausiert: aelter; abgeschlossen/unbekannt bleiben wie gesetzt."""
    if s.get('status') in ('abgeschlossen', 'unbekannt'):
        return s['status']
    if s.get('status', '').startswith('pausiert ('):
        return s['status']
    zeiten = [s.get('zuletzt_gesehen')]
    tp = s.get('transcript_path')
    if tp and os.path.exists(tp):
        zeiten.append(iso(_dt.datetime.fromtimestamp(os.path.getmtime(tp)).astimezone()))
    zeiten = [z for z in zeiten if z]
    if not zeiten:
        return 'unbekannt'
    juengste = min(a for a in (alter_minuten(z) for z in zeiten) if a is not None)
    return 'aktiv' if juengste <= config()['aktiv_minuten'] else 'pausiert'


def kurz_id(session_id: str) -> str:
    return (session_id or '')[:8]


def titel_aus_transkript(transcript_path: str) -> str:
    """Von Claude Code erzeugter Session-Titel (ai-title) oder erster Prompt. Format intern, deshalb tolerant."""
    if not transcript_path or not os.path.exists(transcript_path):
        return ''
    titel, erster = '', ''
    try:
        with open(transcript_path, 'rb') as f:
            for i, roh in enumerate(f):
                if i > 3000:
                    break
                try:
                    d = json.loads(roh)
                except Exception:
                    continue
                if d.get('type') == 'ai-title' and d.get('aiTitle'):
                    titel = str(d['aiTitle'])
                if not erster and d.get('type') == 'user' and not d.get('isMeta'):
                    m = d.get('message') or {}
                    c = m.get('content')
                    if isinstance(c, str):
                        erster = c
                    elif isinstance(c, list):
                        erster = ' '.join(x.get('text', '') for x in c if isinstance(x, dict) and x.get('type') == 'text')
    except Exception:
        pass
    return kuerzen(titel or erster, 90)


def session_anlegen_oder_laden(hook: dict) -> dict:
    sid = hook.get('session_id') or ''
    s = lade_session(sid)
    cwd = hook.get('cwd') or s.get('cwd') or os.getcwd()
    ginfo = git_info(cwd)
    proj = erkenne_projekt(cwd, ginfo)
    neu = not s
    s.update({
        'session_id': sid,
        'cwd': cwd,
        'transcript_path': hook.get('transcript_path') or s.get('transcript_path'),
        'repo': ginfo.get('repo'),
        'haupt_repo': ginfo.get('haupt_repo'),
        'ist_worktree': ginfo.get('ist_worktree', False),
        'remote': ginfo.get('remote'),
        'branch': ginfo.get('branch'),
        'projekt': proj.get('name') or s.get('projekt'),
        'projekt_sicher': proj.get('sicher', False),
        'projekt_kandidaten': proj.get('kandidaten', []),
        'zuletzt_gesehen': iso(),
    })
    if neu:
        s['gestartet'] = iso()
        s['status'] = 'aktiv'
        s['aufgabe'] = ''
        s['uebergabe_geschrieben'] = None
        s['limit_nudge'] = None
    elif s.get('status') in ('pausiert', 'pausiert (beendet)', 'pausiert (Limit)', 'unbekannt'):
        s['status'] = 'aktiv'
    return s


# ---------------------------------------------------------------- Verlauf (Prompts, Antworten, Kompaktierungen)

def verlauf_pfad(session_id: str) -> str:
    return os.path.join(VERLAUF, f'{session_id}.jsonl')


def verlauf_schreiben(session_id: str, art: str, text: str, maxlen: int):
    os.makedirs(VERLAUF, exist_ok=True)
    eintrag = {'zeit': iso(), 'art': art, 'text': kuerzen(text, maxlen)}
    with open(verlauf_pfad(session_id), 'a') as f:
        f.write(json.dumps(eintrag, ensure_ascii=False) + '\n')
    try:
        os.chmod(verlauf_pfad(session_id), 0o600)
    except Exception:
        pass


def verlauf_lesen(session_id: str, n: int = 30) -> list:
    p = verlauf_pfad(session_id)
    if not os.path.exists(p):
        return []
    zeilen = []
    with open(p) as f:
        for z in f:
            try:
                zeilen.append(json.loads(z))
            except Exception:
                pass
    return zeilen[-n:]


# ---------------------------------------------------------------- Technischer Stand

def technik_stand(s: dict) -> dict:
    cwd = s.get('cwd') or ''
    if not cwd or not os.path.isdir(cwd) or not s.get('repo'):
        return {'zeit': iso(), 'hinweis': 'kein Git-Repository oder Verzeichnis fehlt', 'cwd': cwd}
    status = git(cwd, 'status', '--porcelain=v1', timeout=20)
    zeilen = [z for z in status.splitlines() if z.strip()]
    geaendert = [z[3:] for z in zeilen if not z.startswith('??')]
    neu = [z[3:] for z in zeilen if z.startswith('??')]
    return {
        'zeit': iso(),
        'branch': git(cwd, 'branch', '--show-current') or git(cwd, 'rev-parse', '--short', 'HEAD'),
        'head': git(cwd, 'log', '-1', '--format=%h %s (%cr)'),
        'letzte_commits': git(cwd, 'log', '-5', '--format=%h %s').splitlines(),
        'geaendert': geaendert[:60],
        'neu': neu[:40],
        'anzahl_geaendert': len(geaendert),
        'anzahl_neu': len(neu),
        'diffstat': kuerzen(git(cwd, 'diff', '--shortstat', timeout=20), 200),
        'ahead_behind': (lambda ab: f'{ab.split()[0]} vor, {ab.split()[1]} zurueck' if len(ab.split()) == 2 else '')(git(cwd, 'rev-list', '--left-right', '--count', 'HEAD...@{upstream}')),
    }


# ---------------------------------------------------------------- Session-Datei (Markdown)

KOPF = ('<!-- kopf:start -->', '<!-- kopf:ende -->')
UEB = ('<!-- uebergabe:start -->', '<!-- uebergabe:ende -->')
TEC = ('<!-- technik:start -->', '<!-- technik:ende -->')
VER = ('<!-- verlauf:start -->', '<!-- verlauf:ende -->')

UEB_LEER = """_Noch keine Uebergabe von Claude. Im Terminal `/uebergabe` eingeben; dann stehen hier:_
- Aktuelle Aufgabe
- Bereits umgesetzt
- Architekturentscheidungen
- Betroffene Dateien
- Offene Bugs
- Testergebnisse
- Naechste Schritte
- Wichtig fuer eine neue Session"""


def session_datei(s: dict) -> str:
    proj = s.get('projekt') or '_UNKLAR'
    return os.path.join(ROOT, proj, 'sessions', f'{s["session_id"]}.md')


def _block(text: str, marker) -> str:
    a, e = marker
    i, j = text.find(a), text.find(e)
    if i < 0 or j < 0 or j < i:
        return ''
    return text[i + len(a):j].strip('\n')


def fortsetzen_befehl(s: dict) -> str:
    if s.get('werkzeug') == 'codex':
        # Codex-Sessions laufen nicht ueber claude --resume; in Claude oder Codex im Ordner die Uebergabe lesen lassen.
        return f'cd "{s.get("cwd") or "~"}" && codex   (dann: Uebergabe {s["session_id"]} lesen und fortsetzen)'
    return f'cd "{s.get("cwd") or "~"}" && claude --resume {s["session_id"]}'


def render_session(s: dict, technik: dict, alte_datei: str = '') -> str:
    status = status_berechnen(s)
    kopf = [
        f'- Session-ID: `{s["session_id"]}`',
        f'- Projekt: {s.get("projekt") or "UNKLAR (bitte bei /uebergabe zuordnen)"}',
        f'- Aufgabe: {s.get("aufgabe") or "(noch ohne Bezeichnung)"}',
        f'- Repository: {s.get("haupt_repo") or "-"}' + (f' (Worktree: {s.get("repo")})' if s.get('ist_worktree') else ''),
        f'- Branch: {technik.get("branch") or s.get("branch") or "-"}',
        f'- Arbeitsordner: {s.get("cwd")}',
        f'- Status: {status}',
        f'- Gestartet: {kurzzeit(s.get("gestartet", ""))}, zuletzt aktiv: {kurzzeit(s.get("zuletzt_gesehen", ""))}',
        f'- Letzte Aktualisierung dieser Datei: {kurzzeit(iso())}',
        f'- Uebergabe von Claude: {kurzzeit(s["uebergabe_geschrieben"]) if s.get("uebergabe_geschrieben") else "noch keine"}',
        f'- Fortsetzen: `{fortsetzen_befehl(s)}`',
    ]
    ueb = _block(alte_datei, UEB) or UEB_LEER
    tz = [f'Stand {kurzzeit(technik.get("zeit", ""))}']
    if technik.get('hinweis'):
        tz.append(f'- {technik["hinweis"]}')
    else:
        tz.append(f'- HEAD: {technik.get("head") or "-"}' + (f'; gegen Upstream (vor/zurueck): {technik["ahead_behind"]}' if technik.get('ahead_behind') else ''))
        tz.append(f'- Geaenderte Dateien (unkommittiert): {technik.get("anzahl_geaendert", 0)}' + (f', {technik.get("diffstat")}' if technik.get('diffstat') else ''))
        for d in technik.get('geaendert', [])[:40]:
            tz.append(f'  - {d}')
        if technik.get('anzahl_geaendert', 0) > 40:
            tz.append(f'  - … {technik["anzahl_geaendert"] - 40} weitere')
        tz.append(f'- Neue, nicht versionierte Dateien: {technik.get("anzahl_neu", 0)}')
        for d in technik.get('neu', [])[:20]:
            tz.append(f'  - {d}')
        if technik.get('letzte_commits'):
            tz.append('- Letzte Commits:')
            for c in technik['letzte_commits']:
                tz.append(f'  - {c}')
    n = config()['verlauf_eintraege_in_datei']
    ver = []
    for e in verlauf_lesen(s['session_id'], n):
        wer = {'prompt': 'DU', 'antwort': 'CLAUDE', 'kompakt': 'KOMPAKTIERUNG', 'hinweis': 'SYSTEM'}.get(e.get('art'), e.get('art', '?'))
        ver.append(f'- [{kurzzeit(e.get("zeit", ""))}] {wer}: {e.get("text", "")}')
    if not ver:
        ver.append('_noch nichts protokolliert_')
    return '\n'.join([
        f'# Session {kurz_id(s["session_id"])}: {s.get("aufgabe") or "ohne Bezeichnung"}',
        '',
        KOPF[0], *kopf, KOPF[1],
        '',
        '## Uebergabe (von Claude geschrieben, per /uebergabe; Skripte lassen diesen Block unveraendert)',
        UEB[0], ueb, UEB[1],
        '',
        '## Technischer Stand (automatisch, ohne Modell)',
        TEC[0], *tz, TEC[1],
        '',
        f'## Verlauf (automatisch: deine Prompts, Claudes letzte Antworten, Kompaktierungen; letzte {n})',
        VER[0], *ver, VER[1],
        '',
    ])


def session_datei_schreiben(s: dict, technik: dict = None):
    technik = technik if technik is not None else technik_stand(s)
    pfad = session_datei(s)
    alt = ''
    if os.path.exists(pfad):
        with open(pfad) as f:
            alt = f.read()
    aktuell = lade_session(s['session_id']) or s
    if not ist_menschlicher_prompt(aktuell.get('aufgabe', '')) and aktuell.get('aufgabe'):
        aktuell['aufgabe'] = titel_aus_transkript(aktuell.get('transcript_path')) or ''
    schreibe_atomar(pfad, render_session(aktuell, technik, alt))
    aktuell['datei'] = pfad
    aktuell['letzter_checkpoint'] = iso()
    speichere_session(aktuell)
    s.update(aktuell)
    return pfad


def uebergabe_block_setzen(s: dict, text: str):
    """Setzt den von Claude geschriebenen Block; alles andere wird frisch gerendert."""
    pfad = session_datei(s)
    alt = ''
    if os.path.exists(pfad):
        with open(pfad) as f:
            alt = f.read()
    aktuell = lade_session(s['session_id']) or {}
    for k in ('zuletzt_gesehen', 'transcript_path', 'limit_nudge', 'limit_checkpoint', 'limit_vorbereitet', 'letzter_checkpoint'):
        if aktuell.get(k) and not s.get(k):
            s[k] = aktuell[k]
    s['uebergabe_geschrieben'] = iso()
    neu = render_session(s, technik_stand(s), alt)
    a, e = UEB
    i, j = neu.find(a), neu.find(e)
    neu = neu[:i + len(a)] + '\n' + ohne_geheimnisse(text).strip() + '\n' + neu[j:]
    schreibe_atomar(pfad, neu)
    s['datei'] = pfad
    speichere_session(s)
    return pfad


# ---------------------------------------------------------------- INDEX und PROJECT

def index_schreiben():
    c = config()
    sessions = alle_sessions()
    for s in sessions:
        s['_status'] = status_berechnen(s)
    reihenfolge = {'aktiv': 0, 'pausiert': 1, 'pausiert (Limit)': 1, 'pausiert (beendet)': 2, 'unbekannt': 3, 'abgeschlossen': 4}
    zeilen = ['# Claude-Code-Uebergaben: Uebersicht', '', f'Stand {kurzzeit(iso())}. Ordner `{ROOT}`. Befehl im Terminal: `/uebergabe`.', '']
    lim = lies_json(LIMITS, {})
    if lim.get('zeit'):
        zeilen.append(f'Nutzungslimits (Statusline, Stand {kurzzeit(lim["zeit"])}): 5 Stunden {lim.get("five_hour", {}).get("pct", "?")} %'
                      + (f' (Reset {lim["five_hour"]["reset"]})' if lim.get('five_hour', {}).get('reset') else '')
                      + f', Woche {lim.get("seven_day", {}).get("pct", "?")} %'
                      + (f' (Reset {lim["seven_day"]["reset"]})' if lim.get('seven_day', {}).get('reset') else '') + '.')
        zeilen.append('')
    for name in list(c['projekte'].keys()) + ['_UNKLAR']:
        meine = [s for s in sessions if (s.get('projekt') or '_UNKLAR') == name]
        if name == '_UNKLAR' and not meine:
            continue
        meine.sort(key=lambda s: (reihenfolge.get(s['_status'], 9), s.get('zuletzt_gesehen', '')), reverse=False)
        meine.sort(key=lambda s: s.get('zuletzt_gesehen', ''), reverse=True)
        meine.sort(key=lambda s: reihenfolge.get(s['_status'], 9))
        offen = [s for s in meine if s['_status'] != 'abgeschlossen']
        zeilen.append(f'## {name} ({len(offen)} offene Sessions, {len(meine) - len(offen)} abgeschlossen)')
        if not meine:
            zeilen.append('_keine dokumentierte Session_')
        for s in meine[:40]:
            zeilen.append(f'- **{s["_status"]}** · {s.get("aufgabe") or "(ohne Bezeichnung)"} · `{kurz_id(s["session_id"])}` · Branch {s.get("branch") or "-"} · '
                          f'zuletzt {kurzzeit(s.get("zuletzt_gesehen", ""))} · Uebergabe {"ja " + kurzzeit(s["uebergabe_geschrieben"]) if s.get("uebergabe_geschrieben") else "nein"} · '
                          f'[Datei]({os.path.relpath(session_datei(s), ROOT)}) · `{fortsetzen_befehl(s)}`')
        if len(meine) > 40:
            zeilen.append(f'- … {len(meine) - 40} weitere im Ordner {name}/sessions/')
        zeilen.append('')
    with Sperre('index'):
        schreibe_atomar(os.path.join(ROOT, 'INDEX.md'), '\n'.join(zeilen))


def limits_lesen() -> dict:
    return lies_json(LIMITS, {}) or {}


def projekt_feld(name: str, feld: str, standard: str = '') -> str:
    """Ein Feld aus config.json > projekte > <name>, Pfade mit ~ werden aufgeloest."""
    wert = (config()['projekte'].get(name) or {}).get(feld, standard)
    if isinstance(wert, list):
        wert = '\n'.join(str(x) for x in wert)
    wert = str(wert or '')
    return os.path.expanduser(wert) if wert.startswith('~') else wert


if __name__ == '__main__':
    # Kleine Abfrage fuer die Shell-Skripte (neu, wt-neu.sh):
    #   hooklib.py projekte                 Namen aller Projekte, je Zeile einer
    #   hooklib.py feld <projekt> <feld>    ein Feld eines Projekts (leer, wenn nicht gesetzt)
    #   hooklib.py root                     Basisordner
    a = sys.argv[1:]
    if a[:1] == ['projekte']:
        print('\n'.join(config()['projekte'].keys()))
    elif a[:1] == ['feld'] and len(a) == 3:
        if a[1] not in config()['projekte']:
            sys.exit(1)
        print(projekt_feld(a[1], a[2]))
    elif a[:1] == ['root']:
        print(ROOT)
    else:
        print('hooklib.py projekte | feld <projekt> <feld> | root')
        sys.exit(2)
