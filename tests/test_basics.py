import json, os, subprocess, sys, tempfile, threading, time, unittest, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if 'api' not in sys.modules:
    os.environ['BEYSIM_HOME'] = str(Path(tempfile.mkdtemp(prefix='beysim_basics_')) / 'home')
    os.environ.setdefault('BEYSIM_CACHE', str(Path.home() / '.beysim' / 'cache'))
sys.path.insert(0, str(ROOT / 'src'))

import api
import session
import console


def dead_pid():
    p = subprocess.Popen([sys.executable, '-c', 'pass'])
    p.wait()
    return p.pid


class Recovery(unittest.TestCase):
    def setUp(self):
        api.discard_recovery()

    def test_journal_stale_lock_recover_and_discard(self):
        bid = api.create_bey('Journal Test')['id']
        cfg = api.get_bey(bid, details=False)['cfg']
        cfg['parts']['wheel']['material'] = 'tungsten'
        api.save_bey(bid, cfg)
        last = session.journal_entries(bid)[-1]
        self.assertEqual(last['cfg']['parts']['wheel']['material'], 'tungsten')
        self.assertNotIn(f'journal:{bid}', [x['id'] for x in api.recovery()['items']])

        lost = json.loads(json.dumps(cfg))
        lost['parts']['wheel']['material'] = 'brass'
        time.sleep(.02)
        session.journal(bid, lost)
        api.save_draft('sketch:wheel', dict(points=[[0, 0], [10, 2]]))
        jobs = session.J / 'jobs'
        jobs.mkdir(parents=True, exist_ok=True)
        (jobs / 'deadjob1.json').write_text(json.dumps(dict(id='deadjob1', kind='stamina', pid=dead_pid(), started=time.time(),
                                                            params=dict(beys=[bid], n=1, time=1, quality='fast'))))
        session.LOCK.write_text(json.dumps(dict(pid=dead_pid(), started=time.time() - 100, heartbeat=time.time() - 100)))
        saved = dict(session.STATE)
        session.STATE.update(started=False, crashed=False, previous=None)
        try:
            session.start()
            rec = api.recovery()
            self.assertTrue(rec['crashed'])
            ids = [x['id'] for x in rec['items']]
            self.assertIn(f'journal:{bid}', ids)
            self.assertIn('draft:sketch:wheel', ids)
            self.assertIn('job:deadjob1', ids)
            self.assertEqual(json.loads(session.LOCK.read_text())['pid'], os.getpid())

            r = api.recover([f'journal:{bid}', 'draft:sketch:wheel'])
            self.assertEqual(r['restored'], [bid])
            self.assertEqual(r['drafts']['sketch:wheel']['points'][1], [10, 2])
            self.assertEqual(api.get_bey(bid, details=False)['cfg']['parts']['wheel']['material'], 'brass')
            ids = [x['id'] for x in api.recovery()['items']]
            self.assertNotIn(f'journal:{bid}', ids)
            self.assertNotIn('draft:sketch:wheel', ids)

            r = api.recover(['job:deadjob1'])
            new = r['jobs']['deadjob1']
            self.assertEqual(api.wait(new, 300)['state'], 'done')
            self.assertFalse((jobs / 'deadjob1.json').exists())

            session.journal(bid, dict(cfg, name='Never saved'))
            self.assertIn(f'journal:{bid}', [x['id'] for x in api.recovery()['items']])
            api.discard_recovery()
            rec = api.recovery()
            self.assertEqual(rec['items'], [])
            self.assertFalse(rec['crashed'])
        finally:
            session.stop()
            session.STATE.update(saved)
        self.assertFalse(session.LOCK.exists())

    def test_journal_rotates_at_the_size_pref(self):
        api.set_prefs({'journal.max_mb': 1})
        try:
            big = dict(name='x' * 200_000, parts={})
            for _ in range(6):
                session.journal('rot-test', big)
            self.assertTrue(session._jfile(1).exists())
            self.assertLess(session._jfile().stat().st_size, 600_000)
        finally:
            api.set_prefs({'journal.max_mb': None})


class Prefs(unittest.TestCase):
    def tearDown(self):
        api.reset_prefs()

    def test_schema_validation_and_persistence(self):
        sch = api.prefs_schema()
        keys = {c['key'] for c in sch['prefs']}
        for k in ('units', 'theme', 'menubar', 'autosave.interval', 'journal.max_mb', 'sim.quality', 'sim.time', 'sim.stadium', 'sim.launcher',
                  'viewport.antialias', 'viewport.shadows', 'viewport.pixel_ratio', 'viewport.background', 'viewport.grid', 'nav.preset',
                  'nav.invert_zoom', 'keymap', 'make.tolerance', 'make.process', 'make.material', 'telemetry', 'language', 'jobs.workers', 'welcome'):
            self.assertIn(k, keys)
        for sec in ('General', 'Appearance', 'Viewport', 'Navigation', 'Keyboard', 'Simulation', 'Manufacturing', 'Files & Recovery'):
            self.assertIn(sec, sch['sections'])
        for bad in ({'sim.quality': 'ultra'}, {'sim.time': -5}, {'viewport.antialias': 'yes'}, {'nope': 1}, {'jobs.workers': 1.5},
                    {'keymap': {'run-battle': 'mod+++'}}, {'theme': 3}, {'sim.stadium': ''}):
            with self.assertRaises(ValueError, msg=bad):
                api.set_prefs(bad)
        p = api.set_prefs({'theme': 'light', 'sim.time': 90, 'keymap': {'run-battle': 'Mod+Shift+B'}})
        self.assertEqual((p['theme'], p['sim.time'], p['keymap']), ('light', 90.0, {'run-battle': 'mod+shift+b'}))
        self.assertEqual(json.loads((session.HOME / 'prefs.json').read_text())['theme'], 'light')
        self.assertEqual(api.set_prefs({'theme': None})['theme'], 'dark')

    def test_default_quality_and_workers_reach_jobs(self):
        bid = api.create_bey('Prefs Job')['id']
        api.set_prefs({'sim.quality': 'fast', 'sim.time': 2, 'jobs.workers': 2})
        self.assertIsNone(api._pool)
        self.assertEqual(api.pool()._max_workers, 2)
        j = api.start_job('stamina', dict(beys=[bid], n=1))
        self.assertEqual((j['params']['quality'], j['params']['time'], j['params']['stadium']), ('fast', 2.0, 'classic'))
        r = api.wait(j['id'], 300)
        self.assertEqual(r['state'], 'done')
        self.assertLessEqual(r['result']['rows'][0]['max_time'], 2.01)
        j = api.start_job('stamina', dict(beys=[bid], n=1, quality='normal', time=1))
        self.assertEqual(j['params']['quality'], 'normal')
        api.wait(j['id'], 300)


class Console(unittest.TestCase):
    def test_state_stdout_exceptions_timeout(self):
        sid = 'test-console'
        self.assertEqual(api.console_exec('x = 41', sid).get('result'), None)
        self.assertEqual(api.console_exec('x + 1', sid)['result'], '42')
        r = api.console_exec('print("hi")\nimport sys\nprint("warn", file=sys.stderr)\nx * 2', sid)
        self.assertEqual((r['stdout'], r['stderr'], r['result']), ('hi\n', 'warn\n', '82'))
        r = api.console_exec('def f():\n    return 1 / 0\nf()', sid)
        self.assertEqual(r['exception'], 'ZeroDivisionError')
        self.assertIn('Traceback', r['error'])
        self.assertIn('line 2, in f', r['error'])
        r = api.console_exec('def g(:', sid)
        self.assertEqual(r['exception'], 'SyntaxError')
        t0 = time.time()
        r = api.console_exec('while True:\n    pass', sid, timeout=1)
        self.assertTrue(r['timed_out'])
        self.assertLess(time.time() - t0, 5)
        self.assertEqual(api.console_exec('x', sid)['result'], '41')
        r = api.console_exec('print("y" * 300000)', sid)
        self.assertTrue(r['truncated'])
        self.assertLessEqual(len(r['stdout']), console.OUT_CAP)
        api.console_reset(sid)
        self.assertEqual(api.console_exec('x', sid)['exception'], 'NameError')

    def test_helpers_and_completion(self):
        bid = api.create_bey('Console Bey')['id']
        r = api.console_exec(f'b = bey({bid!r})\nb.name', 'helpers')
        self.assertEqual(r['result'], "'Console Bey'")
        r = api.console_exec(f'b["name"] = "Renamed"\nb.save()\nshow(b)', 'helpers')
        self.assertEqual(r['events'], [dict(type='show', bey=bid)])
        self.assertEqual(api.get_bey(bid, details=False)['cfg']['name'], 'Renamed')
        self.assertIn('np.linspace(', api.console_complete('np.lin', 'helpers')['matches'])
        self.assertTrue({'bey(', 'beys()', 'beysim'} <= set(api.console_complete('be', 'helpers')['matches']))
        self.assertIn('api.list_beys()', api.console_complete('api.list_b', 'helpers')['matches'])

    def test_refuses_off_loopback(self):
        with self.assertRaises(PermissionError):
            api.console_exec('1', 'remote', host='0.0.0.0')
        with self.assertRaises(PermissionError):
            api.console_exec('1', 'remote', host='192.168.1.20')
        self.assertEqual(api.console_exec('1', 'remote', host='127.0.0.1')['result'], '1')
        self.assertEqual(api.console_exec('1', 'remote', host='::1')['result'], '1')
        api.set_prefs({'console.allow_remote': True})
        try:
            self.assertEqual(api.console_exec('2', 'remote', host='0.0.0.0')['result'], '2')
        finally:
            api.set_prefs({'console.allow_remote': None})

    def test_scripts_save_list_run(self):
        api.save_script('hello', 'print("hi from script")\nanswer = 6 * 7\nanswer')
        self.assertIn('hello', [s['name'] for s in api.list_scripts()])
        self.assertEqual(api.get_script('hello.py')['code'].splitlines()[0], 'print("hi from script")')
        r = api.run_script('hello')
        self.assertEqual((r['stdout'], r['result'], r['script']), ('hi from script\n', '42', 'hello'))
        for bad in ('../evil', 'a/b', '.hidden', ''):
            with self.assertRaises(ValueError):
                api.save_script(bad, 'x')
        api.delete_script('hello')
        self.assertNotIn('hello', [s['name'] for s in api.list_scripts()])
        with self.assertRaises(KeyError):
            api.run_script('hello')


class Logs(unittest.TestCase):
    def test_client_errors_log_and_rotate(self):
        h = session._logger().handlers[0]
        old = h.maxBytes
        h.maxBytes = 3000
        try:
            for i in range(60):
                api.log_client_error(dict(message=f'boom {i} ' + 'z' * 150, source='app.js', line=12))
        finally:
            h.maxBytes = old
        logs = sorted(p.name for p in (session.HOME / 'logs').glob('beysim.log*'))
        self.assertIn('beysim.log.1', logs)
        self.assertLessEqual(len(logs), 4)
        lines = api.logs(5)['lines']
        self.assertEqual(len(lines), 5)
        self.assertIn('boom 59', lines[-1])


class Http(unittest.TestCase):
    def test_routes(self):
        import server
        srv = server.make(0)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        base = f'http://127.0.0.1:{srv.server_address[1]}/api/'

        def req(method, path, body=None, token=server.TOKEN):
            r = urllib.request.Request(base + path, method=method, data=json.dumps(body).encode() if body is not None else None,
                                       headers={'X-Token': token, 'Content-Type': 'application/json'})
            try:
                with urllib.request.urlopen(r) as f:
                    return f.status, json.loads(f.read())
            except urllib.error.HTTPError as e:
                with e:
                    return e.code, json.loads(e.read())
        try:
            self.assertEqual(req('POST', 'console/exec', dict(code='1 + 1'), token='nope')[0], 401)
            self.assertEqual(req('POST', 'console/exec', dict(code='1 + 1', session='http'))[1]['result'], '2')
            self.assertIn('np.linspace(', req('POST', 'console/complete', dict(text='np.linsp', session='http'))[1]['matches'])
            self.assertIn('sections', req('GET', 'prefs/schema')[1])
            self.assertEqual(req('PUT', 'prefs', {'units': 'in'})[1]['units'], 'in')
            self.assertEqual(req('PUT', 'prefs', {'units': 'cubits'})[0], 400)
            self.assertEqual(req('POST', 'prefs/reset', {})[1]['units'], 'mm')
            self.assertTrue(req('POST', 'client-error', dict(message='http client boom'))[1]['logged'])
            self.assertTrue(any('http client boom' in x for x in req('GET', 'logs?n=20')[1]['lines']))
            req('PUT', 'drafts/form:battle', dict(data=dict(n=8)))
            self.assertIn('draft:form:battle', [x['id'] for x in req('GET', 'recovery')[1]['items']])
            self.assertEqual(req('POST', 'recovery/recover', dict(items=['draft:form:battle']))[1]['drafts']['form:battle'], dict(n=8))
            self.assertEqual(req('PUT', 'scripts/web', dict(code='print(3)'))[1]['name'], 'web')
            self.assertEqual(req('POST', 'scripts/web/run', {})[1]['stdout'], '3\n')
            self.assertEqual(req('GET', 'scripts/nothere')[0], 404)
            self.assertEqual(req('POST', 'jobs/nothere/rerun', {})[0], 404)
        finally:
            srv.shutdown()
            srv.server_close()


class Cli(unittest.TestCase):
    def test_prefs_recover_logs(self):
        env = dict(os.environ)
        run = lambda *a: subprocess.run([sys.executable, str(ROOT / 'beysim.py'), *a], capture_output=True, text=True, env=env, timeout=120)
        r = run('prefs', 'set', 'sim.quality', 'fast')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('fast', r.stdout)
        self.assertEqual(json.loads(run('--json', 'prefs', 'get', 'sim.quality').stdout), {'sim.quality': 'fast'})
        self.assertNotEqual(run('prefs', 'set', 'sim.quality', 'ultra').returncode, 0)
        run('prefs', 'reset')
        self.assertIn('items', json.loads(run('--json', 'recover').stdout))
        self.assertEqual(run('logs', '-n', '3').returncode, 0)


class HullCache(unittest.TestCase):
    def test_truncated_cache_file_is_rebuilt(self):
        import hashlib, numpy as np, trimesh
        m = trimesh.creation.annulus(5, 19, 6, sections=40)
        key = 's2' + hashlib.sha1(np.ascontiguousarray(m.vertices.round(5)).tobytes() + np.ascontiguousarray(m.faces).tobytes()).hexdigest()[:20]
        api.E.CACHE.mkdir(parents=True, exist_ok=True)
        (api.E.CACHE / f'{key}.npz').write_bytes(b'PK\x03\x04')
        hs = api.E.hulls(m)
        self.assertGreater(len(hs), 1)
        self.assertEqual(len(api.E.hulls(m)), len(hs))


if __name__ == '__main__':
    unittest.main()
