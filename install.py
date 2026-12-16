#!/usr/bin/env python3
"""Installiert claude-terminal-team.

  python3 install.py                 kopiert Skripte, Seite und Skills, legt config.json an (falls fehlend)
                                     und traegt Hooks + Statusline in ~/.claude/settings.json ein (vorher Backup)
  python3 install.py --nur-anzeigen  kopiert nichts nach ~/.claude, zeigt nur den settings.json-Ausschnitt
  python3 install.py --launchd       zusaetzlich: macOS-LaunchAgent (Checkpoint alle 10 Minuten) als plist schreiben
  python3 install.py --raus          Hooks und Statusline dieses Systems aus settings.json entfernen (vorher Backup),
                                     dazu die Befehle team und neu und die Skills kommandozentrale und uebergabe (vorher Backup)

Optionen:
  --skills-ueberschreiben            vorhandene Skills gleichen Namens ersetzen (sonst bleiben sie unberuehrt)
  --statusline-ersetzen              eine vorhandene, fremde Statusline ersetzen (sonst bleibt sie)
  --befehle / --ohne-befehle         Befehle team und neu ohne Rueckfrage anlegen bzw. nicht anlegen
                                     (Standard: fragen; Link in ~/.local/bin, falls nicht im PATH Alias in ~/.zshrc mit Backup)

Basisordner: Umgebungsvariable CLAUDE_HANDOFFS_DIR, sonst ~/.claude-handoffs. Deine Daten (config.json,
terminals-rollen.json, Sessions) werden nie ueberschrieben."""
import datetime
import json
import os
import plistlib
import shlex
import shutil
import sys

QUELLE = os.path.dirname(os.path.abspath(__file__))
HOME = os.path.expanduser('~')
STANDARD_ROOT = os.path.join(HOME, '.claude-handoffs')
ROOT = os.environ.get('CLAUDE_HANDOFFS_DIR') or STANDARD_ROOT
BIN = os.path.join(ROOT, 'bin')
SETTINGS = os.path.join(HOME, '.claude', 'settings.json')
SKILLS = os.path.join(HOME, '.claude', 'skills')
PY = '/usr/bin/python3' if os.path.exists('/usr/bin/python3') else (sys.executable or 'python3')
LABEL = 'local.claude-terminal-team.checkpoint'

HOOKS = {  # Ereignis -> (Skript, Timeout, Matcher)
    'SessionStart': [('hook.py', 20, None)],
    'UserPromptSubmit': [('hook.py', 10, None), ('melden.py', 10, None)],
    'Stop': [('hook.py', 40, None), ('melden.py', 10, None)],
    'PreCompact': [('hook.py', 20, None)],
    'PostCompact': [('hook.py', 20, None)],
    'SessionEnd': [('hook.py', 45, None)],
    'StopFailure': [('hook.py', 30, 'rate_limit|overloaded|server_error|unknown')],
    'CwdChanged': [('hook.py', 10, None)],
    'Notification': [('melden.py', 10, None)],
}


def befehl(skript: str, *args) -> str:
    vorne = '' if ROOT == STANDARD_ROOT else f'CLAUDE_HANDOFFS_DIR={shlex.quote(ROOT)} '
    return vorne + ' '.join(shlex.quote(t) for t in (PY, os.path.join(BIN, skript), *args))


def ausschnitt() -> dict:
    hooks = {}
    for ev, liste in HOOKS.items():
        for skript, timeout, matcher in liste:
            g = {'hooks': [{'type': 'command', 'command': befehl(skript, ev), 'timeout': timeout}]}
            if matcher:
                g = {'matcher': matcher, **g}
            hooks.setdefault(ev, []).append(g)
    return {'hooks': hooks, 'statusLine': {'type': 'command', 'command': befehl('statusline.py'), 'padding': 0}}


def ist_unser(cmd: str) -> bool:
    # Auch alte Eintraege ohne Anfuehrungszeichen erkennen.
    cmd = cmd or ''
    return os.path.join(BIN, '') in cmd or any(shlex.quote(os.path.join(BIN, s)) in cmd for s in ('hook.py', 'melden.py', 'statusline.py'))


def settings_lesen():
    if not os.path.exists(SETTINGS):
        return {}, '{}'
    roh = open(SETTINGS).read()
    return json.loads(roh or '{}'), roh


def settings_schreiben(d: dict, roh: str):
    os.makedirs(os.path.dirname(SETTINGS), exist_ok=True)
    if os.path.exists(SETTINGS):
        sicher = SETTINGS + '.bak-' + datetime.datetime.now().strftime('%Y%m%d-%H%M%S')
        shutil.copy2(SETTINGS, sicher)
        print('Backup:', sicher)
    einzug = 4 if roh.startswith('{\n    "') else 2
    tmp = SETTINGS + '.tmp'
    with open(tmp, 'w') as f:
        f.write(json.dumps(d, ensure_ascii=False, indent=einzug) + '\n')
    os.replace(tmp, SETTINGS)


def hooks_entfernen(d: dict):
    hooks = d.get('hooks') or {}
    for ev in list(hooks):
        gruppen = [g for g in hooks[ev] if not any(ist_unser(h.get('command')) for h in g.get('hooks', []))]
        if gruppen:
            hooks[ev] = gruppen
        else:
            hooks.pop(ev)
    if not hooks:
        d.pop('hooks', None)
    if ist_unser((d.get('statusLine') or {}).get('command')):
        d.pop('statusLine')


def hooks_eintragen(d: dict, statusline_ersetzen: bool):
    hooks_entfernen(d)
    neu = ausschnitt()
    hooks = d.setdefault('hooks', {})
    for ev, gruppen in neu['hooks'].items():
        hooks.setdefault(ev, []).extend(gruppen)
    if not d.get('statusLine') or statusline_ersetzen:
        d['statusLine'] = neu['statusLine']
    else:
        print('Hinweis: vorhandene Statusline bleibt (--statusline-ersetzen ersetzt sie). Ohne unsere Statusline fehlen die Limit-Werte.')


def kopieren(skills_ueberschreiben: bool):
    os.makedirs(BIN, mode=0o700, exist_ok=True)
    for n in sorted(os.listdir(os.path.join(QUELLE, 'bin'))):
        q = os.path.join(QUELLE, 'bin', n)
        if os.path.isfile(q):
            shutil.copy2(q, os.path.join(BIN, n))
            os.chmod(os.path.join(BIN, n), 0o755)
    shutil.copy2(os.path.join(QUELLE, 'terminals.html'), os.path.join(ROOT, 'terminals.html'))
    os.makedirs(os.path.join(ROOT, 'templates'), exist_ok=True)
    for n in sorted(os.listdir(os.path.join(QUELLE, 'templates'))):
        shutil.copy2(os.path.join(QUELLE, 'templates', n), os.path.join(ROOT, 'templates', n))
    for ziel, vorlage in (('config.json', 'config.example.json'), ('terminals-rollen.json', 'terminals-rollen.example.json')):
        p = os.path.join(ROOT, ziel)
        if not os.path.exists(p):
            shutil.copy2(os.path.join(QUELLE, vorlage), p)
            os.chmod(p, 0o600)
            print(f'Angelegt: {p} (bitte anpassen)')
    for name in sorted(os.listdir(os.path.join(QUELLE, 'skills'))):
        q = os.path.join(QUELLE, 'skills', name, 'SKILL.md')
        z = os.path.join(SKILLS, name, 'SKILL.md')
        if os.path.exists(z) and not skills_ueberschreiben:
            print(f'Skill {name} existiert schon, bleibt unveraendert ({z})')
            continue
        os.makedirs(os.path.dirname(z), exist_ok=True)
        shutil.copy2(q, z)
        print(f'Skill {name} -> {z}')


BEFEHLE = ('team', 'neu')
LOKAL = os.path.join(HOME, '.local', 'bin')
ZSHRC = os.path.join(HOME, '.zshrc')
ZSH_MARKE = ('# claude-terminal-team: Befehle team und neu (install.py --raus entfernt diesen Block)', '# claude-terminal-team: Ende')


def frage(text: str, a: list) -> bool:
    """--befehle = ja, --ohne-befehle = nein, sonst fragen (ohne Terminal: nein)."""
    if '--befehle' in a:
        return True
    if '--ohne-befehle' in a or not sys.stdin.isatty():
        return False
    return input(f'{text} [J/n] ').strip().lower() in ('', 'j', 'ja', 'y', 'yes')


def sichern(pfad: str):
    if os.path.exists(pfad):
        z = f'{pfad}.bak-{datetime.datetime.now().strftime("%Y%m%d-%H%M%S")}'
        shutil.copy2(pfad, z)
        print(f'Backup: {z}')


def befehle_einrichten(a: list) -> bool:
    """Bietet an, team und neu als Link in ~/.local/bin anzulegen; liegt der Ordner nicht im PATH, zusaetzlich Aliase in ~/.zshrc."""
    if not frage(f'Befehle team und neu als Link in {LOKAL} anlegen?', a):
        return False
    os.makedirs(LOKAL, exist_ok=True)
    for n in BEFEHLE:
        z = os.path.join(LOKAL, n)
        if os.path.islink(z) and os.readlink(z) == os.path.join(BIN, n):
            continue
        if os.path.exists(z) or os.path.islink(z):
            print(f'{z} existiert schon und gehoert nicht zu uns, bleibt unveraendert')
            continue
        os.symlink(os.path.join(BIN, n), z)
        print(f'Befehl {n} -> {z}')
    if LOKAL in os.environ.get('PATH', '').split(os.pathsep):
        return True
    with open(ZSHRC) if os.path.exists(ZSHRC) else open(os.devnull) as f:
        if ZSH_MARKE[0] in f.read():
            return True
    if not frage(f'{LOKAL} steht nicht im PATH. Aliase team und neu in {ZSHRC} eintragen (vorher Backup)?', a):
        print(f'Ohne Alias: {os.path.join(BIN, "team")} mit vollem Pfad aufrufen.')
        return False
    sichern(ZSHRC)
    with open(ZSHRC, 'a') as f:
        f.write('\n' + ZSH_MARKE[0] + '\n' + ''.join(f"alias {n}='{os.path.join(BIN, n)}'\n" for n in BEFEHLE) + ZSH_MARKE[1] + '\n')
    print(f'Aliase eingetragen in {ZSHRC} (gilt in neuen Terminal-Fenstern)')
    return True


def befehle_entfernen():
    for n in BEFEHLE:
        z = os.path.join(LOKAL, n)
        if os.path.islink(z) and os.readlink(z) == os.path.join(BIN, n):
            os.remove(z)
            print(f'Link entfernt: {z}')
    if not os.path.exists(ZSHRC):
        return
    with open(ZSHRC) as f:
        roh = f.read()
    i, j = roh.find(ZSH_MARKE[0]), roh.find(ZSH_MARKE[1])
    if i < 0 or j < i:
        return
    sichern(ZSHRC)
    neu = roh[:i].rstrip('\n') + '\n' + roh[j + len(ZSH_MARKE[1]):].lstrip('\n')
    with open(ZSHRC, 'w') as f:
        f.write(neu)
    print(f'Aliase entfernt aus {ZSHRC}')


def skills_entfernen():
    """Entfernt unsere Skills aus ~/.claude/skills; vorher Kopie in den Basisordner (ausserhalb von skills, sonst laedt Claude sie weiter)."""
    ziel = os.path.join(ROOT, 'skills-backup-' + datetime.datetime.now().strftime('%Y%m%d-%H%M%S'))
    for name in sorted(os.listdir(os.path.join(QUELLE, 'skills'))):
        ordner = os.path.join(SKILLS, name)
        if not os.path.isdir(ordner) or os.path.islink(ordner):
            continue
        shutil.copytree(ordner, os.path.join(ziel, name))
        shutil.rmtree(ordner)
        print(f'Skill {name} entfernt, Backup: {os.path.join(ziel, name)}')


def launchd():
    ordner = os.path.join(HOME, 'Library', 'LaunchAgents')
    os.makedirs(ordner, exist_ok=True)
    log = os.path.join(ROOT, '.state', 'log')
    os.makedirs(log, exist_ok=True)
    p = os.path.join(ordner, LABEL + '.plist')
    env = {'PATH': '/usr/local/bin:/opt/homebrew/bin:/usr/bin:/bin'}
    if ROOT != STANDARD_ROOT:
        env['CLAUDE_HANDOFFS_DIR'] = ROOT
    plist = {
        'Label': LABEL,
        'ProgramArguments': [PY, os.path.join(BIN, 'checkpoint.py'), '--alle'],
        'StartInterval': 600,
        'RunAtLoad': False,
        'Nice': 10,
        'StandardOutPath': os.path.join(log, 'launchd.log'),
        'StandardErrorPath': os.path.join(log, 'launchd.err'),
        'EnvironmentVariables': env,
    }
    with open(p, 'wb') as f:
        plistlib.dump(plist, f)
    print(f'LaunchAgent geschrieben: {p}')
    print(f'Starten mit: launchctl bootstrap gui/$(id -u) {shlex.quote(p)}')


def main(a):
    if '-h' in a or '--help' in a:
        print(__doc__)
        return 0
    if '--nur-anzeigen' in a:
        print('In ~/.claude/settings.json zusammenfuehren (bestehende Hooks behalten):')
        print(json.dumps(ausschnitt(), ensure_ascii=False, indent=2))
        return 0
    if '--raus' in a:
        d, roh = settings_lesen()
        hooks_entfernen(d)
        settings_schreiben(d, roh)
        befehle_entfernen()
        skills_entfernen()
        print('Hooks, Statusline, Befehle und Skills entfernt. Daten in', ROOT, 'bleiben.')
        return 0
    os.makedirs(ROOT, mode=0o700, exist_ok=True)
    kopieren('--skills-ueberschreiben' in a)
    d, roh = settings_lesen()
    hooks_eintragen(d, '--statusline-ersetzen' in a)
    settings_schreiben(d, roh)
    print('Hooks eingetragen in', SETTINGS)
    befehl_team = 'team' if befehle_einrichten(a) else os.path.join(BIN, 'team')
    if '--launchd' in a:
        launchd()
    print(f'\nFertig. Basisordner: {ROOT}\nNaechste Schritte: {os.path.join(ROOT, "config.json")} anpassen, Claude Code neu starten, "{befehl_team}" oeffnet die Team-Seite.')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
