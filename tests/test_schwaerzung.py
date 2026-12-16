#!/usr/bin/env python3
"""Prueft, dass ein Schluessel aus Prompts, Titeln und Antworten in keiner Datei landet.

Start:  python3 tests/test_schwaerzung.py

Installiert in einen Wegwerf-Ordner (eigenes HOME, eigener Basisordner), ruft die Hooks mit einem erfundenen
Schluessel auf und durchsucht danach jede Datei unter dem Basisordner. Fasst ~/.claude und ~/.claude-handoffs nicht an.
Dazu je Schluesselformat ein Untertest direkt an ohne_geheimnisse (Klasse Muster).
Nur Standard-Python."""
import base64
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Erfunden, nur fuer diesen Test; in Teilen zusammengesetzt, damit der Quelltext selbst keinen Schluessel enthaelt.
SCHLUESSEL = 'sk-' + 'ant-api03-' + 'TESTtestTEST0123456789abcdefXYZ'
ZUWEISUNG_WERT = 'PLATZHALTERnichtEcht42'
ZUWEISUNG = 'to' + 'ken=' + ZUWEISUNG_WERT
TEILE = [SCHLUESSEL, SCHLUESSEL[:20], ZUWEISUNG_WERT]


def _b64(text):
    return base64.urlsafe_b64encode(text.encode()).decode().rstrip('=')


def _pem(art, schluss=True):
    kopf = '-----BEGIN ' + (art + ' ' if art else '') + 'PRIVATE ' + 'KEY-----'
    fuss = '-----END ' + (art + ' ' if art else '') + 'PRIVATE ' + 'KEY-----'
    text = kopf + '\nPLATZHALTERnichtEchtZeileEins0000\nPLATZHALTERnichtEchtZeileZwei1111' + ('\n' + fuss if schluss else '')
    return text, [kopf, 'ZeileEins', 'ZeileZwei'] + ([fuss] if schluss else [])


# Je Format: (Name, Text mit Platzhalter, Teile, die danach fehlen muessen, Teile, die bleiben muessen).
# Alle Werte erkennbar erfunden und zur Laufzeit zusammengesetzt, damit der Quelltext keinen Schluessel enthaelt.
JWT_KURZ = _b64('{"alg":"none"}') + '.' + _b64('{"platzhalter":"nicht echt"}') + '.' + 'PLATZHALTERsignatur'
FORMATE = [
    ('sk_live_', 'sk' + '_live_' + 'PLATZHALTERnichtEcht0000', ['PLATZHALTERnichtEcht0000'], []),
    ('sk_test_', 'sk' + '_test_' + 'PLATZHALTERnichtEcht0001', ['PLATZHALTERnichtEcht0001'], []),
    ('rk_live_', 'rk' + '_live_' + 'PLATZHALTERnichtEcht0002', ['PLATZHALTERnichtEcht0002'], []),
    ('rk_test_', 'rk' + '_test_' + 'PLATZHALTERnichtEcht0003', ['PLATZHALTERnichtEcht0003'], []),
    ('glpat-', 'gl' + 'pat-' + 'PLATZHALTERnichtEcht0004', ['PLATZHALTERnichtEcht0004'], []),
    ('npm_', 'np' + 'm_' + 'PLATZHALTERnichtEcht00000000000000005', ['PLATZHALTERnichtEcht00000000000000005'], []),
    ('AIza', 'AI' + 'za' + 'PLATZHALTERnichtEcht0000000000000006', ['PLATZHALTERnichtEcht0000000000000006'], []),
    ('private key, ganzer Block', *_pem(''), []),
    ('private key RSA', *_pem('RSA'), []),
    ('private key ohne Ende (abgeschnitten)', *_pem('OPENSSH', schluss=False), []),
    ('://user:pass@, nur das Passwort', 'postgres://' + 'nutzer' + ':' + 'PLATZHALTERpw7' + '@db.example.com/x',
     ['PLATZHALTERpw7'], ['postgres://nutzer:[SECRET]@db.example.com/x']),
    ('*_API_KEY=', 'MEIN_DIENST' + '_API_' + 'KEY=' + 'PLATZHALTERwert8', ['PLATZHALTERwert8'], ['MEIN_DIENST_API_KEY=[SECRET]']),
    ('JWT, alle drei Teile, kurzer Kopf', JWT_KURZ, JWT_KURZ.split('.'), []),
    ('geschwaerztes JSON bleibt gueltig', json.dumps({'auftrag': 'nutze ' + ZUWEISUNG, 'antwort': 'ok'}), [ZUWEISUNG_WERT], []),
]
for _wort in ('pass' + 'word', 'pass' + 'wd', 'pwd', 'secret', 'token', 'api_key', 'apikey', 'access_key'):
    for _trenner in ('=', ': ', ' = '):
        FORMATE.append((f'{_wort}{_trenner}'.rstrip(), f'Bitte {_wort}{_trenner}PLATZHALTERwert9 nutzen',
                        ['PLATZHALTERwert9'], [f'{_wort}{_trenner}[SECRET] nutzen']))
UNVERAENDERT = ['Das Passwort ist geaendert', 'npm install', 'pwd zeigt den Ordner', 'https://example.com/a@b', 'Schluessel: siehe Tresor']


class Muster(unittest.TestCase):
    """Prueft ohne_geheimnisse direkt, je Format ein Untertest."""

    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, os.path.join(REPO, 'bin'))
        import hooklib
        cls.schwaerze = staticmethod(hooklib.ohne_geheimnisse)

    def test_formate(self):
        for name, text, weg, bleibt in FORMATE:
            with self.subTest(name):
                aus = self.schwaerze(text)
                for t in weg:
                    self.assertNotIn(t, aus)
                for t in bleibt:
                    self.assertIn(t, aus)
                if 'JSON' in name:
                    json.loads(aus)

    def test_normaler_text_bleibt(self):
        for text in UNVERAENDERT:
            with self.subTest(text):
                self.assertEqual(self.schwaerze(text), text)


class Schwaerzung(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix='ctt-test-')
        self.home = os.path.join(self.tmp, 'home')
        self.root = os.path.join(self.tmp, 'basis')
        os.makedirs(os.path.join(self.home, '.claude'))
        self.env = {**os.environ, 'HOME': self.home, 'CLAUDE_HANDOFFS_DIR': self.root, 'CLAUDE_TEAM_STILL': '1'}
        r = subprocess.run([sys.executable, os.path.join(REPO, 'install.py')], env=self.env, capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def hook(self, skript, ereignis, daten):
        r = subprocess.run([sys.executable, os.path.join(self.root, 'bin', skript), ereignis], input=json.dumps(daten),
                           env=self.env, capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def test_schluessel_landet_in_keiner_datei(self):
        sid = '11111111-2222-3333-4444-555555555555'
        cwd = os.path.join(self.tmp, 'projekt')
        os.makedirs(cwd)
        transkript = os.path.join(self.tmp, 'transkript.jsonl')
        with open(transkript, 'w') as f:
            for zeile in ({'type': 'user', 'message': {'content': f'Bitte nutze {SCHLUESSEL} fuer den Test'}},
                          {'type': 'ai-title', 'aiTitle': f'Test mit {SCHLUESSEL}'},
                          {'type': 'custom-title', 'customTitle': f'Name {SCHLUESSEL}'}):
                f.write(json.dumps(zeile) + '\n')
        basis = {'session_id': sid, 'cwd': cwd, 'transcript_path': transkript}
        prompt = f'Erster Auftrag mit {SCHLUESSEL} am Anfang, {ZUWEISUNG}'
        self.hook('hook.py', 'SessionStart', {**basis, 'source': 'startup', 'session_title': f'Titel {SCHLUESSEL}'})
        self.hook('hook.py', 'UserPromptSubmit', {**basis, 'prompt': prompt})
        self.hook('melden.py', 'UserPromptSubmit', {**basis, 'prompt': prompt})
        antwort = f'Erledigt, der Schluessel {SCHLUESSEL} ist eingetragen. Soll ich {SCHLUESSEL} noch pruefen?'
        self.hook('hook.py', 'Stop', {**basis, 'last_assistant_message': antwort})
        self.hook('melden.py', 'Stop', {**basis, 'last_assistant_message': antwort})
        self.hook('melden.py', 'Notification', {**basis, 'message': f'Claude braucht Freigabe fuer {SCHLUESSEL}'})
        self.hook('hook.py', 'PostCompact', {**basis, 'compact_summary': f'Zusammenfassung mit {SCHLUESSEL}'})
        uebergabe = os.path.join(self.tmp, 'uebergabe.md')
        with open(uebergabe, 'w') as f:
            f.write(f'## Aktuelle Aufgabe\nTest der Schwaerzung mit {SCHLUESSEL}, lang genug fuer die Mindestlaenge.\n')
        bin_ = os.path.join(self.root, 'bin')
        for befehl in (['uebergabe.py', 'zuordnen', sid, '--projekt', 'projekt-a'],
                       ['uebergabe.py', 'schreiben', sid, '--datei', uebergabe, '--aufgabe', f'Aufgabe {SCHLUESSEL}'],
                       ['checkpoint.py', sid]):
            r = subprocess.run([sys.executable, os.path.join(bin_, befehl[0]), *befehl[1:]], env=self.env, capture_output=True, text=True, timeout=60)
            self.assertEqual(r.returncode, 0, befehl[0] + ': ' + r.stdout + r.stderr)

        erwartet = ['INDEX.md', 'terminals.json', 'terminals-daten.js', os.path.join('.state', 'aktiv', sid + '.json'),
                    os.path.join('.state', 'verlauf', sid + '.jsonl'), os.path.join('projekt-a', 'sessions', sid + '.md')]
        for pfad in erwartet:
            self.assertTrue(os.path.exists(os.path.join(self.root, pfad)), f'{pfad} fehlt, der Test haette nichts geprueft')
        with open(os.path.join(self.root, 'INDEX.md')) as f:
            self.assertIn('[SECRET]', f.read(), 'INDEX.md enthaelt den geschwaerzten Titel nicht')

        funde = []
        for ordner, _, dateien in os.walk(self.root):
            for n in dateien:
                p = os.path.join(ordner, n)
                with open(p, 'rb') as f:
                    inhalt = f.read()
                funde += [f'{os.path.relpath(p, self.root)}: {t[:12]}…' for t in TEILE if t.encode() in inhalt]
        self.assertEqual(funde, [], 'Schluessel im Klartext gefunden')
        for pfad in ('terminals.json', os.path.join('.state', 'aktiv', sid + '.json')):
            with open(os.path.join(self.root, pfad)) as f:
                json.load(f)
        with open(os.path.join(self.root, '.state', 'verlauf', sid + '.jsonl')) as f:
            for zeile in f:
                json.loads(zeile)


if __name__ == '__main__':
    unittest.main(verbosity=2)
