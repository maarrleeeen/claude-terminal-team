#!/usr/bin/env python3
"""Meldung und Uebersicht fuer parallele Claude-Code-Terminals.
  melden.py Stop | Notification | UserPromptSubmit   als Hook (liest JSON von stdin), schreibt nie auf stdout
  melden.py liste                                    Uebersicht aller Terminals der letzten 24 Stunden
  melden.py handy an | aus | test                    Push aufs Handy ueber die App ntfy ein- und ausschalten
Der Name ist der per /rename vergebene Session-Name, sonst der Ordnername.
Basisordner: Umgebungsvariable CLAUDE_HANDOFFS_DIR, sonst ~/.claude-handoffs."""
import json
import os
import re
import subprocess
import sys
import time

# Alle Dateien dieses Skripts nur fuer den eigenen Benutzer lesbar (600): sie enthalten Auszuege aus Prompts und Antworten.
os.umask(0o077)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hooklib import ohne_geheimnisse  # noqa: E402

ROOT = os.environ.get('CLAUDE_HANDOFFS_DIR') or os.path.join(os.path.expanduser('~'), '.claude-handoffs')
DATEI = os.path.join(ROOT, 'terminals.json')
TEXT = {'arbeitet': 'arbeitet', 'fertig': 'fertig', 'frage': 'braucht deine Freigabe', 'hintergrund': 'ein Befehl läuft noch', 'zu': 'geschlossen'}


def name_aus_transcript(pfad: str) -> str:
    try:
        with open(pfad, 'rb') as f:
            daten = f.read()
        i = daten.rfind(b'"type":"custom-title"')
        if i < 0:
            return ''
        zeile = daten[daten.rfind(b'\n', 0, i) + 1:daten.find(b'\n', i)]
        return str(json.loads(zeile).get('customTitle') or '')
    except Exception:
        return ''


def lade() -> dict:
    try:
        with open(DATEI) as f:
            return json.load(f)
    except Exception:
        return {}


SEITE_DATEN = os.path.join(ROOT, 'terminals-daten.js')
ROLLEN = os.path.join(ROOT, 'terminals-rollen.json')
CONFIG = os.path.join(ROOT, 'config.json')


def inhaber() -> str:
    """Name des Menschen, der die Terminals fuehrt (config.json, Feld inhaber)."""
    try:
        with open(CONFIG) as f:
            return str(json.load(f).get('inhaber') or 'Du')
    except Exception:
        return 'Du'


def kurz(text, laenge: int = 150) -> str:
    for zeile in ohne_geheimnisse(str(text or '')).splitlines():
        z = zeile.strip().lstrip('#>*- ').replace('**', '').replace('`', '')
        if len(z) > 3 and not z.startswith('<'):
            return z if len(z) <= laenge else z[:laenge - 1].rstrip() + '…'
    return ''


def seite_schreiben(alle: dict):
    """Schreibt nur die Daten; die Seite terminals.html laedt sie alle 3 Sekunden nach."""
    try:
        with open(ROLLEN) as f:
            rollen = json.load(f)
    except Exception:
        rollen = {}
    # Feste Zuordnung Sitzung -> Terminal (terminals-rollen.json, "sitzungen"), damit auch unbenannte Sessions erscheinen.
    fest = rollen.get('sitzungen') or {}
    alle = {sid: {**v, 'id': sid, **({'name': fest[sid[:8]]} if sid[:8] in fest else {})} for sid, v in alle.items()}
    tmp = SEITE_DATEN + f'.{os.getpid()}.tmp'
    with open(tmp, 'w') as f:
        f.write('window.TERMINALS(' + ohne_geheimnisse(json.dumps({'sessions': alle, 'rollen': rollen, 'inhaber': inhaber()}, ensure_ascii=False)) + ');\n')
    os.replace(tmp, SEITE_DATEN)


HANDY = os.path.join(ROOT, 'melden-handy.json')


def handy_lesen() -> dict:
    try:
        with open(HANDY) as f:
            return json.load(f)
    except Exception:
        return {}


def handy_senden(text: str, warten: bool = False):
    c = handy_lesen()
    if not c.get('kanal'):
        return
    p = subprocess.Popen(['/usr/bin/curl', '-s', '-m', '8', '-o', '/dev/null', '-w', '%{http_code}', '--data-binary', text.encode(),
                          'https://ntfy.sh/' + c['kanal']], stdout=subprocess.PIPE if warten else subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, start_new_session=True)
    if warten:
        print('Antwort von ntfy:', p.communicate()[0].decode())


def handy(arg: str):
    import secrets
    c = handy_lesen()
    if not c.get('kanal'):
        c['kanal'] = 'terminals-' + secrets.token_urlsafe(16)
    if arg in ('an', 'aus'):
        c['an'] = arg == 'an'
    with open(HANDY, 'w') as f:
        json.dump(c, f)
    os.chmod(HANDY, 0o600)
    if arg == 'test':
        handy_senden('Test: so kommt eine Meldung aufs Handy', warten=True)
    print('Push aufs Handy ist', 'AN' if c.get('an') else 'AUS')
    print('Kanal in der App ntfy:', c['kanal'])


def claude_pid() -> int:
    """PID der Claude-Session, die diesen Hook gestartet hat (Elternkette hoch bis zum Prozess 'claude')."""
    pid = os.getppid()
    for _ in range(6):
        try:
            aus = subprocess.run(['/bin/ps', '-o', 'ppid=,comm=', '-p', str(pid)], capture_output=True, text=True).stdout.split(None, 1)
            if len(aus) < 2:
                return 0
            if os.path.basename(aus[1].strip()) == 'claude':
                return pid
            pid = int(aus[0])
        except Exception:
            return 0
    return 0


def hintergrund_shells(pid: int) -> int:
    """Zahl der noch laufenden Befehle dieser Session (Kind-Shells juenger als 2 Stunden; aeltere sind Dauerlaeufer)."""
    if not pid:
        return 0
    try:
        aus = subprocess.run(['/bin/ps', '-ax', '-o', 'ppid=,etime=,command='], capture_output=True, text=True).stdout
    except Exception:
        return 0
    n = 0
    for zeile in aus.splitlines():
        t = zeile.split(None, 2)
        if len(t) < 3 or t[0] != str(pid) or 'shell-snapshots' not in t[2]:
            continue
        if '-' in t[1] or t[1].count(':') == 2 and int(t[1].split(':')[0]) >= 2:
            continue
        n += 1
    return n


def waechter(sid: str, pid: int):
    """Laeuft losgeloest nach einem Stop mit laufendem Befehl: sobald der Befehl endet, wechselt der Zustand auf arbeitet
    (Claude wertet das Ergebnis aus und meldet sich danach selbst mit Stop)."""
    for _ in range(2160):  # hoechstens 3 Stunden
        time.sleep(5)
        e = lade().get(sid) or {}
        if e.get('zustand') != 'hintergrund':
            return
        if hintergrund_shells(pid) == 0:
            alle = lade()
            if (alle.get(sid) or {}).get('zustand') == 'hintergrund':
                alle[sid]['zustand'] = 'arbeitet'
                alle[sid]['seit'] = time.time()
                schreibe(alle)
            return


def schreibe(alle: dict):
    for v in alle.values():
        if v.get('pid') and v.get('zustand') != 'zu' and not lebt(v['pid']):
            v['zustand'] = 'zu'
            v['seit'] = time.time()
    tmp = DATEI + f'.{os.getpid()}.tmp'
    with open(tmp, 'w') as f:
        f.write(ohne_geheimnisse(json.dumps(alle, ensure_ascii=False, indent=1)))
    os.replace(tmp, DATEI)
    seite_schreiben(alle)


def terminal_name(sid: str, titel: str, auftrag: str) -> str:
    """Welches Terminal ist diese Sitzung? 1. per /rename vergebener Name 'Terminal N', 2. gemerkte Zuordnung,
    3. ein Auftrag, der mit 'Du bist Terminal N' beginnt. Was erkannt wird, bleibt in terminals-rollen.json gemerkt."""
    try:
        with open(ROLLEN) as f:
            rollen = json.load(f)
    except Exception:
        return titel
    fest = rollen.setdefault('sitzungen', {})
    neu = ''
    if re.fullmatch(r'Terminal \d+', titel.strip()):
        neu = titel.strip()
    elif sid[:8] not in fest:
        m = re.search(r'Du bist (Terminal \d+)', auftrag[:600])
        neu = m.group(1) if m else ''
    if neu and fest.get(sid[:8]) != neu:
        fest[sid[:8]] = neu
        tmp = ROLLEN + f'.{os.getpid()}.tmp'
        with open(tmp, 'w') as f:
            json.dump(rollen, f, ensure_ascii=False, indent=1)
        os.replace(tmp, ROLLEN)
    return fest.get(sid[:8]) or titel


def lebt(pid) -> bool:
    try:
        os.kill(int(pid), 0)
        return True
    except (ProcessLookupError, ValueError, TypeError):
        return False
    except PermissionError:
        return True


def offene_frage(text) -> str:
    """Letzte Frage am Ende einer Antwort (in den letzten 700 Zeichen), sonst leer. Daran haengt 'hat eine Frage an dich'."""
    ende = ohne_geheimnisse(str(text or '')).strip()[-700:]
    fragen = [z.strip().lstrip('#>*-0123456789. ').replace('**', '').replace('`', '') for z in re.split(r'\n|(?<=[.!?])\s', ende) if z.strip().endswith('?')]
    return fragen[-1][:240] if fragen else ''


def hook(ereignis: str):
    try:
        h = json.load(sys.stdin)
    except Exception:
        return
    if ereignis == 'Stop' and h.get('stop_hook_active'):
        return
    if ereignis == 'Notification' and h.get('notification_type') == 'idle_prompt':
        return
    sid = str(h.get('session_id') or '')
    if not sid:
        return
    cwd = str(h.get('cwd') or '')
    name = ohne_geheimnisse(name_aus_transcript(str(h.get('transcript_path') or '')) or os.path.basename(cwd) or sid[:8])
    name = terminal_name(sid, name, str(h.get('prompt') or '') if ereignis == 'UserPromptSubmit' else '')
    zustand = {'Stop': 'fertig', 'Notification': 'frage', 'UserPromptSubmit': 'arbeitet'}.get(ereignis)
    if not zustand:
        return
    alle = lade()
    alt = alle.get(sid) or {}
    auftrag, antwort = alt.get('auftrag', ''), alt.get('antwort', '')
    frage = alt.get('frage', '') if ereignis == 'Notification' else ''
    if ereignis == 'Stop':
        antwort = kurz(h.get('last_assistant_message'), 320) or antwort
        frage = offene_frage(h.get('last_assistant_message'))
    elif ereignis == 'UserPromptSubmit':
        auftrag = kurz(h.get('prompt'), 320) or auftrag
    # Wer hat diese Runde angestossen? Nachrichten anderer Terminals und Hintergrund-Meldungen zaehlen nicht als Auftrag des Inhabers.
    quelle = alt.get('quelle', 'du')
    if ereignis == 'UserPromptSubmit':
        roh = str(h.get('prompt') or '')
        quelle = 'terminal' if ('cross-session-message' in roh or 'task-notification' in roh
                                or re.match(r'\s*Terminal \d+ an (Terminal \d+|dich|alle)', roh)) else 'du'
    alle[sid] = {'name': name, 'zustand': zustand, 'seit': time.time(), 'ordner': cwd, 'auftrag': auftrag, 'antwort': antwort, 'pid': claude_pid() or alt.get('pid') or 0, 'quelle': quelle, 'frage': frage}
    if zustand == 'fertig':
        pid = claude_pid()
        if hintergrund_shells(pid):
            zustand = alle[sid]['zustand'] = 'hintergrund'
            subprocess.Popen([sys.executable, os.path.abspath(__file__), 'waechter', sid, str(pid)], stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, start_new_session=True)
    schreibe(alle)
    if zustand in ('arbeitet', 'hintergrund'):
        return
    if zustand == 'fertig':
        # Ton nur, wenn der Inhaber die Runde angestossen hat und das Terminal 20 Sekunden lang wirklich fertig bleibt.
        # Runden, die ein anderes Terminal angestossen hat, bleiben still, ausser die Antwort endet mit einer Frage an den Inhaber.
        if quelle != 'du' and not frage:
            return
        subprocess.Popen([sys.executable, os.path.abspath(__file__), 'ton', sid, repr(alle[sid]['seit'])], stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, start_new_session=True)
        return
    text = TEXT[zustand]
    if h.get('message'):
        text = ohne_geheimnisse(str(h['message']))[:120]
    melde(name, text, sid, braucht=True)


def handy_text(name: str, sid: str, braucht: bool) -> str:
    """Aufs Handy geht kein Inhalt: nur 'Terminal N braucht dich' oder 'Terminal N ist fertig'.
    Heisst die Sitzung nicht 'Terminal N', steht dort die Kurz-ID statt eines frei gewaehlten Namens oder Ordners."""
    wer = name.strip() if re.fullmatch(r'Terminal \d+', name.strip()) else f'Terminal {sid[:8]}'
    return f'{wer} braucht dich' if braucht else f'{wer} ist fertig'


def melde(name: str, text: str, sid: str, braucht: bool):
    name, text = ohne_geheimnisse(name), ohne_geheimnisse(text)
    if os.environ.get('CLAUDE_TEAM_STILL'):  # Tests: kein Ton, keine Mitteilung, kein Push
        return
    if not os.path.exists(os.path.join(ROOT, 'ton-aus')):
        subprocess.Popen(['/usr/bin/afplay', '/System/Library/Sounds/Glass.aiff'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         stdin=subprocess.DEVNULL, start_new_session=True)
    if handy_lesen().get('an'):
        handy_senden(handy_text(name, sid, braucht))
    skript = 'on run argv\ndisplay notification (item 2 of argv) with title (item 1 of argv)\nend run'
    subprocess.Popen(['/usr/bin/osascript', '-e', skript, name, text], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     stdin=subprocess.DEVNULL, start_new_session=True)


def ton_spaeter(sid: str, seit: str):
    time.sleep(20)
    e = lade().get(sid) or {}
    if e.get('zustand') == 'fertig' and repr(e.get('seit')) == seit and lebt(e.get('pid') or os.getpid()):
        melde(e.get('name') or sid[:8], 'hat eine Frage an dich' if e.get('frage') else 'fertig, nichts offen', sid, braucht=bool(e.get('frage')))


def liste():
    jetzt = time.time()
    zeilen = [v for v in lade().values() if jetzt - v.get('seit', 0) < 86400]
    zeilen.sort(key=lambda v: v.get('name', ''))
    if not zeilen:
        print('Noch keine Meldung eingegangen.')
        return
    breite = max(len(v['name']) for v in zeilen)
    for v in zeilen:
        minuten = int((jetzt - v['seit']) / 60)
        seit = f'seit {minuten} min' if minuten < 90 else f'seit {minuten // 60} h'
        print(f"{v['name']:<{breite}}  {TEXT.get(v['zustand'], v['zustand']):<24}  {seit}")


def befehle():
    """Je Terminal aus terminals-rollen.json der Befehl zum Wiederoeffnen, oder der Starttext fuer ein neues Fenster."""
    import glob
    try:
        with open(ROLLEN) as f:
            r = json.load(f)
    except Exception:
        print('terminals-rollen.json fehlt oder ist nicht lesbar.')
        return
    sitz = {name: kurz_id for kurz_id, name in (r.get('sitzungen') or {}).items()}
    alle = lade()
    for name in sorted(r.get('personen') or {}):
        p = r['personen'][name]
        titel, aufgabe = p.get('titel', ''), p.get('aufgabe', '')
        print(f"{name} · {titel} · {aufgabe}")
        kurz_id = sitz.get(name)
        voll = next((sid for sid in alle if kurz_id and sid.startswith(kurz_id)), None)
        if kurz_id and not voll:
            treffer = glob.glob(os.path.join(ROOT, '*', 'sessions', f'{kurz_id}*.md'))
            voll = os.path.basename(treffer[0])[:-3] if treffer else None
        if voll:
            ordner = (alle.get(voll) or {}).get('ordner') or os.getcwd()
            laeuft = lebt((alle.get(voll) or {}).get('pid')) if (alle.get(voll) or {}).get('pid') else False
            modell = f" --model {p['modell']}" if p.get('modell') else ''
            print(f'  cd "{ordner}" && claude{modell} --resume {voll}' + ('   (läuft gerade)' if laeuft else ''))
        else:
            neu_modell = f" --model {p['modell']}" if p.get('modell') else ''
            plan = f' Lies den Plan {r["plan"]} und schreib deinen Stand nur in deinen eigenen Abschnitt.' if r.get('plan') else ''
            print(f'  neu: claude{neu_modell} starten, dann als ersten Auftrag: Du bist {name} ({titel}). Deine Aufgabe: {aufgabe}.{plan} Lies zuerst den Skill kommandozentrale, Abschnitt "Was die Terminals wissen müssen", und melde dich bei Terminal 1.')
        print()


if __name__ == '__main__':
    arg = sys.argv[1] if len(sys.argv) > 1 else 'liste'
    if arg == 'liste':
        liste()
    elif arg == 'befehle':
        befehle()
    elif arg == 'ton':
        ton_spaeter(sys.argv[2], sys.argv[3])
    elif arg == 'waechter':
        waechter(sys.argv[2], int(sys.argv[3]))
    elif arg == 'handy':
        handy(sys.argv[2] if len(sys.argv) > 2 else '')
    else:
        try:
            hook(arg)
        except Exception:
            pass
