import json, math, os, subprocess, sys, tempfile, threading, time, tomllib, unittest, urllib.request, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TMP = Path(tempfile.mkdtemp(prefix='beysim_test_'))
os.environ['BEYSIM_HOME'] = str(TMP / 'home')
os.environ.setdefault('BEYSIM_CACHE', str(Path.home() / '.beysim' / 'cache'))
sys.path.insert(0, str(ROOT))

import numpy as np
import trimesh
import library as L
import engine as E
import api
import catalog
import designs


def solo(cfg, folder='.', time=4.0, **launch):
    return E.simulate(dict(beys=[dict(cfg=cfg, folder=str(folder), launch=dict(dict(rpm=6000), **launch))], time=time, quality='fast'))


def simple(**over):
    cfg = dict(name='T', spin='right', parts=dict(
        tip=dict(template='tip', params=dict(shape='sharp'), material='pom'),
        wheel=dict(template='wheel', params=dict(style='smooth', r_out=20, height=6), material='steel')))
    for k, v in over.items():
        cfg[k] = v
    return cfg


class Templates(unittest.TestCase):
    def test_every_template_is_a_closed_solid(self):
        cases = [('tip', dict(shape=s)) for s in L.TIP_SHAPES] + [('wheel', dict(style=s)) for s in ('smooth', 'smash', 'upper', 'bumps')]
        cases += [('blades', dict(shape=s, slope=15, twist=10)) for s in ('box', 'wedge', 'round', 'spike')]
        cases += [('track', dict(wing_r=18)), ('ring', dict(wings=4)), ('face', {}), ('core', {}), ('disc', dict(r_in=3)), ('disc', {}), ('revolve', {}), ('tip_profile', {})]
        for name, p in cases:
            m = L.make(name, p)
            self.assertTrue(m.is_watertight, f'{name} {p}')
            self.assertGreater(m.volume, 0, f'{name} {p}')

    def test_every_preset_loads(self):
        for k, cfg in L.PRESETS.items():
            b = E.load_bey(cfg, '.')
            self.assertGreater(E.stats(b)['M'], 20, k)


class Loading(unittest.TestCase):
    def test_units_are_detected_and_y_up_is_rotated(self):
        d = TMP / 'units'
        d.mkdir(exist_ok=True)
        m = trimesh.creation.cylinder(0.02, 0.006)
        m.apply_translation([0, 0, .003])
        m.export(d / 'wheel_m.stl')
        cfg = dict(name='u', parts=dict(w=dict(file='wheel_m.stl', material='steel')))
        b = E.load_bey(cfg, d)
        self.assertAlmostEqual(E.stats(b)['R'], 20, delta=.2)
        my = m.copy(); my.apply_transform(trimesh.transformations.rotation_matrix(-math.pi / 2, [1, 0, 0])); my.export(d / 'wheel_y.stl')
        b = E.load_bey(dict(name='u', up='y', parts=dict(w=dict(file='wheel_y.stl', material='steel'))), d)
        self.assertAlmostEqual(E.stats(b)['R'], 20, delta=.2)
        self.assertAlmostEqual(E.stats(b)['H'], 6, delta=.2)

    def test_mass_override_fits_density(self):
        b = E.load_bey(simple(parts=dict(simple()['parts'], wheel=dict(simple()['parts']['wheel'], mass=33.3))), '.')
        E.stats(b)
        self.assertAlmostEqual([p for p in b['parts'] if p['name'] == 'wheel'][0]['m'], 33.3, places=3)

    def test_stack_attach_offset(self):
        cfg = simple(parts=dict(simple()['parts'], ring=dict(template='ring', material='pc'), extra=dict(template='disc', params=dict(r_out=5, height=1), attach='wheel', offset=[0, 0, 2])))
        b = E.load_bey(cfg, '.')
        z = {p['name']: p['mesh'].bounds[:, 2] for p in b['parts']}
        self.assertAlmostEqual(z['tip'][0], 0, places=6)
        self.assertAlmostEqual(z['wheel'][0], z['tip'][1], places=4)
        self.assertAlmostEqual(z['ring'][0], z['wheel'][1], places=4)
        self.assertAlmostEqual(z['extra'][0], z['wheel'][0] + 2, places=4)
        cfg['stack'] = ['tip', 'ring', 'wheel']
        b = E.load_bey(cfg, '.')
        z = {p['name']: p['mesh'].bounds[:, 2] for p in b['parts']}
        self.assertLess(z['ring'][0], z['wheel'][0])

    def test_modes_apply_and_bad_mode_errors(self):
        cfg = simple(modes={'flat': dict(tip=dict(params=dict(shape='flat')))})
        a = E.load_bey(dict(cfg, mode='flat'), '.')
        tip = [p for p in a['parts'] if p['name'] == 'tip'][0]
        self.assertEqual(tip['spec']['params']['shape'], 'flat')
        with self.assertRaises(ValueError):
            E.load_bey(dict(cfg, mode='nope'), '.')

    def test_lowest_part_becomes_tip(self):
        cfg = dict(name='x', parts=dict(a=dict(template='disc', params=dict(r_out=3, height=2)), b=dict(template='disc', params=dict(r_out=15, height=3), offset=[0, 0, 2])))
        b = E.load_bey(cfg, '.')
        self.assertEqual([p['name'] for p in b['parts'] if p['role'] == 'tip'], ['a'])

    def test_toml_round_trip_for_presets_and_catalog(self):
        cfgs = list(L.PRESETS.values()) + [catalog.bey_cfg(b['id']) for b in catalog.list_beys()[::9]]
        for cfg in cfgs:
            back = tomllib.loads(E.to_toml(cfg))
            self.assertEqual(json.loads(json.dumps(back)), json.loads(json.dumps({k: v for k, v in cfg.items() if v is not None})), cfg['name'])


class Checks(unittest.TestCase):
    def test_rules_pass_and_fail(self):
        b = E.load_bey(simple(), '.')
        self.assertTrue(E.check(b, 'open', dfm_on=False)['ok'])
        c = E.check(b, dict(max_mass=10, max_diameter=30), dfm_on=False)
        self.assertFalse(c['ok'])
        self.assertEqual(sum(not r['ok'] for r in c['rules'] if not r.get('advice')), 2)

    def test_imbalance_is_advice_only(self):
        b = E.load_bey(simple(parts=dict(simple()['parts'], lump=dict(template='disc', params=dict(r_out=2, height=2), material='tungsten', offset=[10, 0, 4]))), '.')
        c = E.check(b, 'open', dfm_on=False)
        self.assertTrue(c['ok'])
        self.assertTrue(any(not r['ok'] and r.get('advice') for r in c['rules']))
        self.assertGreater(c['imbalance_gmm'], 1)

    def test_deployed_parts_count_toward_diameter(self):
        cfg = simple(parts=dict(simple()['parts'], blade=dict(template='blades', params=dict(count=1, r=18, length=3), material='steel', attach='wheel',
                                                                joint=dict(type='slide', axis=[1, 0, 0], throw=5), action='toggle', channel=2)))
        s = E.stats(E.load_bey(cfg, '.'))
        self.assertGreater(s['R'], 25.5)

    def test_printability_catches_problems(self):
        d = TMP / 'dfm'
        d.mkdir(exist_ok=True)
        good = L.make('disc', dict(r_out=10, height=3))
        open_mesh = good.copy(); open_mesh.update_faces(np.arange(len(open_mesh.faces)) > 2); open_mesh.export(d / 'open.stl')
        shell = trimesh.creation.icosphere(2, .8); shell.apply_translation([0, 0, 1.5]); shell.invert()
        trimesh.util.concatenate([good, shell]).export(d / 'void.stl')
        L.make('disc', dict(r_in=9.8, r_out=10, height=3)).export(d / 'thin.stl')
        cfg = dict(name='d', rules='open', parts={n: dict(file=f'{n}.stl', material='steel') for n in ('open', 'void', 'thin')})
        cfg['parts']['open']['offset'] = [0, 0, 10]
        c = E.check(E.load_bey(cfg, d))
        msgs = {p['name']: ' '.join(x['msg'] for x in p['dfm'] if x['level'] == 'error') for p in c['parts']}
        self.assertIn('not watertight', msgs['open'])
        self.assertIn('void', msgs['void'])
        self.assertIn('Thinnest wall', msgs['thin'])
        self.assertFalse(c['ok'])


class Physics(unittest.TestCase):
    def test_spin_decays_and_never_grows(self):
        r = solo(simple(), time=6)
        rpm = r['series']['rpm'][0]
        self.assertLess(rpm[-1], rpm[1])
        self.assertLessEqual(max(rpm[5:]), rpm[1] * 1.01)
        self.assertGreater(rpm[-1], 3000)

    def test_left_and_right_spin(self):
        for spin in ('left', 'right'):
            M, D, xml, s, info = E.setup([E.load_bey(simple(spin=spin), '.')], [dict(rpm=6000)], None, 'fast', 0)
            self.assertEqual(math.copysign(1, D.qvel[5]), 1 if spin == 'left' else -1)

    def test_jump_height_matches_ballistics(self):
        cfg = simple()
        cfg['parts']['tip'].update(channel=3, action='impulse', impulse=0.03)
        cfg['moves'] = {'jump': [[0, 3]]}
        b = E.load_bey(cfg, '.')
        m = E.stats(b)['M'] / 1e3
        r = E.simulate(dict(beys=[dict(cfg=cfg, folder='.', launch=dict(rpm=6000, radius=0, moves='jump@1.0', style='defense'))], time=2, quality='fast'))
        z = np.array(r['series']['z'][0]); t = np.array(r['series']['t'])
        rise = z[(t > 1.0) & (t < 1.8)].max() - z[(t > .8) & (t < 1.0)].mean()
        expect = (0.03 / m) ** 2 / (2 * 9.81) * 1000
        self.assertAlmostEqual(rise, expect, delta=expect * .15)
        self.assertEqual(len(r['moves']), 1)

    def test_rpm_trigger_fires_once(self):
        cfg = simple(spinout_rpm=200)
        cfg['parts']['flat'] = dict(template='disc', params=dict(r_in=4, r_out=6, height=1), material='pom', role='tip', attach='tip', offset=[0, 0, 1.0],
                                    joint=dict(type='slide', axis=[0, 0, 1], throw=-.8), action='toggle', trigger=dict(below_rpm=5800))
        r = solo(cfg, time=8, rpm=6000)
        self.assertEqual(len([m for m in r['moves'] if m['cause'] == 'trigger']), 1)

    def test_free_part_spins_relative_and_lock_holds(self):
        cfg = simple()
        cfg['parts']['band'] = dict(template='disc', params=dict(r_in=20, r_out=21, height=3), material='steel', attach='wheel',
                                    joint=dict(type='hinge', axis=[0, 0, 1], damping=1e-8), action='lock', channel=4)
        cfg['moves'] = {'lock': [[0, 4]]}
        b = E.load_bey(cfg, '.')
        M, D, xml, s, info = E.setup([b], [dict(rpm=6000, radius=0)], None, 'fast', 0)
        import mujoco
        j = M.jnt_dofadr[M.joint('B0_band').id]
        D.qvel[j] = 50.0
        mujoco.mj_step(M, D, nstep=2000)
        free_speed = abs(D.qvel[j])
        self.assertGreater(free_speed, 5)
        E.fire(M, D, info[0], 4, 0.2, {}, [])
        mujoco.mj_step(M, D, nstep=2000)
        self.assertLess(abs(D.qvel[j]), 1.0)

    def test_toggle_moves_geometry(self):
        cfg = simple()
        cfg['parts']['blade'] = dict(template='blades', params=dict(count=1, r=10, length=3, height=2), material='steel', attach='wheel',
                                     joint=dict(type='slide', axis=[1, 0, 0], throw=4), action='toggle', channel=2)
        cfg['moves'] = {'out': [[0, 2]]}
        b = E.load_bey(cfg, '.')
        M, D, xml, s, info = E.setup([b], [dict(rpm=6000, radius=0)], None, 'fast', 0)
        g = [i for i in range(M.ngeom) if (M.geom(i).name or '').startswith('B0_blade_')][0]
        x0 = M.geom_pos[g][0]
        ramps = {}
        E.fire(M, D, info[0], 2, 0.0, ramps, [])
        for k in ramps:
            t0, a, bb, p, gs, I = ramps[k]
            E.apply_ramp(M, p, gs, bb)
        self.assertAlmostEqual(M.geom_pos[g][0] - x0, .004, places=5)

    def test_ring_out_through_pockets_and_topple(self):
        st = dict(preset='attack', pockets=6, pocket_width=60)
        r = E.simulate(dict(beys=[dict(cfg=simple(), folder='.', launch=dict(rpm=6000, radius=150, angle=0, speed=3.0, aim=0))], stadium=st, time=3, quality='fast'))
        self.assertEqual(r['finish'], 'ring-out')
        r = solo(simple(), time=3, tilt=70)
        self.assertEqual(r['finish'], 'toppled')

    def test_battle_royale_finishes_with_placings(self):
        beys = [dict(cfg=L.PRESETS[k], folder='.', launch=dict(rpm=6500)) for k in ('stock-attack', 'stock-defense', 'stock-stamina')]
        r = E.simulate(dict(beys=beys, time=40, quality='fast', seed=3))
        self.assertEqual(len(r['beys']), 3)
        self.assertIn(r['finish'], ('ring-out', 'spin-out', 'toppled', 'time (judged on spin)', 'draw'))
        if r['winner'] is not None:
            self.assertEqual(r['placing'][0], r['winner'])
            self.assertEqual(sorted(r['placing']), [0, 1, 2])

    def test_mirror_launch_symmetry(self):
        cfg = simple()
        beys = [dict(cfg=cfg, folder='.', launch=dict(rpm=6000, style='defense')), dict(cfg=cfg, folder='.', launch=dict(rpm=6000, style='defense'))]
        r = E.simulate(dict(beys=beys, time=3, quality='fast'))
        a, b = r['series']['rpm'][0][-1], r['series']['rpm'][1][-1]
        self.assertAlmostEqual(a, b, delta=max(a, b) * .05)

    def test_off_center_tip_contact(self):
        cfg = simple()
        cfg['parts']['tip']['offset'] = [1.5, 0, 0]
        b = E.load_bey(cfg, '.')
        tip = [p for p in b['parts'] if p['role'] == 'tip'][0]
        tc = E.tip_contact(tip, .5, 2.3, 1.0)
        self.assertAlmostEqual(tc['xy'][0], 1.5, delta=.2)


class Catalog(unittest.TestCase):
    def test_every_stock_bey_builds_with_every_mode(self):
        beys = catalog.list_beys()
        self.assertGreaterEqual(len(beys), 270)
        for b in beys:
            cfg = catalog.bey_cfg(b['id'])
            E.load_bey(cfg, '.')
            for mode in cfg.get('modes', {}):
                E.load_bey(dict(cfg, mode=mode), '.')

    def test_published_weights_are_used(self):
        cfg = catalog.bey_cfg('storm-pegasus-105rf-bb-28')
        self.assertEqual(cfg['parts']['wheel']['mass'], 30.4)
        b = E.load_bey(cfg, '.')
        self.assertAlmostEqual(E.stats(b)['M'], sum(p['mass'] for p in cfg['parts'].values()), places=3)

    def test_parts_catalog_covers_all_kinds(self):
        kinds = {p['kind'] for p in catalog.parts_catalog()}
        self.assertEqual(kinds, {'tip', 'track', 'wheel', 'ring'})


class Workspace(unittest.TestCase):
    def test_create_edit_swap_export_delete(self):
        b = api.create_bey('Test Bey', preset='stock-attack')
        bid = b['id']
        cfg = b['cfg']; cfg['parts']['wheel']['params']['blades'] = 4
        api.save_bey(bid, cfg)
        self.assertEqual(api.get_bey(bid)['cfg']['parts']['wheel']['params']['blades'], 4)
        bad = json.loads(json.dumps(cfg)); bad['parts']['wheel']['material'] = 'unobtainium'
        with self.assertRaises(ValueError):
            api.save_bey(bid, bad)
        api.swap_part(bid, 'track', 'C145')
        self.assertIn('claw_1', api.get_bey(bid)['cfg']['parts'])
        api.swap_part(bid, 'track', '105')
        self.assertNotIn('claw_1', api.get_bey(bid)['cfg']['parts'])
        out = api.export(bid, TMP / 'export')
        self.assertTrue((TMP / 'export' / 'REPORT.md').exists())
        z = zipfile.ZipFile(__import__('io').BytesIO(api.export_zip(bid)))
        self.assertIn('wheel.stl', z.namelist())
        api.delete_bey(bid)
        with self.assertRaises(KeyError):
            api.get_bey(bid)

    def test_path_escape_is_refused(self):
        with self.assertRaises(KeyError):
            api.folder('../../etc')

    def test_catalog_bey_and_combos(self):
        b = api.create_from_catalog('storm-pegasus-105rf-bb-28')
        r = api.combos(dict(bey=b['id'], alternatives=dict(tip=[dict(catalog='RF'), dict(catalog='S')]), n=1, time=5, quality='fast'))
        self.assertEqual(len(r['rows']), 2)
        self.assertTrue(all('stamina_time' in x for x in r['rows']))

    def test_calibration_fits_and_saves(self):
        r = api.calibrate(dict(measurements=[dict(bey='stock-attack', rpm=7000, seconds=6)], flat_values=[.1, 1.0], n=1, quality='fast'))
        self.assertEqual(r['kinds'], ['flat'])
        self.assertIn(r['calibration']['flat_scale'], (.1, 1.0))
        self.assertEqual(E.calibration()['flat_scale'], r['calibration']['flat_scale'])
        self.assertEqual(api.reset_calibration()['flat_scale'], E.CAL_DEFAULT['flat_scale'])

    def test_battle_summary_and_sweep(self):
        r = api.battle(dict(beys=[dict(id='stock-attack', rpm=7000), dict(id='stock-defense', rpm=6000)], n=2, time=5, quality='fast', replays=1))
        s = r['summary']
        self.assertEqual(s['battles'], 2)
        self.assertEqual(sum(b['wins'] for b in s['beys']) + s['draws'], 2)
        self.assertIn('replay', r['results'][0])
        w = api.sweep(dict(base=dict(beys=['stock-attack', 'stock-defense'], n=1, time=3, quality='fast'), path='beys.0.rpm', values=[5000, 8000]))
        self.assertEqual([row['value'] for row in w['rows']], [5000, 8000])


class Importing(unittest.TestCase):
    def test_laid_out_parts_are_centered_and_stacked(self):
        d = TMP / 'imp'
        d.mkdir(exist_ok=True)
        a = L.make('wheel', dict(style='smooth')); a.apply_translation([40, 0, 0])
        t = L.make('tip', dict(shape='flat')); t.apply_translation([-30, 10, 0])
        trimesh.util.concatenate([a, t]).export(d / 'plate.stl')
        with zipfile.ZipFile(d / 'parts.zip', 'w') as z:
            z.write(d / 'plate.stl', 'nested/plate.stl')
        cfg, info = designs.import_files([d / 'parts.zip'], d / 'out', name='Plate')
        self.assertTrue(info['laid_out'])
        self.assertEqual(len(cfg['parts']), 2)
        b = E.load_bey(cfg, d / 'out')
        for p in b['parts']:
            self.assertLess(np.hypot(*p['mesh'].center_mass[:2]), .2)

    def test_parse_url(self):
        self.assertEqual(designs.parse_url('https://www.printables.com/model/77930-silverbee')[0], 'printables')
        self.assertEqual(designs.parse_url('https://x.com/a/b.stl')[0], 'file')
        self.assertEqual(designs.parse_url('https://www.thingiverse.com/thing:1')[0], 'thingiverse')
        with self.assertRaises(ValueError):
            designs.fetch('https://www.thingiverse.com/thing:1')


class Interfaces(unittest.TestCase):
    def run_cli(self, *args, input=None):
        return subprocess.run([sys.executable, str(ROOT / 'beysim.py'), *args], input=input, capture_output=True, text=True, env=os.environ, timeout=600)

    def test_cli_json(self):
        r = self.run_cli('--json', 'list')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(any(b['id'] == 'azrael' for b in json.loads(r.stdout)))
        r = self.run_cli('--json', 'check', 'azrael')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(json.loads(r.stdout)['ok'])
        r = self.run_cli('--json', 'catalog', 'storm pegasus')
        self.assertTrue(any('storm-pegasus' in b['id'] for b in json.loads(r.stdout)))
        r = self.run_cli('check', 'no-such-bey')
        self.assertNotEqual(r.returncode, 0)

    def test_mcp_protocol(self):
        msgs = [dict(jsonrpc='2.0', id=1, method='initialize', params=dict(protocolVersion='2025-06-18', capabilities={}, clientInfo=dict(name='t', version='1'))),
                dict(jsonrpc='2.0', method='notifications/initialized'),
                dict(jsonrpc='2.0', id=2, method='tools/list'),
                dict(jsonrpc='2.0', id=3, method='tools/call', params=dict(name='check_bey', arguments=dict(bey='azrael'))),
                dict(jsonrpc='2.0', id=4, method='tools/call', params=dict(name='run_stamina', arguments=dict(beys=['stock-stamina'], n=1, time=3, quality='fast'))),
                dict(jsonrpc='2.0', id=5, method='tools/call', params=dict(name='nope', arguments={})),
                dict(jsonrpc='2.0', id=6, method='bogus')]
        r = self.run_cli('mcp', input='\n'.join(json.dumps(m) for m in msgs) + '\n')
        out = [json.loads(l) for l in r.stdout.splitlines() if l.strip()]
        by = {o['id']: o for o in out}
        self.assertEqual(set(by), {1, 2, 3, 4, 5, 6})
        self.assertEqual(by[1]['result']['serverInfo']['name'], 'beysim')
        self.assertGreaterEqual(len(by[2]['result']['tools']), 20)
        self.assertTrue(json.loads(by[3]['result']['content'][0]['text'])['ok'])
        self.assertEqual(json.loads(by[4]['result']['content'][0]['text'])['state'], 'done')
        self.assertTrue(by[5]['result']['isError'])
        self.assertIn('error', by[6])

    def test_http_server_guards_and_routes(self):
        import server
        srv = server.make(18790)
        port = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        base = f'http://127.0.0.1:{port}'

        def get(path, token=True, host=None):
            req = urllib.request.Request(base + path)
            if token:
                req.add_header('X-Token', server.TOKEN)
            if host:
                req.add_header('Host', host)
            try:
                with urllib.request.urlopen(req) as r:
                    return r.status, r.read()
            except urllib.error.HTTPError as e:
                return e.code, e.read()
        self.assertEqual(get('/api/beys', token=False)[0], 401)
        self.assertEqual(get('/api/beys', host='evil.example')[0], 403)
        code, body = get('/')
        self.assertEqual(code, 200)
        self.assertIn(server.TOKEN.encode(), body)
        self.assertEqual(get('/api/beys')[0], 200)
        code, glb = get('/api/beys/azrael/model.glb')
        self.assertEqual(code, 200)
        self.assertEqual(glb[:4], b'glTF')
        self.assertEqual(get('/api/beys/..%2F..%2Fetc')[0], 404)
        self.assertEqual(get('/../../etc/passwd')[0], 200)
        self.assertNotIn(b'root:', get('/../../etc/passwd')[1])
        srv.shutdown()


class Pro(unittest.TestCase):
    def test_variables_and_expressions(self):
        cfg = simple(variables=dict(R=19, H='=R/5'))
        cfg['parts']['wheel']['params'] = dict(style='smooth', r_out='=R + 1', height='=max(H, 2) * cos(0)')
        cfg['spinout_rpm'] = '=sqrt(250000)'
        b = E.load_bey(cfg, '.')
        w = next(p for p in b['parts'] if p['name'] == 'wheel')
        self.assertAlmostEqual(np.hypot(*w['mesh'].vertices[:, :2].T).max(), 20, delta=.05)
        self.assertAlmostEqual(np.ptp(w['mesh'].vertices[:, 2]), 3.8, delta=.01)
        self.assertEqual(b['cfg']['spinout_rpm'], 500)
        self.assertEqual(cfg['parts']['wheel']['params']['r_out'], '=R + 1')
        self.assertAlmostEqual(E.safe_eval('sin(30) + tan(45) + abs(-2) + round(2.4) + pi', {}), 5.5 + math.pi)
        for bad in ('Q + 1', '__import__("os")', 'open("x")', 'R.real', '[1, 2]', '"a"', 'max(R, key=R)', 'R if R else 1'):
            with self.assertRaises(ValueError, msg=bad):
                E.safe_eval(bad, dict(R=1.0))
        with self.assertRaises(ValueError):
            E.load_bey(simple(variables=dict(R='=nope * 2')), '.')

    def test_mass_table_matches_stats(self):
        b = E.load_bey(L.PRESETS['stock-stamina'], '.')
        t, s = E.mass_table(b), E.stats(b)
        self.assertEqual(len(t['parts']), len(b['parts']))
        self.assertAlmostEqual(sum(p['mass'] for p in t['parts']), t['total']['mass'], delta=.01)
        self.assertAlmostEqual(t['total']['mass'], s['M'], delta=.001)
        for p in t['parts']:
            self.assertAlmostEqual(p['mass'], p['volume'] * p['density'] / 1000, delta=.01)
            self.assertEqual(len(p['inertia']), 3)
        ev, ax = np.array(t['total']['principal']), np.array(t['total']['axes'])
        self.assertTrue(np.all(np.diff(ev) >= 0))
        np.testing.assert_allclose(ax @ ax.T, np.eye(3), atol=1e-3)
        np.testing.assert_allclose(t['total']['gyration'], np.sqrt(ev / s['M']), atol=.01)
        self.assertEqual(t['total']['wobble_rpm'], round(s['wout'] * 60 / 2 / math.pi))
        self.assertEqual(api.properties('stock-stamina')['total']['mass'], t['total']['mass'])

    def test_sector_hulls_are_tight_and_fast(self):
        old = E.CACHE
        E.CACHE = TMP / 'hulls'
        try:
            meshes = [L.make(n) for n in L.TEMPLATES] + [L.make('wheel', dict(style=s)) for s in ('smash', 'upper', 'bumps')]
            for m in meshes:
                t0 = time.time()
                hs = E.hulls(m)
                dt = time.time() - t0
                vol = sum(trimesh.convex.convex_hull(h).volume for h in hs)
                self.assertLess(dt, 2.0)
                self.assertLess(vol, 1.3 * abs(m.volume))
                self.assertGreater(vol, .98 * abs(m.volume))
            self.assertTrue(all(f.name.startswith('s2') for f in E.CACHE.iterdir()))
        finally:
            E.CACHE = old

    def test_collision_scene(self):
        b = E.load_bey(simple(), '.')
        sc = E.collision_scene(b)
        names = set(sc.geometry)
        self.assertIn('tip__contact', names)
        self.assertIn('wheel__hulls', names)
        sph = sc.geometry['tip__contact']
        self.assertLess(sph.bounds[0][2], .1)
        self.assertEqual(api.collision_glb('stock-stamina')[:4], b'glTF')

    def test_profile_round_trip_and_shift(self):
        f = api.folder('stock-stamina')
        b = E.load_bey(f)
        for p in b['parts']:
            pr = api.part_profile('stock-stamina', p['name'])
            self.assertGreater(len(pr['points']), 2)
            self.assertTrue(all(r >= 0 for r, _ in pr['points']))
            cfg = E.read_cfg(f)
            cfg['parts'][p['name']].update(profile=' '.join(f'{r},{z}' for r, z in pr['points']), profile_base=pr['base'])
            q = next(x for x in E.load_bey(cfg, f)['parts'] if x['name'] == p['name'])
            self.assertAlmostEqual(abs(q['mesh'].volume), abs(p['mesh'].volume), delta=.03 * abs(p['mesh'].volume))
            np.testing.assert_allclose(q['mesh'].bounds[:, 2], p['mesh'].bounds[:, 2], atol=.05)
        with self.assertRaises(KeyError):
            api.part_profile('stock-stamina', 'nope')
        base = E.load_bey(simple(), '.')
        cfg = simple()
        cfg['parts']['wheel']['shift'] = [2, 0, 1]
        moved = E.load_bey(cfg, '.')
        bw = {p['name']: p['mesh'].bounds for p in base['parts']}
        mw = {p['name']: p['mesh'].bounds for p in moved['parts']}
        np.testing.assert_allclose(mw['wheel'] - bw['wheel'], [[2, 0, 1], [2, 0, 1]], atol=1e-6)
        np.testing.assert_allclose(mw['tip'], bw['tip'], atol=1e-6)

    def test_new_series_and_impact_fields(self):
        r = solo(simple(), time=1.0)
        for k in ('speed', 'r', 'energy'):
            self.assertEqual(len(r['series'][k][0]), len(r['series']['t']))
        b = E.load_bey(simple(), '.')
        s = E.stats(b)
        w = 6000 * 2 * math.pi / 60
        self.assertAlmostEqual(r['series']['energy'][0][0], .5 * s['Iz'] * 1e-9 * w ** 2, delta=.15 * .5 * s['Iz'] * 1e-9 * w ** 2)
        self.assertTrue(all(e1 <= e0 + 1e-3 for e0, e1 in zip(r['series']['energy'][0][5:], r['series']['energy'][0][6:])))
        self.assertTrue(all(v >= 0 for v in r['series']['speed'][0]))
        beys = [dict(cfg=simple(), folder='.', launch=dict(rpm=6000, speed=1.0, aim=180)) for _ in range(2)]
        r = E.simulate(dict(beys=beys, time=1.0, quality='fast', seed=1))
        self.assertGreater(len(r['impacts']), 0)
        for im in r['impacts']:
            self.assertEqual(len(im['pos']), 3)
            self.assertAlmostEqual(np.linalg.norm(im['normal']), 1, delta=.01)
            self.assertLess(math.hypot(*im['pos'][:2]), 250)
            self.assertGreaterEqual(im.get('t_peak', im['t']), im['t'])

    def test_time_limit_placing_by_spin_ratio(self):
        cfgs = [simple(), simple(), simple()]
        cfgs[1]['parts']['wheel']['params'] = dict(style='smooth', r_out=18, height=5)
        cfgs[2]['parts']['wheel']['params'] = dict(style='smooth', r_out=22, height=7)
        beys = [dict(cfg=c, folder='.', launch=dict(rpm=rpm, style='defense')) for c, rpm in zip(cfgs, (5000, 7000, 6000))]
        r = E.simulate(dict(beys=beys, time=1.0, quality='fast', seed=2))
        alive = [i for i in range(3) if i not in {e['bey'] for e in r['eliminations']}]
        self.assertGreaterEqual(len(alive), 2)
        self.assertEqual(r['placing'][0], r['winner'])
        wout = [E.stats(E.load_bey(c, '.'))['wout'] * 60 / 2 / math.pi for c in cfgs]
        ratios = [r['final_rpm'][i] / wout[i] for i in r['placing'][:len(alive)]]
        self.assertEqual(ratios, sorted(ratios, reverse=True))

    def test_text_io_is_utf8(self):
        d = TMP / 'utf8'
        cfg = simple(name='Pégase ドラン ⚡')
        E.save_cfg(d, cfg)
        self.assertEqual(E.read_cfg(d)['name'], 'Pégase ドラン ⚡')
        for f in ROOT.glob('*.py'):
            for line in f.read_text(encoding='utf-8').splitlines():
                if '.read_text(' in line or '.write_text(' in line:
                    self.assertIn("encoding='utf-8'", line, f.name)

    def test_http_and_mcp_routes(self):
        import server
        srv = server.make(18791)
        port = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, daemon=True).start()

        def get(path):
            req = urllib.request.Request(f'http://127.0.0.1:{port}{path}', headers={'X-Token': server.TOKEN})
            try:
                with urllib.request.urlopen(req) as r:
                    return r.status, r.read()
            except urllib.error.HTTPError as e:
                with e:
                    return e.code, e.read()
        try:
            code, body = get('/api/beys/stock-stamina/properties')
            self.assertEqual(code, 200)
            self.assertGreater(json.loads(body)['total']['mass'], 0)
            code, body = get('/api/beys/stock-stamina/collision.glb')
            self.assertEqual(code, 200)
            self.assertEqual(body[:4], b'glTF')
            code, body = get('/api/beys/stock-stamina/profile/wheel')
            self.assertEqual(code, 200)
            self.assertEqual(set(json.loads(body)), {'points', 'base'})
            self.assertEqual(get('/api/beys/stock-stamina/profile/nope')[0], 404)
        finally:
            srv.shutdown()
        msgs = [dict(jsonrpc='2.0', id=1, method='initialize', params=dict(protocolVersion='2025-06-18', capabilities={}, clientInfo=dict(name='t', version='1'))),
                dict(jsonrpc='2.0', id=2, method='tools/call', params=dict(name='bey_properties', arguments=dict(bey='stock-stamina')))]
        r = subprocess.run([sys.executable, str(ROOT / 'beysim.py'), 'mcp'], input='\n'.join(json.dumps(m) for m in msgs) + '\n', capture_output=True, text=True, env=os.environ, timeout=300)
        by = {o['id']: o for o in (json.loads(l) for l in r.stdout.splitlines() if l.strip())}
        res = by[2]['result']
        self.assertFalse(res.get('isError'), res)
        self.assertIn('principal', json.loads(res['content'][0]['text'])['total'])


class Optimizer(unittest.TestCase):
    def test_knob_paths_resolve(self):
        import optimize as O
        cfg = simple(variables=dict(R=18, H='=R / 3'))
        cfg['parts']['wheel']['params'].update(r_out='=R', height='=H')
        self.assertEqual(O.get_value(cfg, 'variables.R'), 18)
        self.assertIsNone(O.get_value(cfg, 'parts.tip.mass'))
        O.set_value(cfg, 'variables.R', 21)
        self.assertAlmostEqual(E.check(E.load_bey(cfg), dfm_on=False)['diameter'], 42, delta=.5)
        with self.assertRaises(KeyError):
            O.get_value(cfg, 'parts.nope.mass')
        self.assertEqual(O.snap(dict(min=1, max=2, step=.25), .6), 1.5)
        self.assertEqual(O.snap(dict(min=1, max=9, integer=True), .51), 5)

    def test_optimize_job_ranks_rejects_and_saves(self):
        cfg = simple(variables=dict(R=18))
        cfg['parts']['wheel']['params']['r_out'] = '=R'
        bid = api.create_bey('Opt Base')['id']
        api.save_bey(bid, cfg)
        p = dict(bey=bid, knobs=['variables.R=15:24', dict(path='parts.tip.mass', min=.5, max=2, step=.5)], goal='stamina',
                 budget=3, n=1, time=3, quality='fast', limits=dict(max_diameter=40), save_as='Opt Best')
        j = api.wait(api.start_job('optimize', p)['id'], 600)
        self.assertEqual(j['state'], 'done', j.get('error'))
        r = j['result']
        self.assertLessEqual(r['evaluated'], 3)
        self.assertEqual(r['sims'], r['evaluated'])
        self.assertGreater(r['rejected'], 0)
        scored = [x for x in r['rows'] if x['score'] is not None]
        self.assertEqual(len(scored), r['evaluated'])
        self.assertEqual([x['score'] for x in scored], sorted((x['score'] for x in scored), reverse=True))
        for x in r['rows']:
            self.assertEqual(x['legal'], x['diameter'] <= 40)
            self.assertEqual('stamina_time' in x, x['legal'])
        best = [h['best'] for h in r['history']]
        self.assertEqual(best, sorted(best))
        self.assertEqual(r['best']['score'], best[-1])
        self.assertEqual(set(r['sensitivity']), {'variables.R', 'parts.tip.mass'})
        saved = api.get_bey(r['saved'])['cfg']
        self.assertEqual(saved['variables']['R'], r['best']['knobs']['variables.R'])
        self.assertEqual(saved['name'], 'Opt Best')


def bladed(mat):
    return dict(name='Bladed', parts=dict(tip=dict(template='tip', material='pom'), wheel=dict(template='wheel', params=dict(style='smooth', r_out=18), material='steel'),
                                          blades=dict(template='blades', params=dict(count=3, r=17.9, length=3, width=2, height=2), material=mat, attach='wheel')))


def lopsided():
    lump = lambda off: dict(template='disc', params=dict(r_out=1.5, height=1), material='steel', offset=off)
    return dict(name='Lopsided', parts=dict(tip=dict(template='tip', material='pom'), wheel=dict(template='wheel', params=dict(style='smooth', r_out=20, height=6), material='steel'),
                                            lump=lump([12, 3, 9]), lump2=lump([-5, 8, 5])))


class Engineering(unittest.TestCase):
    def test_thin_pla_blade_fails_and_maraging_passes(self):
        import analysis as A
        pla = {p['name']: p for p in A.durability(E.load_bey(bladed('pla'), '.'))['parts']}
        mar = {p['name']: p for p in A.durability(E.load_bey(bladed('maraging'), '.'))['parts']}
        self.assertEqual(pla['blades']['verdict'], 'fail')
        self.assertEqual(pla['blades']['governs'], 'bending')
        self.assertIn('PLA yields at 50 MPa', pla['blades']['msg'])
        self.assertEqual(mar['blades']['verdict'], 'ok')
        self.assertAlmostEqual(pla['blades']['root_width'], 2, delta=.3)
        self.assertAlmostEqual(pla['blades']['lever'], 3, delta=.3)
        hi = {p['name']: p for p in A.durability(E.load_bey(bladed('pla'), '.'), 120)['parts']}
        self.assertAlmostEqual(hi['blades']['bending_mpa'], 2 * pla['blades']['bending_mpa'], delta=1)
        self.assertAlmostEqual(hi['blades']['contact_mpa'], math.sqrt(2) * pla['blades']['contact_mpa'], delta=1)

    def test_durability_uses_battle_hits_and_joins_check(self):
        bid = api.create_bey('Dura')['id']
        api.save_bey(bid, bladed('pla'))
        job = dict(results=[dict(beys=['Bladed', 'X'], impacts=[dict(a=0, b=1, peak=20.0), dict(a=1, b=0, peak=90.0)]), dict(beys=['Bladed', 'X'], impacts=[])])
        d = api.durability(bid, job=job)
        self.assertEqual(d['force'], 90.0)
        self.assertEqual([b['peak'] for b in d['battles']], [90.0, 0])
        self.assertEqual(d['battles'][0]['verdict'], 'fail')
        self.assertEqual(api.durability(bid, force=10)['force'], 10)
        with self.assertRaises(ValueError):
            api.durability(bid, job=dict(results=[dict(beys=['A', 'B'], impacts=[])]))
        c = api.check('stock-attack')
        for k in ('ok', 'rules', 'parts', 'mass', 'diameter', 'wobble_rpm', 'imbalance_gmm', 'axis_tilt', 'report'):
            self.assertIn(k, c)
        self.assertIn(c['durability']['verdict'], ('ok', 'warn', 'fail'))
        self.assertIn('## Durability', c['report'])
        self.assertIn('wheel', [p['name'] for p in c['durability']['parts']])

    def test_counterweights_cancel_imbalance(self):
        bid = api.create_bey('Lopsided')['id']
        api.save_bey(bid, lopsided())
        before = api.check(bid)
        sug = api.balance(bid)
        self.assertGreater(sug['imbalance_gmm'], .5)
        kinds = {(s['kind'], s['planes']) for s in sug['suggestions']}
        self.assertTrue({('add', 1), ('add', 2), ('drill', 1)} <= kinds)
        two = next(s for s in sug['suggestions'] if s['kind'] == 'add' and s['planes'] == 2)
        self.assertLess(two['residual']['imbalance_gmm'], .01)
        self.assertLess(two['residual']['axis_tilt'], .005)
        drill = next(s for s in sug['suggestions'] if s['kind'] == 'drill')
        self.assertIn('mm hole', drill['msg'])
        with self.assertRaises(ValueError):
            api.apply_balance(bid, drill['index'])
        r = api.apply_balance(bid, two['index'])
        after = api.check(bid)
        self.assertEqual(len(r['parts']), 2)
        self.assertLess(after['imbalance_gmm'], .1 * before['imbalance_gmm'])
        self.assertLess(after['axis_tilt'], .1 * before['axis_tilt'])
        self.assertAlmostEqual(after['mass'] - before['mass'], sum(i['mass_g'] for i in two['items']), delta=.01)
        self.assertEqual(api.balance(bid)['suggestions'], [])
        self.assertEqual(api.versions(bid)[0]['note'], 'before balancing')

    def test_versions_snapshot_restore_diff(self):
        bid = api.create_bey('Versioned')['id']
        cfg0 = api.get_bey(bid)['cfg']
        api.save_bey(bid, cfg0)
        api.save_bey(bid, cfg0)
        self.assertEqual(len(api.versions(bid)), 1)
        cfg1 = json.loads(json.dumps(cfg0))
        cfg1['parts']['wheel']['material'] = 'tungsten'
        cfg1['parts']['wheel']['params']['r_out'] = 21
        cfg1['parts']['ring'] = dict(template='ring', material='pc')
        api.save_bey(bid, cfg1)
        vs = api.versions(bid)
        self.assertEqual(len(vs), 1)
        v = api.snapshot(bid, 'tungsten wheel')
        self.assertEqual(v['note'], 'tungsten wheel')
        self.assertEqual(len(api.versions(bid)), 2)
        d = api.diff_versions(bid, vs[0]['id'], v['id'])
        ch = {c['path']: c for c in d['changes']}
        self.assertEqual(ch['parts.wheel.material'], dict(path='parts.wheel.material', kind='changed', old='steel', new='tungsten'))
        self.assertEqual(ch['parts.wheel.params.r_out']['kind'], 'added')
        self.assertEqual(ch['parts.ring.template']['new'], 'ring')
        self.assertGreater(d['stats']['mass']['delta'], 10)
        self.assertAlmostEqual(d['stats']['diameter']['delta'], 4, delta=.1)
        self.assertEqual(api.diff_versions(bid, v['id'])['changes'], [])
        self.assertEqual(api.version(bid, vs[0]['id'])['cfg'], cfg0)
        r = api.restore_version(bid, vs[0]['id'])
        self.assertEqual(r['restored'], vs[0]['id'])
        self.assertEqual(api.get_bey(bid)['cfg'], cfg0)
        self.assertEqual(api.version(bid, api.versions(bid)[0]['id'])['cfg'], cfg1)
        with self.assertRaises(KeyError):
            api.version(bid, '../bey')
        old = api.VMAX
        try:
            api.VMAX = 3
            for k in range(5):
                api.save_bey(bid, dict(cfg0, spinout_rpm=500 + k))
            self.assertEqual(len(api.versions(bid)), 3)
        finally:
            api.VMAX = old
        self.assertFalse((api.folder(api.create_bey('Copy', copy_from=bid)['id']) / '.versions').exists())

    def test_compare_orders_metrics(self):
        heavy = api.create_bey('Heavy', copy_from='stock-attack')['id']
        cfg = api.get_bey(heavy)['cfg']
        cfg['parts']['wheel']['mass'] = 45
        api.save_bey(heavy, cfg)
        r = api.compare(['stock-attack', heavy, 'stock-stamina'])
        m = {x['key']: x for x in r['metrics']}
        self.assertEqual(m['mass']['winner'], heavy)
        self.assertEqual(m['wobble_rpm']['winner'], min(r['beys'], key=lambda b: b['wobble_rpm'])['id'])
        self.assertEqual(m['com_height']['winner'], min(r['beys'], key=lambda b: b['com_height'])['id'])
        self.assertIsNone(m['height']['winner'])
        self.assertEqual([b['id'] for b in r['beys']], ['stock-attack', heavy, 'stock-stamina'])
        self.assertEqual(r['beys'][0]['tip']['type'], 'flat')
        self.assertEqual(r['beys'][2]['tip']['type'], 'point')
        self.assertEqual(r['beys'][0]['materials']['wheel'], 'zinc')
        self.assertEqual(sum(r['wins'].values()), sum(1 for x in r['metrics'] if x['winner']))
        with self.assertRaises(ValueError):
            api.compare('stock-attack')

    def test_routes_mcp_and_cli(self):
        import server
        bid = api.create_bey('Routed')['id']
        api.save_bey(bid, lopsided())
        srv = server.make(18830)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        base = f'http://127.0.0.1:{srv.server_address[1]}'

        def call(path, body=None):
            req = urllib.request.Request(base + path, data=None if body is None else json.dumps(body).encode(), method='GET' if body is None else 'POST')
            req.add_header('X-Token', server.TOKEN)
            try:
                with urllib.request.urlopen(req) as r:
                    return r.status, json.loads(r.read())
            except urllib.error.HTTPError as e:
                return e.code, json.loads(e.read())
        try:
            code, d = call(f'/api/beys/{bid}/durability?force=80')
            self.assertEqual((code, d['force']), (200, 80))
            code, b = call(f'/api/beys/{bid}/balance')
            self.assertEqual(code, 200)
            self.assertTrue(b['suggestions'])
            code, v = call(f'/api/beys/{bid}/versions', dict(note='route note'))
            self.assertEqual((code, v['note']), (200, 'route note'))
            code, a = call(f'/api/beys/{bid}/balance', dict(index=1))
            self.assertEqual(code, 200)
            self.assertLess(a['after']['imbalance_gmm'], .1 * a['before']['imbalance_gmm'])
            code, vs = call(f'/api/beys/{bid}/versions')
            self.assertEqual([x['note'] for x in vs[:1]], ['route note'])
            self.assertEqual(call(f'/api/beys/{bid}/versions/{v["id"]}')[1]['note'], 'route note')
            code, d = call(f'/api/beys/{bid}/diff?a={v["id"]}&b=current')
            self.assertTrue(all(c['kind'] == 'added' and c['path'].startswith('parts.balance_') for c in d['changes']))
            self.assertEqual(call(f'/api/beys/{bid}/versions/nope')[0], 404)
            code, r = call(f'/api/beys/{bid}/versions/{v["id"]}/restore', {})
            self.assertEqual(code, 200)
            self.assertNotIn('balance_1', r['cfg']['parts'])
            code, c = call(f'/api/compare?ids=stock-attack,{bid}')
            self.assertEqual((code, [x['id'] for x in c['beys']]), (200, ['stock-attack', bid]))
            self.assertEqual(call('/api/compare?ids=stock-attack')[0], 400)
        finally:
            srv.shutdown()
            srv.server_close()
        msgs = [dict(jsonrpc='2.0', id=1, method='tools/list'),
                dict(jsonrpc='2.0', id=2, method='tools/call', params=dict(name='compare_beys', arguments=dict(beys=['stock-attack', 'stock-stamina']))),
                dict(jsonrpc='2.0', id=3, method='tools/call', params=dict(name='durability_check', arguments=dict(bey='stock-attack', force=50))),
                dict(jsonrpc='2.0', id=4, method='tools/call', params=dict(name='list_versions', arguments=dict(bey=bid, note='mcp note')))]
        p = subprocess.run([sys.executable, str(ROOT / 'beysim.py'), 'mcp'], input='\n'.join(json.dumps(m) for m in msgs) + '\n', capture_output=True, text=True, env=os.environ, timeout=300)
        by = {o['id']: o for o in (json.loads(l) for l in p.stdout.splitlines() if l.strip())}
        names = {t['name'] for t in by[1]['result']['tools']}
        self.assertTrue({'durability_check', 'balance_bey', 'apply_balance', 'list_versions', 'restore_version', 'diff_versions', 'compare_beys'} <= names)
        self.assertEqual({m['key'] for m in json.loads(by[2]['result']['content'][0]['text'])['metrics']} >= {'mass', 'Iz'}, True)
        self.assertEqual(json.loads(by[3]['result']['content'][0]['text'])['force'], 50)
        self.assertEqual(json.loads(by[4]['result']['content'][0]['text'])[0]['note'], 'mcp note')
        run = lambda *a: subprocess.run([sys.executable, str(ROOT / 'beysim.py'), '--json', *a], capture_output=True, text=True, env=os.environ, timeout=300)
        p = run('balance', bid, '--apply')
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertLess(json.loads(p.stdout)['after']['imbalance_gmm'], .1)
        p = run('versions', bid, 'diff')
        self.assertIn('changes', json.loads(p.stdout))
        p = run('durability', 'stock-attack')
        self.assertEqual(json.loads(p.stdout)['force'], 60)
        p = run('compare', 'stock-attack', 'stock-stamina')
        self.assertEqual(len(json.loads(p.stdout)['beys']), 2)


class Launchers(unittest.TestCase):
    def test_rpm_model(self):
        import launcher as LA
        self.assertGreater(LA.launch_rpm('string_launcher', 9000, 'normal'), LA.launch_rpm('string_launcher', 18000, 'normal'))
        self.assertGreater(LA.launch_rpm('light_launcher_2', 9000, 'strong'), LA.launch_rpm('light_launcher_2', 9000, 'weak'))
        self.assertGreater(LA.launch_rpm('string_launcher', 9000, 70), LA.launch_rpm('light_launcher', 9000, 70))
        self.assertLessEqual(LA.launch_rpm('light_launcher', 100, 500), LA.LAUNCHERS['light_launcher']['max_rpm'])
        heavy, light = (E.stats(E.load_bey(simple(parts=dict(simple()['parts'], wheel=dict(template='wheel', params=dict(style='smooth', r_out=r, height=6), material='steel'))), '.'))['Iz'] for r in (22, 18))
        self.assertGreater(heavy, light)
        self.assertLess(LA.launch_rpm('string_launcher', heavy), LA.launch_rpm('string_launcher', light))

    def test_sampling_seeded_and_consistency(self):
        import launcher as LA
        pro = dict(profile=dict(launcher='string_launcher', technique='bank', consistency=1.0))
        rookie = dict(profile=dict(launcher='string_launcher', technique='bank', consistency=0.0))
        self.assertEqual(LA.resolve(pro, 9000, 3, 0), LA.resolve(pro, 9000, 3, 0))
        self.assertNotEqual(LA.resolve(pro, 9000, 3, 0), LA.resolve(pro, 9000, 4, 0))
        spread = lambda la: np.std([LA.resolve(la, 9000, k, 0)['tilt'] for k in range(60)]) + np.std([LA.resolve(la, 9000, k, 0)['rpm'] for k in range(60)]) / 100
        self.assertGreater(spread(rookie), 2 * spread(pro))
        self.assertEqual(LA.resolve(dict(launcher='light_launcher', rpm=5000), 9000, 0, 0)['rpm'], 5000)
        with self.assertRaises(ValueError):
            LA.resolve(dict(launcher='light_launcher'), 9000, 0, 0, spin='left')
        r = E.simulate(dict(beys=[dict(cfg=simple(), folder='.', launch=dict(launcher='string_launcher', profile=dict(pull='strong')))], time=.2, quality='fast'))
        self.assertGreater(r['series']['rpm'][0][0], 9000)

    def test_robustness_mirror_and_window(self):
        r = api.robustness(dict(bey='stock-attack', opponent='stock-attack', launcher='light_launcher_2', technique='sliding', consistency=.3,
                                n=12, time=4, quality='fast', bins=4), lambda d, t: None)
        self.assertLessEqual(r['ci'][0], r['win_rate']); self.assertLessEqual(r['win_rate'], r['ci'][1])
        self.assertLess(r['ci'][0], .5); self.assertGreater(r['ci'][1], .5)
        self.assertEqual(r['wins'] + r['draws'] + r['losses'], 12)
        w = r['window']
        self.assertEqual((len(w['value']), len(w['value'][0]), len(w['rpm_edges']), len(w['tilt_edges'])), (4, 4, 5, 5))
        self.assertEqual(sum(map(sum, w['count'])), 12)
        self.assertEqual({s['variable'] for s in r['sensitivity']}, {'rpm', 'tilt', 'speed', 'aim'})
        s = api.robustness(dict(bey='stock-attack', launcher='string_launcher', n=4, time=3, quality='fast', bins=2), lambda d, t: None)
        self.assertEqual(s['mode'], 'stamina')
        self.assertLessEqual(s['spin_time']['p5'], s['spin_time']['p95'])
        self.assertIn('string_launcher', api.launchers()['launchers'])
        import mcp_server
        self.assertTrue({'list_launchers', 'run_robustness'} <= {t['name'] for t in mcp_server.tool_list()})
        p = subprocess.run([sys.executable, str(ROOT / 'beysim.py'), '--json', 'launchers'], capture_output=True, text=True, env=os.environ, timeout=120)
        self.assertIn('beylauncher_lr', json.loads(p.stdout)['launchers'])

class Stadiums(unittest.TestCase):
    def track(self, st, t=3, **la):
        r = E.simulate(dict(beys=[dict(cfg=simple(), folder='.', launch=dict(dict(rpm=6000), **la))], stadium=st, time=t, quality='fast'))
        s = r['series']
        return np.array(s['r'][0]), np.array(s['x'][0]), np.array(s['y'][0])

    def test_bowl_pulls_off_center_bey_to_center(self):
        r, _, _ = self.track('classic', t=8, radius=80, angle=0, style='defense')
        self.assertLess(r[-1], 60)

    def test_ridge_geometry_and_ridge_riding(self):
        import stadium as S
        s = E.stadium_env('bb10')
        sec = np.array(S.profile(s, samples=341)['section'])
        bump = sec[:, 1] - S.base_z(s, sec[:, 0] / 1e3) * 1e3
        self.assertAlmostEqual(sec[bump.argmax(), 0], 125, delta=1)
        self.assertAlmostEqual(bump.max(), 2.5, delta=.05)
        elev, Lh, top, z0 = S.heightfield(s)
        i, j = elev.shape[0] // 2, np.argmin(np.abs(np.linspace(-Lh, Lh, elev.shape[0]) - .125))
        self.assertGreater(elev[i, j] * top + z0, S.base_z(s, .125) + .002)
        plain, _, _ = self.track('classic', t=2, radius=140, angle=0, speed=.6, aim=135)
        ridge, _, _ = self.track(dict(preset='classic', ridge=dict(r=125, height=4, width=10)), t=2, radius=140, angle=0, speed=.6, aim=135)
        self.assertGreater((ridge > 120).mean(), .9)
        self.assertLess((plain > 120).mean(), .5)

    def test_tilt_shifts_rest_downhill(self):
        _, x, y = self.track(dict(preset='classic', slope_tilt=dict(deg=3, dir=0)), t=5, radius=0, style='defense')
        self.assertGreater(x[-1], 15)
        self.assertLess(abs(y[-1]), x[-1] / 2)
        _, x, y = self.track(dict(preset='classic', slope_tilt=dict(deg=3, dir=90)), t=5, radius=0, style='defense')
        self.assertGreater(y[-1], 15)

    def test_dimple_keeps_stamina_bey_centered(self):
        free, _, _ = self.track('flat', radius=0, speed=.15, aim=90)
        cup, _, _ = self.track(dict(preset='flat', dimple=dict(r=40, depth=4)), radius=0, speed=.15, aim=90)
        self.assertLess(cup.mean(), free.mean() / 2)
        self.assertLess(cup[-1], 2)

    def test_profile_matching_bowl_reproduces_bowl(self):
        prof = [[r, 30 * (r / 200) ** 2] for r in np.linspace(0, 200, 11)]
        a, _, _ = self.track('classic', radius=100, angle=0, speed=1, aim=90)
        b, _, _ = self.track(dict(preset='classic', shape='profile', profile=prof), radius=100, angle=0, speed=1, aim=90)
        self.assertLess(abs(a.mean() - b.mean()), 6)
        self.assertLess(abs(a.max() - b.max()), 6)

    def test_grip_zones_change_tip_friction(self):
        st = dict(preset='flat', grip_zones=[dict(r0=0, r1=30, grip=3.0)])
        M, D, _, s, info = E.setup([E.load_bey(simple(), '.')], [dict(rpm=6000, radius=0)], st, 'fast', 0)
        import stadium as S
        S.apply_grip(M, D, info, s)
        g, f0 = info[0]['tips'][0]
        self.assertAlmostEqual(M.geom_friction[g, 0], 3 * f0[0], places=6)
        D.qpos[info[0]['q']] = .1
        S.apply_grip(M, D, info, s)
        self.assertAlmostEqual(M.geom_friction[g, 0], f0[0], places=6)

    def test_saved_stadium_by_name_everywhere(self):
        spec = dict(preset='bb10', slope_tilt=dict(deg=1, dir=45), bumps=dict(n=5, r=60, height=1, width=10), dimple=dict(r=20, depth=2))
        self.assertEqual(api.save_stadium('my-arena', spec)['name'], 'my-arena')
        self.assertIn('my-arena', [x['name'] for x in api.list_stadiums() if not x['builtin']])
        p = api.stadium_profile('my-arena', grid=32)
        self.assertEqual(len(p['grid']['z']), 32)
        self.assertEqual({f['type'] for f in p['features']}, {'ridge', 'bumps', 'dimple', 'pockets', 'slope_tilt'})
        self.assertLess(p['section'][0][1], 0)
        r = api.battle(dict(beys=['stock-attack', 'stock-defense'], n=1, time=2, quality='fast', replays=0, stadium='my-arena'))
        self.assertEqual(r['summary']['battles'], 1)
        for bad in (dict(shape='wavy'), dict(shape='profile', profile=[[5, 0], [3, 1]]), dict(ridge=dict(r=1))):
            self.assertRaises(ValueError, api.save_stadium, 'x', bad)
        self.assertRaises(ValueError, api.save_stadium, 'classic', {})
        self.assertRaises(ValueError, E.stadium_env, 'nope')
        for name in L.STADIUMS:
            E.build([], name)
        self.assertTrue(all(L.STADIUMS[k].get('source') for k in ('bb10', 'bb46', 'rip_grind', 'lightning_force')))

    def test_stadium_http_mcp_cli(self):
        import server
        srv = server.make(18791)
        port = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, daemon=True).start()

        def call(path, body=None):
            req = urllib.request.Request(f'http://127.0.0.1:{port}{path}', data=json.dumps(body).encode() if body is not None else None, headers={'X-Token': server.TOKEN, 'Content-Type': 'application/json'})
            with urllib.request.urlopen(req) as r:
                return json.loads(r.read())
        self.assertEqual(call('/api/stadiums', dict(name='http-arena', spec=dict(preset='stamina', ridge=dict(r=100, height=2, width=8))))['name'], 'http-arena')
        self.assertIn('http-arena', [x['name'] for x in call('/api/stadiums')])
        self.assertEqual(call('/api/stadiums/http-arena/profile')['features'][0]['type'], 'ridge')
        self.assertEqual(call('/api/stadium/preview', dict(spec=dict(shape='profile', profile=[[0, 0], [150, 20]]), grid=16))['radius'], 150)
        srv.shutdown()
        srv.server_close()
        msgs = [dict(jsonrpc='2.0', id=1, method='tools/call', params=dict(name='stadium_profile', arguments=dict(stadium='bb10', grid=8)))]
        r = subprocess.run([sys.executable, str(ROOT / 'beysim.py'), 'mcp'], input=json.dumps(msgs[0]) + '\n', capture_output=True, text=True, env=os.environ, timeout=120)
        self.assertEqual(json.loads(json.loads(r.stdout.splitlines()[0])['result']['content'][0]['text'])['radius'], 170)
        r = subprocess.run([sys.executable, str(ROOT / 'beysim.py'), '--json', 'stadium', 'list'], capture_output=True, text=True, env=os.environ, timeout=120)
        self.assertIn('bb10', [x['name'] for x in json.loads(r.stdout)])


PNG_URL = 'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=='


class Reports(unittest.TestCase):
    SECTIONS = ('Parts', 'Mass properties', 'Rules and balance', 'Durability', 'Printability', 'Version history')

    def well_formed(self, doc):
        from html.parser import HTMLParser
        void = {'meta', 'img', 'br', 'input', 'link', 'hr'}
        stack = []

        class P(HTMLParser):
            def handle_starttag(s, tag, attrs):
                if tag not in void:
                    stack.append(tag)

            def handle_startendtag(s, tag, attrs):
                pass

            def handle_endtag(s, tag):
                if tag in void:
                    return
                self.assertEqual(stack.pop(), tag)
        P().feed(doc)
        self.assertEqual(stack, [])
        self.assertTrue(doc.startswith('<!doctype html>'))
        self.assertIsNone(__import__('re').search(r'(src|href)\s*=\s*["\']?\s*(https?:)?//', doc))
        self.assertNotIn('<script', doc)

    def test_report_has_every_section_and_is_self_contained(self):
        api.snapshot('striker', 'report test')
        doc = api.report('striker', dict(images={'Viewport': PNG_URL}))
        self.well_formed(doc)
        for s in self.SECTIONS:
            self.assertIn(f'<h2>{s}</h2>', doc)
        self.assertIn('Striker', doc)
        self.assertIn('CLASS RULES', doc)
        self.assertGreaterEqual(doc.count('<svg'), 1)
        self.assertIn('<polygon', doc)
        self.assertIn(f'src="{PNG_URL}"', doc)
        self.assertIn('report test', doc)
        self.assertIn('@page', doc)
        self.assertNotIn('Battle summary', doc)
        with self.assertRaises(ValueError):
            api.report('striker', dict(images={'x': 'https://example.com/a.png'}))
        with self.assertRaises(ValueError):
            api.report('striker', dict(images={'x': 'data:text/html;base64,PHNjcmlwdD4='}))

    def test_report_includes_finished_jobs(self):
        bt = api.start_job('battle', dict(beys=['striker', 'stock-attack'], n=2, time=3, quality='fast', replays=0))
        rb = api.start_job('robustness', dict(bey='striker', opponent='stock-attack', launcher='light_launcher_2', n=4, time=3, quality='fast', bins=2))
        for j in (bt, rb):
            self.assertEqual(api.wait(j['id'], 600)['state'], 'done', api.JOBS[j['id']].get('error'))
        doc = api.report('striker', dict(jobs=[bt['id'], rb['id']]))
        self.well_formed(doc)
        for s in self.SECTIONS + ('Battle summary', 'Launch robustness'):
            self.assertIn(f'<h2>{s}</h2>', doc)
        self.assertIn('Hardest hits', doc)
        self.assertIn('95% CI', doc)
        self.assertIn('Launch window heatmap', doc)
        self.assertIn('hardest hit across the battles', doc)
        self.assertGreaterEqual(doc.count('<svg'), 3)
        wr = api.JOBS[rb['id']]['result']['win_rate']
        self.assertIn(f'<b>{wr * 100:.1f}%</b> win rate', doc)
        with self.assertRaises(KeyError):
            api.report('striker', dict(jobs=['nope']))
        path = api.report_file('striker', dict(jobs=[bt['id']]))
        self.assertTrue(Path(path).is_file())
        self.assertEqual(Path(path).parent, api.HOME / 'reports')


class Sharing(unittest.TestCase):
    def zip_of(self, files, manifest=True):
        import hashlib, io
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, 'w') as z:
            if manifest:
                z.writestr('manifest.json', json.dumps(dict(format=1, files={k: hashlib.sha256(v).hexdigest() for k, v in files.items()})))
            for k, v in files.items():
                z.writestr(k, v)
        return buf.getvalue()

    def test_round_trip_makes_an_identical_new_bey(self):
        import hashlib, io, share
        api.snapshot('striker', 'share test')
        data = api.pack('striker', PNG_URL)
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            names = set(z.namelist())
            man = json.loads(z.read('manifest.json'))
        self.assertFalse(any('.versions' in n for n in names))
        self.assertEqual(names, {'manifest.json', 'bey.toml', 'thumbnail.png', 'tip.stl', 'hub.stl', 'wheel.stl', 'blades.stl', 'face.stl'})
        self.assertEqual(man['format'], share.FORMAT)
        self.assertEqual(man['name'], 'Striker')
        self.assertGreater(man['summary']['mass'], 50)
        a, b = api.unpack(data), api.unpack(data)
        self.assertNotIn(a['id'], ('striker', b['id']))
        src, dst = api.folder('striker'), api.folder(a['id'])
        self.assertEqual(E.read_cfg(src), E.read_cfg(dst))
        for f in ('tip.stl', 'hub.stl', 'wheel.stl', 'blades.stl', 'face.stl'):
            self.assertEqual(hashlib.sha256((src / f).read_bytes()).hexdigest(), hashlib.sha256((dst / f).read_bytes()).hexdigest())
            self.assertEqual(man['files'][f], hashlib.sha256((dst / f).read_bytes()).hexdigest())
        self.assertFalse((dst / '.versions').exists())
        self.assertAlmostEqual(a['summary']['mass'], api.get_bey('striker')['summary']['mass'])
        p = TMP / 'striker.bey'
        p.write_bytes(data)
        r = api.import_paths([p], 'Shared Striker')
        self.assertTrue(r['import_info']['package'])
        self.assertEqual(r['cfg']['name'], 'Shared Striker')
        self.assertEqual(r['cfg']['parts'], E.read_cfg(src)['parts'])
        out = api.pack_file('stock-attack')
        self.assertEqual(Path(out).suffix, '.bey')
        self.assertEqual(api.unpack(out)['cfg'], api.get_bey('stock-attack')['cfg'])

    def test_malicious_packages_are_rejected(self):
        import share
        toml = (api.folder('striker') / 'bey.toml').read_bytes()
        stl = (api.folder('striker') / 'tip.stl').read_bytes()
        cases = {
            'traversal': dict(files={'bey.toml': toml, '../evil.stl': stl}),
            'nested traversal': dict(files={'bey.toml': toml, 'a/../../evil.stl': stl}),
            'absolute': dict(files={'bey.toml': toml, '/tmp/evil.stl': stl}),
            'windows drive': dict(files={'bey.toml': toml, 'C:/evil.stl': stl}),
            'backslash': dict(files={'bey.toml': toml, '..\\evil.stl': stl}),
            'bad extension': dict(files={'bey.toml': toml, 'run.py': b'print(1)'}),
            'no extension': dict(files={'bey.toml': toml, 'evil': b'x'}),
            'missing manifest': dict(files={'bey.toml': toml}, manifest=False),
            'missing bey.toml': dict(files={'tip.stl': stl}),
            'missing part file': dict(files={'bey.toml': toml}),
        }
        before = set(os.listdir(api.BEYS))
        for label, c in cases.items():
            with self.subTest(label), self.assertRaises(ValueError):
                api.unpack(self.zip_of(c['files'], c.get('manifest', True)))
        import io, hashlib
        good = self.zip_of({'bey.toml': toml, 'tip.stl': stl})
        buf = io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(good)) as zi, zipfile.ZipFile(buf, 'w') as zo:
            for i in zi.infolist():
                zo.writestr(i, zi.read(i) + (b' ' if i.filename == 'tip.stl' else b''))
        with self.assertRaises(ValueError):
            api.unpack(buf.getvalue())
        with self.assertRaises(ValueError):
            api.unpack(b'not a zip at all')
        old = share.MAX_FILE, share.MAX_TOTAL
        share.MAX_FILE, share.MAX_TOTAL = 1000, 4 * 2 ** 20
        try:
            with self.assertRaises(ValueError):
                api.unpack(self.zip_of({'bey.toml': toml, 'tip.stl': b'\0' * 5000}))
            share.MAX_FILE = 8 * 2 ** 20
            bomb = io.BytesIO()
            with zipfile.ZipFile(bomb, 'w', zipfile.ZIP_DEFLATED) as z:
                z.writestr('manifest.json', json.dumps(dict(format=1, files={'bey.toml': hashlib.sha256(toml).hexdigest(), 'big.stl': '0'})))
                z.writestr('bey.toml', toml)
                z.writestr('big.stl', b'\0' * (share.MAX_TOTAL + 1))
            self.assertLess(len(bomb.getvalue()), 64 * 1024)
            with self.assertRaisesRegex(ValueError, 'more than'):
                api.unpack(bomb.getvalue())
        finally:
            share.MAX_FILE, share.MAX_TOTAL = old
        self.assertEqual(set(os.listdir(api.BEYS)), before)
        self.assertFalse(any(n.startswith('_tmp_unpack') for n in os.listdir(api.HOME)))

    def test_http_cli_and_mcp(self):
        import server
        srv = server.make(18850)
        port = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, daemon=True).start()

        def call(method, path, body=None):
            req = urllib.request.Request(f'http://127.0.0.1:{port}{path}', data=body, method=method, headers={'X-Token': server.TOKEN})
            with urllib.request.urlopen(req) as r:
                return r.status, r.headers, r.read()
        try:
            code, h, body = call('POST', '/api/beys/striker/report', json.dumps(dict(images={'Viewport': PNG_URL})).encode())
            self.assertEqual(code, 200)
            self.assertTrue(h['Content-Type'].startswith('text/html'))
            self.assertIn('attachment', h['Content-Disposition'])
            self.assertIn(b'<h2>Mass properties</h2>', body)
            code, h, pkg = call('GET', '/api/beys/striker/pack')
            self.assertEqual(h['Content-Type'], 'application/zip')
            self.assertIn('filename="striker.bey"', h['Content-Disposition'])
            code, h, body = call('POST', '/api/unpack?name=Via%20HTTP', pkg)
            r = json.loads(body)
            self.assertEqual(r['cfg']['name'], 'Via HTTP')
            self.assertTrue(api.folder(r['id']).is_dir())
            with self.assertRaises(urllib.error.HTTPError) as e:
                call('POST', '/api/unpack', b'junk')
            self.assertEqual(e.exception.code, 400)
            e.exception.close()
        finally:
            srv.shutdown()
        run = lambda *a, input=None: subprocess.run([sys.executable, str(ROOT / 'beysim.py'), *a], input=input, capture_output=True, text=True, env=os.environ, timeout=600)
        out = TMP / 'cli.html'
        r = run('report', 'striker', '-o', str(out))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('<h2>Durability</h2>', out.read_text(encoding='utf-8'))
        r = run('--json', 'pack', 'striker', '-o', str(TMP / 'cli.bey'))
        self.assertEqual(r.returncode, 0, r.stderr)
        r = run('--json', 'unpack', str(TMP / 'cli.bey'))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(json.loads(r.stdout)['id'].startswith('striker-'))
        msgs = [dict(jsonrpc='2.0', id=1, method='tools/list'),
                dict(jsonrpc='2.0', id=2, method='tools/call', params=dict(name='design_report', arguments=dict(bey='striker'))),
                dict(jsonrpc='2.0', id=3, method='tools/call', params=dict(name='pack_bey', arguments=dict(bey='striker')))]
        r = run('mcp', input='\n'.join(json.dumps(m) for m in msgs) + '\n')
        by = {o['id']: o for o in map(json.loads, filter(str.strip, r.stdout.splitlines()))}
        self.assertTrue({'design_report', 'pack_bey', 'unpack_bey'} <= {t['name'] for t in by[1]['result']['tools']})
        rep = Path(json.loads(by[2]['result']['content'][0]['text'])['path'])
        self.assertEqual(rep.parent, api.HOME / 'reports')
        self.assertTrue(rep.read_text(encoding='utf-8').startswith('<!doctype html>'))
        pk = json.loads(by[3]['result']['content'][0]['text'])['path']
        msgs = [dict(jsonrpc='2.0', id=4, method='tools/call', params=dict(name='unpack_bey', arguments=dict(path=pk)))]
        r = run('mcp', input=json.dumps(msgs[0]) + '\n')
        self.assertTrue(json.loads(json.loads(r.stdout.splitlines()[0])['result']['content'][0]['text'])['id'].startswith('striker-'))


if __name__ == '__main__':
    unittest.main(verbosity=2)
