#!/usr/bin/env python3
"""Traegt melden.py als zusaetzlichen Hook (Stop, Notification, UserPromptSubmit) in ~/.claude/settings.json ein.
  melden-einrichten.py          eintragen (bestehende Hooks bleiben unveraendert, vorher Backup)
  melden-einrichten.py --raus   wieder austragen
Ist bereits in install.py enthalten; nur noetig, wenn du die Team-Meldung einzeln an- oder abschalten willst."""
import datetime
import json
import os
import shutil
import sys

S = os.path.expanduser('~/.claude/settings.json')
EREIGNISSE = ('Stop', 'Notification', 'UserPromptSubmit')
PY = '/usr/bin/python3' if os.path.exists('/usr/bin/python3') else sys.executable
BEFEHL = f'{PY} {os.path.join(os.path.dirname(os.path.abspath(__file__)), "melden.py")} '

roh = open(S).read() if os.path.exists(S) else '{}'
c = json.loads(roh)
if os.path.exists(S):
    shutil.copy2(S, S + '.bak-' + datetime.datetime.now().strftime('%Y%m%d-%H%M%S'))
hooks = c.setdefault('hooks', {})
for ev in EREIGNISSE:
    gruppen = [g for g in hooks.get(ev, []) if not any(h.get('command') == BEFEHL + ev for h in g.get('hooks', []))]
    if '--raus' not in sys.argv:
        gruppen.append({'hooks': [{'type': 'command', 'command': BEFEHL + ev, 'timeout': 10}]})
    if gruppen:
        hooks[ev] = gruppen
    else:
        hooks.pop(ev, None)
einzug = 4 if roh.startswith('{\n    "') else 2
os.makedirs(os.path.dirname(S), exist_ok=True)
tmp = S + '.tmp'
with open(tmp, 'w') as f:
    f.write(json.dumps(c, ensure_ascii=False, indent=einzug) + '\n')
os.replace(tmp, S)
print('Ausgetragen.' if '--raus' in sys.argv else 'Eingetragen: Stop, Notification, UserPromptSubmit.')
