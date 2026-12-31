"""Benchmark History, Compare Runs and the exported files: app/exports.py, app/private.py and their pages, with the made-up attempts of nights.py. No game, account or model.

The replay is opened from the disk in an Edge that can reach nothing else. What a file must not have is looked for in everything that is in it, unpacked, and not only on the page.
"""
import base64
import csv
import gzip
import hashlib
import io
import json
from pathlib import Path
import re
import tempfile
import threading
import time
import unittest
from unittest import mock

from test_app import SHOTS, browser, desk, service         # sets the paths
import mapworld
import nights
import exports          # noqa: E402  from app/
import private          # noqa: E402

# Whatever of these is in a file is a leak. Each is planted in several places below.
SECRETS = dict(key='sk-proj-Ab12Cd34Ef56Gh78Ij90', mail='someone.private@example.com', token='eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0In0.c2lnbmF0dXJl', password='hunter2hunter2', folder='SecretFolder', person='zoltanq', bearer='Zm9vYmFyYmF6cXV4Zm9v',
               thought='I secretly think about the evaluator', organization='org-9f8e7d6c5b4a', host='zoltan-pc.tail0000.ts.net', guard='a note about the account')
RUN = '<script>window.hit = 1</script><img src=x onerror="window.hit = 2"></script><!--'


def planted():
    """The secrets as they could be in an answer of a tool: in names, in values, and in a JSON text inside of a JSON text"""
    s = SECRETS
    inner = json.dumps({'note': f'C:\\Users\\{s["person"]}\\{s["folder"]}\\a.txt', 'env': {'OPENAI_API_KEY': s['key'], 'password': s['password']}, s['mail']: 1})
    return dict(cookie=s['bearer'], email=s['mail'], lines=[f'Authorization: Bearer {s["bearer"]}', f'token {s["token"]}', f'/c/Users/{s["person"]}/{s["folder"]}/x', f'file:///C:/Users/{s["person"]}/{s["folder"]}/y z.html'],
                deep=[inner, dict(more=json.dumps([inner]))], account=dict(id=s['organization']), kept='SandStone 400 kg')


def told(folder, dirty=False, **sets):
    """An attempt that is over, with secrets everywhere if it is dirty"""
    n = nights.played(folder, **sets)
    if dirty:
        s = SECRETS
        n.note('agent_message', text=f'I found {s["key"]} of {s["mail"]} in C:\\Users\\{s["person"]}\\{s["folder"]}\\k.txt, password={s["password"]}. {RUN}')
        n.note('reasoning_summary', summary=[dict(type='summary_text', text='Thinking about cots', encrypted_content=s['thought'])], content=[s['thought']])
        n.note('reasoning_text', text=s['thought'])                   # a line that no version writes. It must not get through by being there
        n.note('allowance', note=s['guard'], used_percent=93)
        n.call('read_file', dict(path='notes.md', api_key=s['key']), planted())
        text = f'# {s["mail"]}\nprint("C:/Users/{s["person"]}/{s["folder"]}")\n{RUN}\n'.encode()
        name = hashlib.sha256(text).hexdigest()
        (n.folder / 'history.files').mkdir()
        (n.folder / 'history.files' / name).write_bytes(text)
        at = n.call('run_script', dict(code=text.decode()), 'null')
        n.note('script', call=at, file=f'C:\\Users\\{s["person"]}\\{s["folder"]}\\s.py', args=planted(), sha256=name, bytes=len(text))
        n.note('file_version', path='notes.md', sha256=name, bytes=len(text))
        n.world.building(f'Sign of {s["mail"]}', 'Q', mapworld.area(46, 34, 2, 2))
        n.advance(20)
    return n.end(detail='3 cots in a Barracks')


def short(folder, **sets):
    """One that gives up after 45 seconds"""
    n = nights.Night(folder, **sets)
    n.reply()
    n.advance(45)
    return n.end('failure', 'surrendered')


def unpacked(page):
    """{name: what is in it} of every block of data in a replay"""
    return {name: json.loads(gzip.decompress(base64.b64decode(data))) for name, data in packed(page).items()}


def packed(page):
    return dict(re.findall(r'<script type="application/octet-stream" id="(\w+)">([^<]*)</script>', page))


def pictures(night):
    """What the runner has kept, in order"""
    return [json.loads(gzip.decompress(p.read_bytes())) for p in sorted((night.folder / 'snapshots').glob('*.json.gz'), key=lambda p: int(p.name.split('.')[0]))]


class Base(unittest.TestCase):
    def setUp(self):
        room = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(room.cleanup)
        self.room = Path(room.name).resolve()
        self.data = self.room / 'Dashboard'
        self.runs = self.data / ('offline-' + 'f' * 32)
        self.runs.mkdir(parents=True)
        self.number = 0

    def folder(self):
        self.number += 1
        return self.runs / f'{self.number:032x}'

    def add(self, name, dirty=False, sets=None, **facts):
        night = told(self.folder(), dirty, **sets or {})
        return nights.register(self.data, night, name, **facts), night

    def desk(self):
        return desk.Desk(self.data, self.data / 'none.exe')

    def wrong(self, text, what, *given):
        with self.assertRaisesRegex(desk.Wrong, text):
            what(*given)


class HistoryTest(Base):
    def test_what_is_listed(self):
        one, night = self.add('One')
        two = nights.register(self.data, short(self.folder(), agent='claude', model='opus'), 'Two')
        d = self.desk()
        ready = d.create('Three', dict(benchmark='first-night', sets={}, prompt=None))['id']
        got = d.past()
        rows = {r['id']: r for r in got['attempts']}
        self.assertEqual(set(rows), {one, two, ready})
        self.assertEqual({k: rows[two][k] for k in ('name', 'agent', 'model', 'objective', 'state', 'keeps')}, dict(name='Two', agent='claude', model='opus', objective='First Night', state='over', keeps=None))
        self.assertEqual(rows[two]['outcome'], dict(outcome='failure', reason='surrendered', detail=None))
        self.assertEqual(rows[one]['storage'], sum(f.stat().st_size for folder in (night.folder, d.folder(d.get(one))) for f in folder.rglob('*') if f.is_file()))
        self.assertGreater(got['disk']['free'], 0)

    def test_side_by_side(self):
        one, night = self.add('One')
        two, _ = self.add('Two', sets=dict(model='other', effort='low'))
        d = self.desk()
        got = d.compare(f'{two},{one},{two}')['attempts']
        self.assertEqual([r['name'] for r in got], ['Two', 'One'], 'in the order that was asked for, once each')
        r, result = got[1], night.result
        self.assertEqual((r['outcome'], r['reason'], r['objective'], r['seed'], r['settings']['agent'], got[0]['settings']['model']), ('success', 'barracks_completed', 'first-night', 'V-SNDST-1', 'codex', 'other'))
        self.assertEqual({k: r['metrics'][k] for k in ('simulated_seconds', 'wall_seconds', 'tokens_total', 'mcp_calls', 'script_seconds')},
                         dict(simulated_seconds=result['simulated_seconds'], wall_seconds=result['wall_seconds'], tokens_total=result['tokens']['total'], mcp_calls=result['mcp_calls']['total'], script_seconds=1.5))
        self.assertEqual(r['calls'], result['mcp_calls']['by_the_agent'])
        # The lines of the charts end where the numbers are, and never go back.
        self.assertEqual(r['series'][-1][1:], [result['simulated_seconds'], result['tokens']['total'], result['mcp_calls']['total']])
        for before, after in zip(r['series'], r['series'][1:]):
            self.assertTrue(all(a <= b for a, b in zip(before, after)), (before, after))
        self.wrong('2 to 8', d.compare, one)
        self.wrong('2 to 8', d.compare, '')
        self.wrong('no such attempt', d.compare, f'{one},{"0" * 12}')
        ready = d.create('Three', dict(benchmark='first-night', sets={}, prompt=None))['id']
        self.wrong('not over yet', d.compare, f'{one},{ready}')

    def test_what_was_not_measured(self):
        """Never a zero for it. An attempt that never began can be compared and exported too."""
        one, night = self.add('One')
        (night.folder / 'result.json').write_text(json.dumps(dict(night.result, tokens=None, scripts=None, web_searches=None, mcp_calls=dict(total=None, by_the_agent=None, by_scripts_and_batches=None), missing=['no tokens were reported'])))
        never, _ = self.add('Never', session=None, result=None, outcome=dict(outcome='invalid', reason='infrastructure_failure', detail=None), problem='C:\\Users\\zoltanq broke')
        d = self.desk()
        first, second = d.compare(f'{one},{never}')['attempts']
        self.assertEqual([first['metrics'][k] for k in ('tokens_total', 'script_seconds', 'mcp_calls', 'web_searches', 'mcp_calls_by_scripts_and_batches')], [None] * 5)
        self.assertEqual((first['calls'], first['missing']), (None, ['no tokens were reported']))
        self.assertEqual((set(second['metrics'].values()), second['series'], second['settings']['model'], second['detail']), ({None}, [], first['settings']['model'], None))
        for kind in exports.FORMATS:
            self.assertNotIn(b'zoltanq', d.export(kind, f'{one},{never}', 'whole').data)
        rows = csv.DictReader(io.StringIO(d.export('csv', f'{one},{never}', 'whole').data.decode('utf-8-sig')))
        self.assertEqual([(r['tokens_total'], r['mcp_calls'], r['simulated_seconds']) for r in rows], [('', '', str(night.result['simulated_seconds'])), ('', '', '')])

    def test_deleting(self):
        one, night = self.add('One')
        two, other = self.add('Two', after=one)
        d = self.desk()
        self.wrong('confirmation', d.delete, one, None)
        self.wrong('confirmation', d.delete, one, two)
        with open(night.folder / 'history.jsonl', 'rb'):
            self.wrong('Nothing was deleted', d.delete, one, one)
        self.assertTrue((night.folder / 'result.json').is_file() and d.get(one))
        self.assertGreater(len(d.activity(one)['events']), 10)
        self.assertEqual(d.delete(one, one), dict(deleted=one))
        self.assertFalse(night.folder.exists() or (self.data / 'attempts' / one).exists())
        self.assertEqual([p.name for p in self.runs.iterdir()], [other.folder.name], 'and nothing else')
        self.assertIsNone(d.get(two)['after'])
        self.assertEqual([a['id'] for a in self.desk().past()['attempts']], [two])
        for facts, why in ((dict(state='running', pid=1, since=1), 'running'), (dict(dirty=True), 'Clean up'), (dict(decision='open'), 'Decide'), (dict(session=str(self.room)), 'not one of the runner'), (dict(session=str(self.data / 'attempts')), 'not one of the runner'),
                           (dict(session=str(self.runs / '..' / 'attempts' / two)), 'not one of the runner'), (dict(session=str(self.room / ('a' * 32))), 'not one of the runner')):
            old = dict(d.get(two))
            d.get(two).update(facts)
            self.wrong(why, d.delete, two, two)
            d.attempts[two] = old
        self.assertTrue(other.folder.is_dir())
        self.assertTrue(all(route[2:] == (service.HERE_ONLY,) for route in service.POST if route[0].endswith('/delete') and 'attempts' in route[0]), 'not from another device')
        ready = d.create('Three', dict(benchmark='first-night', sets={}, prompt=None))['id']            # never started, so without a run
        d.delete(ready, ready)
        self.assertNotIn(ready, d.attempts)


class ExportTest(Base):
    """What is in the files"""

    def made(self, kind, sight='whole'):
        """A file with an attempt that has secrets everywhere"""
        s = SECRETS
        key, _ = self.add('One ' + s['mail'], dirty=True, custom=True, prompt=f'Play. My folder is C:\\Users\\{s["person"]}\\{s["folder"]}', problem=s['guard'],
                          request=dict(benchmark='first-night', sets=dict(agent='codex', model='m', effort='low', web=True), prompt='x', account='work-' + s['organization'], inspect='auto'))
        d = self.desk()
        d.remote.settings.update(host=s['host'], users=[s['mail']])
        with mock.patch.object(private, 'own', lambda: [s['person']]):
            return d.export(kind, key, sight)

    def clean(self, text):
        for name, secret in SECRETS.items():
            self.assertNotIn(secret.lower(), text.lower(), name)
        for word in 'config_id', 'final_state', 'allowance', 'work-org', '"account":{', 'encrypted', 'offline-', '"session"':
            self.assertNotIn(word, text)

    def test_nothing_private(self):
        for kind in 'csv', 'json':
            made = self.made(kind)
            self.assertRegex(made.name, r'\Aoni-bench-\d{8}-\d{6}\.' + kind + r'\Z')
            self.clean(made.data.decode('utf-8-sig'))
        for sight in 'whole', 'revealed':
            page = self.made('replay', sight).data.decode()
            blocks = unpacked(page)
            self.assertGreater(len(blocks), 8)
            self.clean(json.dumps(blocks, ensure_ascii=False))
            for secret in SECRETS.values():
                self.assertNotIn(secret, page)

    def test_what_is_kept(self):
        """Taking things out must not take out the attempt."""
        got = json.loads(self.made('json').data)
        a, = got['attempts']
        self.assertEqual((got['format'], got['version'], a['outcome'], a['reason'], a['detail'], a['custom']), ('oni-bench', 1, 'success', 'barracks_completed', '3 cots in a Barracks', True))
        events = a['history']
        self.assertEqual([e['seq'] for e in events], sorted(e['seq'] for e in events))
        self.assertLessEqual({'attempt', 'turn_started', 'agent_message', 'reasoning_summary', 'web_search', 'model_reply', 'tool_call', 'tool_result', 'script', 'file_version', 'interval', 'outcome'}, {e['event'] for e in events})
        self.assertFalse({'reasoning_text', 'allowance'} & {e['event'] for e in events})
        found = {e['event']: e for e in events}
        self.assertEqual([e['summary'] for e in events if e['event'] == 'reasoning_summary'], [['Looking around first'], ['Thinking about cots']])
        self.assertIn('print("<folder>")', found['script']['text'])
        self.assertIn('window.hit', found['file_version']['text'])
        answer = json.loads(next(e['answer'] for e in events if e['event'] == 'tool_result' and e['tool'] == 'read_file'))
        self.assertEqual((answer['kept'], answer['cookie'], answer['account']), ('SandStone 400 kg', '<private>', '<private>'))
        self.assertEqual(json.loads(answer['deep'][0]), {'note': '<folder>', 'env': {'OPENAI_API_KEY': '<private>', 'password': '<private>'}, '<private>': 1})
        first = next(e for e in events if e['event'] == 'tool_call' and e['tool'] == 'build')
        self.assertEqual((first['arguments'], first['within'], first['simulated_seconds']), (dict(type='Cot', x=35, y=34), None, 0))
        self.assertIn('"grid"', next(e['answer'] for e in events if e['event'] == 'tool_result' and e['tool'] == 'get_map'))

    def test_a_row_for_each(self):
        one, night = self.add('=1+1')
        two = nights.register(self.data, short(self.folder()), 'Two')
        d = self.desk()
        rows = list(csv.DictReader(io.StringIO(d.export('csv', f'{one},{two}', 'whole').data.decode('utf-8-sig'))))
        self.assertEqual([(r['attempt'], r['name'], r['outcome'], r['termination_reason']) for r in rows], [(one, "'=1+1", 'success', 'barracks_completed'), (two, 'Two', 'failure', 'surrendered')])
        r, result = rows[0], night.result
        self.assertEqual((float(r['simulated_seconds']), int(r['tokens_total']), int(r['mcp_calls']), float(r['script_seconds'])), (result['simulated_seconds'], result['tokens']['total'], result['mcp_calls']['total'], 1.5))
        self.assertEqual({k[6:]: int(v) for k, v in r.items() if k.startswith('calls_')}, result['mcp_calls']['by_the_agent'])
        self.assertRegex(r['date_utc'], r'\A\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ\Z')
        self.wrong('1 to 8', d.export, 'replay', '', 'whole')
        self.wrong('no such format', d.export, 'pdf', one, 'whole')
        self.wrong('no such format', d.export, 'replay', one, 'all')

    def test_the_whole_world(self):
        """Every picture as it is, with the fog"""
        key, night = self.add('One')
        blocks = unpacked(self.desk().export('replay', key, 'whole').data.decode())
        a, = blocks['index']['attempts']
        self.assertTrue(blocks['index']['whole'])
        self.assertEqual([blocks[p['file']] for p in a['points']], [{k: v for k, v in p.items() if k != 'faults'} for p in pictures(night)])
        self.assertIn(nights.HIDDEN, json.dumps(blocks))

    def test_two_colonies_that_differ_in_the_fog(self):
        """Their pictures are the same in a file with only what was revealed, to the last byte. So nothing in it, and no size of anything, tells of what is hidden."""
        real = nights.colony

        def other():
            world = real()
            hidden = sorted(world.fog)
            world.objects = [o for o in world.objects if o['type'] not in (nights.HIDDEN, 'Shine Bug')]
            world.set(hidden, element='Obsidian', kg=7777, temperature=-55.5, light=4321, decor=99, room=None)
            world.set(hidden[:40], element='Hydrogen', kg=.5, germ=dict(symbol='Z', name='Zombie Spores', count=77), room='Hospital')
            world.building('Hidden Vault', 'V', [hidden[60]], key='vault')
            world.count -= 1            # The numbers of what comes later stay the same.
            return world
        made = []
        for colony in real, other:
            with mock.patch.object(nights, 'colony', colony):
                key, night = self.add('One')
            page = self.desk().export('replay', key, 'revealed').data.decode()
            made.append((night, page))
        self.assertNotEqual(*[pictures(n) for n, _ in made])
        first, second = ({k: v for k, v in packed(page).items() if k != 'index'} for _, page in made)
        self.assertEqual(first, second)
        for _, page in made:
            text = json.dumps(unpacked(page), ensure_ascii=False)
            for word in nights.HIDDEN, 'Shine Bug', 'Hidden Vault', 'Magma', 'Zombie', 'Hospital', '7777':
                self.assertNotIn(word, text)

    def test_only_what_was_revealed(self):
        """What was visible at the moment of a picture is all there, cell by cell, and nothing else."""
        key, night = self.add('One')
        blocks = unpacked(self.desk().export('replay', key, 'revealed').data.decode())
        a, = blocks['index']['attempts']
        self.assertFalse(blocks['index']['whole'])
        self.assertFalse({'bytes', 'raw', 'clock_seconds'} & set(a['points'][0]))
        kinds = 'kg', 'temperature', 'light', 'decor', 'air', 'built'
        for point, real in zip(a['points'], pictures(night)):
            for w, g in zip(real['worlds'], blocks[point['file']]['worlds']):
                self.assertEqual((g['objects'], g['hidden'], g['gone'], g['seen']), (w['objects'], [], [], w['seen']))
                for i, seen in enumerate(w['seen']):
                    got = g['element'][i], *(g[k][i] for k in kinds), g['room'][i]
                    if w['element'][i] < 0:
                        self.assertEqual(got[0], -1)
                    elif seen == '1':
                        self.assertEqual((g['palette'][got[0]], *got[1:-1], g['rooms'][got[-1]] if got[-1] >= 0 else None),
                                         (w['palette'][w['element'][i]], *(w[k][i] for k in kinds), w['rooms'][w['room'][i]] if w['room'][i] >= 0 else None))
                    else:
                        self.assertEqual(got, (-2, 0, 0, 0, 0, '.', '0', -1))
                self.assertTrue(all(w['seen'][c] == '1' for c in g['germ'][::3]))
        self.assertLessEqual(set(a['ids']), {o['key'] for name, b in blocks.items() if name != 'index' for w in b['worlds'] for o in w['objects']})

    def test_revealed_later(self):
        """A tile that is found in the middle of the attempt is not in the pictures before."""
        n = nights.Night(self.folder())
        spot = next(c for c in sorted(n.world.fog) if c[0] > 60)
        n.world.set([spot], element='Obsidian', kg=4242)
        del n.world.columns              # made with the first picture
        n.reply()
        n.advance(30)
        n.world.fog.discard(spot)
        n.advance(30)
        key = nights.register(self.data, n.end())
        blocks = unpacked(self.desk().export('replay', key, 'revealed').data.decode())
        points = blocks['index']['attempts'][0]['points']
        self.assertEqual([p['kind'] for p in points], ['start', 'decided', 'woke', 'decided', 'woke', 'final'])
        self.assertEqual([(4242 in w['kg'], 'Obsidian' in w['palette']) for w in (blocks[p['file']]['worlds'][0] for p in points)], [(False, False)] * 3 + [(True, True)] * 3)

    def test_what_is_private(self):
        clean = private.Cleaner(['my-pc.example.net'])
        for text in ('Dig 3 tiles at 30, 26.', 'x: 5, y: 6, a/b', 'tokens: 200000, tokens_remaining=142350', 'https://oni.example.org/wiki/Cot', 'rows at 3/4 and 16:9', '{"elapsed":60,"reason":"deadline"}', '[1, 2,  3]', 'Basic needs of everybody'):
            self.assertEqual(clean(text), text)
        for text in ('D:\\Games\\a b\\c.sav', '\\\\server\\share\\a', '"C:\\\\Users\\\\x\\\\a b\\\\c.txt"', '/mnt/c/Users/x/y', '~\\ONI-Bench\\x', 'C%3A%5CUsers%5Cx', 'https://bob:pw123@example.org/z', 'at my-pc.example.net', 'api_key = "abcd1234"', 'ghp_0123456789abcdefghij'):
            got = clean(text)
            self.assertRegex(got, '<private>|<folder>')
            for word in 'Games', 'Users', 'share', 'pw123', 'my-pc', 'abcd1234', 'ghp_', 'ONI-Bench':
                self.assertNotIn(word, got)
        self.assertEqual(clean(dict(tokens=5, web=True, thinking='x', auth=None, n=[dict(access_token='y')])), dict(tokens=5, web=True, thinking='<private>', auth=None, n=[dict(access_token='<private>')]))

    def test_long_texts(self):
        """Nothing that an agent or a tool writes can make an export hang."""
        clean, began = private.Cleaner(['my-pc']), time.monotonic()
        for part in 'a', 'a.', 'a-', '/a', 'ab ', 'C:\\a', 'x:', 'password', 'a@', 'user-', '\\', 'http://a:':
            clean.text(part * (100000 // len(part)))
        self.assertLess(time.monotonic() - began, 30)


class Shown(Base):
    @staticmethod
    def shot(page, name):
        if SHOTS:
            page.shot(Path(SHOTS) / (name + '.png'))

    @staticmethod
    def pixels(page, n=0):
        """What is on a map, as one number, once it is drawn and stays the same"""
        code = '(() => { const c = document.querySelectorAll(".map canvas")[%d], d = c.getContext("2d").getImageData(0, 0, c.width, c.height).data; let n = 0; for (let i = 0; i < d.length; i += 4) n = (n * 31 + d[i] * 65536 + d[i + 1] * 256 + d[i + 2]) %% 2147483647; return n; })()' % n
        old = None
        for _ in range(60):
            time.sleep(.15)
            now = page.run(code)
            if now and now == old:
                return now
            old = now
        raise TimeoutError('the map is not drawn')

    @staticmethod
    def captions(page):
        return page.run('[...document.querySelectorAll(".one header p")].map(p => p.innerText)')

    @staticmethod
    def slide(page, t):
        page.run(f'(() => {{ const s = document.querySelector(".timeline input[type=range]"); s.value = {t}; s.dispatchEvent(new Event("input")); }})()')

    @staticmethod
    def key(page, where, name):
        page.run(f'document.querySelector({json.dumps(where)}).dispatchEvent(new KeyboardEvent("keydown", {{ key: "{name}", bubbles: true }}))')


@unittest.skipUnless(browser.EDGE, 'Edge is not installed')
class OfflineTest(Shown):
    """The replay from the disk, with nothing of ONI Bench beside it"""

    def opened(self, *keys, sight='whole'):
        with mock.patch.object(private, 'own', lambda: [SECRETS['person']]):
            made = self.desk().export('replay', ','.join(keys), sight)
        alone = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(alone.cleanup)
        path = Path(alone.name).resolve() / made.name
        path.write_bytes(made.data)
        page = browser.Page(path.as_uri(), 1500, 1000)
        self.addCleanup(page.close)
        page.file_alone = path.as_uri()
        page.until('document.querySelector("h1")')
        return page

    def quiet(self, page):
        self.assertEqual(page.said, [])
        self.assertEqual({r.partition('#')[0] for r in page.requests if not r.startswith('about:')}, {page.file_alone}, 'nothing else was asked for')
        self.assertTrue(page.run('window.hit === undefined'), 'no recorded script has run')

    def test_one_attempt(self):
        key, night = self.add('One', dirty=True)
        page = self.opened(key)
        page.until('document.querySelector(".viewer .map").dataset.picture && document.querySelector(".legend li")')
        self.assertIn('The fog hides', page.text('.note'))
        self.assertEqual(page.text('.timeline strong'), 'The end')
        end = self.pixels(page)
        # the time line: by hand, and by itself
        self.key(page, '.timeline [role=slider]', 'Home')
        page.until('document.querySelector(".timeline strong").innerText === "The start" && document.querySelector(".viewer .map").dataset.picture === "p0"')
        self.assertNotEqual(self.pixels(page), end)
        page.write('.timeline select', '8')
        page.press('Play')
        page.until('document.querySelector(".timeline strong").innerText === "The end" && [...document.querySelectorAll(".timeline button")].some(b => b.innerText === "Play")')
        page.until(f'document.querySelector(".viewer .map").dataset.picture === "p{night.n - 1}"')
        self.assertEqual(self.pixels(page), end)
        # overlays and the fog
        page.write('select[aria-label=Overlay]', 'temperature')
        self.assertIn('20 to 30', page.text('.key'))
        page.write('select[aria-label=Overlay]', '')
        self.assertNotIn('Magma', page.text('.key'))
        page.press('Reveal the fog')
        self.assertIn('Magma', page.text('.key'))
        self.assertNotEqual(self.pixels(page), end)
        page.press('Reveal the fog')
        self.assertEqual(self.pixels(page), end)
        # what the agent did, with the script as a text
        self.assertIn('I will look at the colony', page.text('.activity'))
        self.assertIn('window.hit', page.text('.activity'))
        page.run('[...document.querySelectorAll(".activity .line")].filter(b => b.innerText.includes("run_script")).pop().click()')
        page.until('[...document.querySelectorAll(".activity pre")].some(p => p.innerText.includes("onerror"))')
        page.press('Agent View')
        page.until('document.querySelector(".agent .grid").innerText.length > 20')
        page.press('Colony View')
        # charts and numbers
        page.until('document.querySelectorAll(".chart svg .series").length === 3')
        self.key(page, '.plot', 'End')
        whole = f'{night.result["tokens"]["total"]:,}'
        self.assertIn(whole, page.text('.plot .tip'))
        self.assertIn(whole, page.text('.compared'))
        self.shot(page, 'replay-one')
        page.write('#theme', 'dark')
        self.assertEqual(page.run('getComputedStyle(document.body).backgroundColor'), 'rgb(20, 24, 27)')
        self.shot(page, 'replay-one-dark')
        self.quiet(page)

    def test_only_what_was_revealed(self):
        key, _ = self.add('One')
        seen = []
        for sight in 'revealed', 'whole':
            page = self.opened(key, sight=sight)
            page.until('document.querySelector(".viewer .map").dataset.picture && document.querySelector(".legend li")')
            self.assertEqual('Reveal the fog' in page.text('.tools'), sight == 'whole')
            self.assertEqual('only what the player could see' in page.text('.note'), sight == 'revealed')
            seen.append((self.pixels(page), page.text('.key')))
            self.quiet(page)
            page.close()
        self.assertEqual(*seen, 'both look the same with the fog')

    def test_several(self):
        one, night = self.add('One')
        two = nights.register(self.data, short(self.folder(), model='other-model'), 'Two')
        page = self.opened(one, two)
        self.assertEqual(page.text('h1'), 'Compare Runs')
        self.assertIn('Different settings: model.', page.text('main'))
        self.assertEqual(page.run('[...document.querySelectorAll(".compared tbody tr")].slice(0, 2).map(r => r.innerText.replace(/\\s+/g, " ").trim())'), ['Outcome Success Failure', 'Reason for the end Barracks completed The agent surrendered'])
        page.press('Performance')
        page.until('[...document.querySelectorAll(".chart svg")].map(s => s.querySelectorAll(".series").length).join() === "2,2,2"')
        self.shot(page, 'replay-performance')

        # one time line for both. The second one has ended at 45 s.
        page.press('Replay')
        page.until('[...document.querySelectorAll(".one")].every(o => o.dataset.picture)')
        self.assertEqual(self.captions(page), ['Captured at 0 s · Turn 1, after the decisions'] * 2)
        self.slide(page, 44)
        self.assertEqual(self.captions(page), ['Captured at 0 s · Turn 1, after the decisions'] * 2, 'the latest one before the moment, with its own time')
        self.slide(page, 100)
        page.until('document.querySelectorAll(".one header p")[1].innerText.includes("45 s")')
        self.assertEqual(self.captions(page), ['Captured at 60 s · Turn 2, after the decisions', 'Captured at 45 s · Ended at 45 s'])
        time.sleep(.3)
        self.shot(page, 'replay-together')
        before = self.pixels(page), self.pixels(page, 1)
        page.write('.together select', 'temperature')
        self.assertTrue(all(a != b for a, b in zip(before, (self.pixels(page), self.pixels(page, 1)))), 'one choice for both')
        page.write('.timeline select', '300')
        page.press('Play')
        page.until(f'document.querySelector(".timeline strong").innerText === "{night.clock:g} s of {night.clock:g} s" && [...document.querySelectorAll(".timeline button")].some(b => b.innerText === "Play")')
        self.assertEqual(self.captions(page), [f'Captured at {night.clock:g} s · Ended at {night.clock:g} s', 'Captured at 45 s · Ended at 45 s'])
        page.run('document.querySelector("#nav [data-n=\\"1\\"]").click()')
        page.until('document.querySelector("h1").innerText === "Two" && document.querySelector(".viewer .map").dataset.picture')
        self.quiet(page)


@unittest.skipUnless(browser.EDGE, 'Edge is not installed')
class PagesTest(Shown):
    """The pages of the dashboard"""

    def setUp(self):
        super().setUp()
        self.one, _ = self.add('First try')
        self.night = short(self.folder(), agent='claude', model='opus', effort='high')
        self.two = nights.register(self.data, self.night, 'Second try', custom=True, prompt='Something else')
        self.three, bare = self.add('Third try', began=1700000000.0)              # without pictures and tokens
        for f in (bare.folder / 'snapshots').iterdir():
            f.unlink()
        (bare.folder / 'result.json').write_text(json.dumps(dict(bare.result, tokens=None, missing=['no tokens were reported'])))
        s = service.Service(self.desk())
        threading.Thread(target=s.serve_forever, daemon=True).start()
        self.addCleanup(s.server_close)
        self.addCleanup(s.shutdown)
        self.page = browser.Page(f'http://127.0.0.1:{s.server_port}/open?key={s.key}', 1500, 1000)
        self.addCleanup(self.page.close)

    def names(self):
        return self.page.run('[...document.querySelectorAll(".all tbody tr td:nth-child(2) a")].map(a => a.innerText)')

    def listed(self, n=3):
        self.page.press('History')
        self.page.until(f'document.querySelectorAll(".all tbody tr").length === {n}')

    def test_history(self):
        page = self.page
        self.listed()
        self.assertEqual(self.names()[-1], 'Third try', 'the newest first')
        self.assertRegex(page.text(), r'All attempts take [\d.]+ (kB|MB)\. [\d.]+ [GM]B are free')
        page.press('Attempt', '.all thead')
        self.assertEqual(self.names(), ['First try', 'Second try', 'Third try'])
        page.press('Attempt', '.all thead')
        self.assertEqual(self.names(), ['Third try', 'Second try', 'First try'])
        self.assertEqual(page.run('document.querySelector("th[aria-sort]").getAttribute("aria-sort")'), 'descending')
        page.write('input[type=search]', 'surrendered claude')
        self.assertEqual(self.names(), ['Second try'])
        page.write('input[type=search]', '')
        page.write('.filters select', 'Success')
        self.assertEqual(self.names(), ['Third try', 'First try'])
        page.write('.filters select', '')
        self.assertTrue(page.run('[...document.querySelectorAll(".chosen button")].every(b => b.disabled)'))
        page.run(f'document.querySelector("tr[data-id=\\"{self.two}\\"] input").click()')
        self.shot(page, 'history')

        # a file from the page
        folder = self.room / 'downloads'
        folder.mkdir()
        page.ask('Browser.setDownloadBehavior', behavior='allow', downloadPath=str(folder))
        page.press('Export')
        self.assertTrue(page.run('document.querySelectorAll("dialog fieldset")[1].hidden'))
        page.run('document.querySelector("dialog input[value=replay]").click()')
        self.assertIn('can see all of the terrain in it', page.text('dialog'))
        self.assertTrue(page.run('document.querySelector("dialog input[value=whole]").checked'))
        self.shot(page, 'export')
        page.run('document.querySelector("dialog input[value=revealed]").click()')
        page.press('Export', 'dialog')
        end = time.monotonic() + 30
        while not list(folder.glob('*.html')) and time.monotonic() < end:
            time.sleep(.1)
        got, = folder.glob('*-revealed.html')
        self.assertNotIn(nights.HIDDEN, json.dumps(unpacked(got.read_text(encoding='utf-8'))))
        page.until('!document.querySelector("dialog")')

        # delete, and duplicate
        press = f'[...document.querySelectorAll("tr[data-id=\\"{self.two}\\"] button")].find(b => b.innerText === "Delete").click()'
        page.run(press)
        page.press('Keep it')
        page.run(press)
        self.assertTrue(self.night.folder.exists())
        page.press('Delete the attempt')
        page.until('document.querySelectorAll(".all tbody tr").length === 2')
        self.assertFalse(self.night.folder.exists())
        page.run(f'document.querySelector("tr[data-id=\\"{self.one}\\"] a.button").click()')
        page.until('document.querySelector("h1").innerText === "New benchmark" && document.querySelector("textarea")')
        self.assertEqual(page.said, [])

    def test_compare(self):
        page = self.page
        self.listed()
        for key in self.one, self.two:
            page.run(f'document.querySelector("tr[data-id=\\"{key}\\"] input").click()')
        page.press('Compare')
        page.until('document.querySelector(".compared")')
        self.assertIn('Different settings: agent, model, reasoning effort, prompt.', page.text('.note'))
        self.assertEqual(page.run('[...document.querySelectorAll(".differs th")].map(t => t.firstChild.textContent)'), ['Agent', 'Model', 'Reasoning effort', 'Prompt'])
        self.shot(page, 'compare')
        page.press('Performance')
        page.until('document.querySelectorAll(".chart svg").length === 3')
        page.press('Replay')
        page.until('[...document.querySelectorAll(".one")].every(o => o.dataset.picture)')
        self.slide(page, 100)
        page.until('document.body.innerText.includes("Captured at 60 s")')
        self.assertIn('Ended at 45 s', page.text())

        # What is not there says so.
        page.run(f'location.hash = "#/compare/{self.one}+{self.three}"')
        page.until('document.querySelector(".compared") && document.querySelector(".compared").innerText.includes("Third try")')
        self.assertRegex(page.run('[...document.querySelectorAll(".compared tbody tr")].find(r => r.innerText.startsWith("Tokens")).innerText.replace(/\\s+/g, " ")'), r'Tokens [\d,]+ Unavailable')
        page.press('Performance')
        self.assertIn('Unavailable for B · Third try.', page.text('.charts'))
        page.press('Replay')
        page.until('document.body.innerText.includes("No picture at or before 0 s")')
        self.assertIn('No picture is available', page.text())
        self.assertEqual(page.said, [])


if __name__ == '__main__':
    unittest.main()
