import json, math, os, shutil, subprocess, sys, tempfile, threading, unittest, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TMP = Path(tempfile.mkdtemp(prefix='beysim_cad_'))
os.environ.setdefault('BEYSIM_HOME', str(TMP / 'home'))
sys.path.insert(0, str(ROOT / 'src'))

import trimesh
import engine as E
import cad
import api


def rect_sketch(w='=W', h=10):
    lines = [dict(id=f'l{i}', type='line', p=p) for i, p in enumerate([[[0, 0], [9, 1]], [[9, 1], [10, 6]], [[10, 6], [1, 5]], [[1, 5], [.2, .3]]])]
    cons = [dict(type='coincident', a=f'l{i}.p1', b=f'l{(i + 1) % 4}.p0') for i in range(4)]
    cons += [dict(type='horizontal', a='l0'), dict(type='horizontal', a='l2'), dict(type='vertical', a='l1'), dict(type='vertical', a='l3'),
             dict(type='distance', a='l0', value=w), dict(type='distance', a='l1', value=h), dict(type='coincident', a='l0.p0', b='origin')]
    return dict(entities=lines, constraints=cons)


def circle(r, name='s', offset=0, c=(0, 0)):
    return dict(type='sketch', name=name, offset=offset, entities=[dict(id='c', type='circle', c=list(c), r=r)])


def fillet_cylinder_volume(R, H, r):
    xb = r * (10 - 3 * math.pi) / (3 * (4 - math.pi))
    return math.pi * R * R * H - 2 * math.pi * (1 - math.pi / 4) * r * r * (R - xb)


class Solver(unittest.TestCase):
    def test_rectangle_with_dimensions_is_fully_constrained(self):
        r = api.cad_solve(rect_sketch(), {'W': 20})
        self.assertEqual(r['solve']['dof'], 0)
        self.assertEqual(r['solve']['status'], 'ok')
        self.assertEqual([e['p'] for e in r['entities']], [[[0, 0], [20, 0]], [[20, 0], [20, 10]], [[20, 10], [0, 10]], [[0, 10], [0, 0]]])

    def test_dof_redundant_and_conflicting(self):
        sk = rect_sketch(20)
        sk['constraints'].pop()
        self.assertEqual(cad.solve_sketch(sk)['solve']['dof'], 2)
        sk = rect_sketch(20)
        sk['constraints'].append(dict(type='distance', a='l2', value=20))
        self.assertEqual(cad.solve_sketch(sk)['solve']['status'], 'over')
        sk['constraints'][-1]['value'] = 25
        self.assertEqual(cad.solve_sketch(sk)['solve']['status'], 'inconsistent')

    def test_curves_and_every_constraint_kind(self):
        sk = dict(entities=[dict(id='c1', type='circle', c=[0, 0], r=4), dict(id='c2', type='circle', c=[11, 2], r=2), dict(id='l', type='line', p=[[-6, -6], [15, -5]]),
                            dict(id='a', type='arc', c=[1, 1], r=3, a=[0, 90]), dict(id='p', type='point', p=[3, 7]), dict(id='q', type='point', p=[-2, 6]),
                            dict(id='m', type='line', p=[[0, -1], [.3, 9]], construction=True), dict(id='g', type='polygon', c=[20, 0], r=3, n=6)],
                  constraints=[dict(type='fix', a='c1.c'), dict(type='radius', a='c1', value=5), dict(type='diameter', a='c2', value=6), dict(type='tangent', a='c1', b='c2'),
                               dict(type='tangent', a='l', b='c1'), dict(type='tangent', a='l', b='c2'), dict(type='angle', a='l', b='x_axis', value=-5),
                               dict(type='concentric', a='a', b='c1'), dict(type='equal', a='a', b='c2'), dict(type='point_on', a='p', b='c1'),
                               dict(type='vertical', a='m'), dict(type='coincident', a='m.p0', b='origin'), dict(type='symmetric', a='p', b='q', about='m'),
                               dict(type='parallel', a='g.e0', b='l'), dict(type='distance', a='g.c', b='c2.c', value=8), dict(type='perpendicular', a='m', b='x_axis')])
        s = cad.solve_sketch(sk)
        self.assertLess(s['solve']['residual'], 1e-6)
        e = {x['id']: x for x in s['entities']}
        self.assertAlmostEqual(math.dist(e['c1']['c'], e['c2']['c']), 8, 5)
        self.assertAlmostEqual(math.dist(e['p']['p'], [0, 0]), 5, 5)
        self.assertAlmostEqual(e['p']['p'][0], -e['q']['p'][0], 5)
        self.assertAlmostEqual(e['a']['r'], 3, 5)

    @unittest.skipUnless(shutil.which('node'), 'node not installed')
    def test_js_solver_matches_python(self):
        sk = rect_sketch()
        js = f"import {{ solve }} from '{(ROOT / 'gui' / 'sketch2.js').as_uri()}'; const r = solve({json.dumps(sk)}, {{W: 20}}); console.log(JSON.stringify(r));"
        out = json.loads(subprocess.run(['node', '--input-type=module', '-e', js], capture_output=True, text=True, check=True).stdout)
        py = api.cad_solve(sk, {'W': 20})
        self.assertEqual(out['solve']['dof'], 0)
        self.assertEqual(out['solve']['status'], 'ok')
        for a, b in zip(out['entities'], py['entities']):
            for pa, pb in zip(a['p'], b['p']):
                self.assertAlmostEqual(math.dist(pa, pb), 0, 5)


class Features(unittest.TestCase):
    def test_extrude_fillet_pattern_volume(self):
        R, H, r = 10, 5, 1
        boss = dict(type='sketch', name='b', entities=[dict(id='q', type='rect', p=[[12, -1], [14, 1]])])
        m = cad.build_part(dict(features=[circle(R), dict(type='extrude', sketch='s', distance=H), dict(type='fillet', radius=r, edges='top'),
                                          boss, dict(type='extrude', name='boss', sketch='b', distance=2), dict(type='pattern', of='boss', n=4)]))
        self.assertTrue(m.is_watertight)
        self.assertAlmostEqual(m.volume / (fillet_cylinder_volume(R, H, r) + 4 * 8), 1, delta=.01)

    def test_revolve_cut_hole_shell_mirror(self):
        rv = cad.build_part(dict(features=[dict(type='sketch', name='p', plane='XZ', entities=[dict(id='r', type='rect', p=[[5, 0], [10, 3]])]), dict(type='revolve', sketch='p')]))
        self.assertAlmostEqual(rv.volume / (math.pi * 75 * 3), 1, delta=.01)
        base = [circle(10), dict(type='extrude', sketch='s', distance=5)]
        full = cad.build_part(dict(features=base)).volume
        holed = cad.build_part(dict(features=base + [dict(type='hole', at=[[5, 0], [-5, 0]], d=2)])).volume
        self.assertAlmostEqual((full - holed) / (2 * math.pi * 5), 1, delta=.02)
        shell = cad.build_part(dict(features=base + [dict(type='shell', thickness=1, open='top')]))
        self.assertTrue(shell.is_watertight)
        self.assertAlmostEqual(shell.volume / (full - math.pi * 81 * 4), 1, delta=.03)
        half = [dict(type='sketch', name='h', entities=[dict(id='q', type='rect', p=[[2, -1], [6, 1]])]), dict(type='extrude', name='e', sketch='h', distance=2)]
        self.assertAlmostEqual(cad.build_part(dict(features=half + [dict(type='mirror', of='e', plane='YZ')])).volume, 32, 3)

    def test_cut_slot_into_imported_stl_and_step(self):
        d = TMP / 'slotbey'
        d.mkdir(exist_ok=True)
        wheel = trimesh.creation.cylinder(radius=15, height=6, sections=128)
        wheel.apply_translation([0, 0, 3])
        wheel.export(d / 'wheel.stl')
        (d / 'pin.step').write_bytes(cad.step_bytes([('pin', trimesh.creation.box([4, 4, 20]))]))
        slot = dict(type='sketch', name='k', offset=6, entities=[dict(id='q', type='rect', p=[[-1.5, -20], [1.5, 20]])])
        cfg = dict(name='Slot', units='mm', parts=dict(wheel=dict(file='wheel.stl', material='steel', features=[slot, dict(type='cut', sketch='k', distance=2),
                                                                                                                   dict(type='boolean', op='cut', file='pin.step', shift=[8, 0, 0])])))
        b = E.load_bey(cfg, d)
        v = b['parts'][0]['mesh'].volume
        self.assertAlmostEqual(v / (wheel.volume - 3 * 2 * 30 - 4 * 4 * 6), 1, delta=.005)

    def test_expressions_follow_variables(self):
        def vol(R):
            cfg = dict(name='V', variables=dict(R=R, H='=R / 2'), parts=dict(disc=dict(material='steel', features=[circle('=R'), dict(type='extrude', sketch='s', distance='=H')])))
            return E.load_bey(cfg)['parts'][0]['mesh'].volume
        a, b = vol(10), vol(12)
        self.assertAlmostEqual(b / a, (12 / 10) ** 3, delta=.01)

    def test_errors_land_on_the_failing_feature(self):
        with self.assertRaisesRegex(ValueError, 'feature 2 "extrude2"'):
            cad.build_part(dict(features=[circle(5), dict(type='extrude', sketch='nope', distance=3)]), name='x')


class StepAndFit(unittest.TestCase):
    def test_step_round_trip(self):
        m = cad.build_part(dict(features=[circle(10), dict(type='extrude', sketch='s', distance=5), dict(type='fillet', radius=1, edges='top_bottom'),
                                          dict(type='hole', at=[[5, 0]], d=3)]))
        f = TMP / 'rt.step'
        f.write_bytes(cad.step_bytes([('disc', m), ('cube', trimesh.creation.box([2, 2, 2]))]))
        s = trimesh.load(f)
        self.assertEqual(sorted(s.geometry), ['cube', 'disc'])
        g = s.geometry['disc']
        g.merge_vertices(merge_tex=True, merge_norm=True)
        scale = 1e9 if g.extents.max() < 1 else 1
        self.assertTrue(g.is_watertight)
        self.assertAlmostEqual(g.volume * scale / m.volume, 1, delta=1e-4)

    def test_interference_overlap_and_clearance(self):
        a = trimesh.creation.box([10, 10, 10])
        b = trimesh.creation.box([10, 10, 10]); b.apply_translation([8, 0, 0])
        c = trimesh.creation.box([10, 10, 10]); c.apply_translation([0, 10.1, 0])
        d = trimesh.creation.box([10, 10, 10]); d.apply_translation([0, -10.5, 0])
        r = cad.interference([dict(name='a', mesh=a), dict(name='b', mesh=b), dict(name='c', mesh=c), dict(name='d', mesh=d)], .15)
        rows = {(x['a'], x['b']): x for x in r['pairs']}
        self.assertEqual(rows['a', 'b']['status'], 'overlap')
        self.assertAlmostEqual(rows['a', 'b']['overlap_volume'], 200, 2)
        self.assertEqual(rows['a', 'b']['location'], [4.0, 0.0, 0.0])
        self.assertEqual(rows['a', 'c']['status'], 'tight')
        self.assertAlmostEqual(rows['a', 'c']['clearance'], .1, 3)
        self.assertEqual(rows['a', 'd']['status'], 'ok')
        self.assertAlmostEqual(rows['a', 'd']['clearance'], .5, 3)
        self.assertFalse(r['ok'])
        self.assertEqual(rows['b', 'c']['status'], 'tight')
        self.assertEqual(r['flagged'], 3)


class Wiring(unittest.TestCase):
    def test_api_http_cli(self):
        bid = api.create_bey('Cad Probe')['id']
        cfg = api.get_bey(bid, False)['cfg']
        cfg['parts']['wheel']['features'] = [dict(type='sketch', name='k', plane='XY', offset=0, entities=[dict(id='q', type='rect', p=[[-1, -40], [1, 40]])]),
                                             dict(type='cut', sketch='k', through=True)]
        api.save_bey(bid, cfg)
        r = api.cad_build(bid, 'wheel', rollback=1)
        self.assertEqual([x['ok'] for x in r['features']], [True])
        bad = api.cad_build(bid, 'wheel', features=cfg['parts']['wheel']['features'] + [dict(type='fillet', radius=-1)])
        self.assertFalse(bad['features'][-1]['ok'])
        self.assertIn('positive radius', bad['features'][-1]['error'])
        self.assertTrue(bad['mesh']['faces'])
        out = api.export_step(bid, out=str(TMP / 'probe.step'))
        self.assertIn('wheel', out['parts'])
        self.assertTrue(Path(out['path']).read_bytes().startswith(b'ISO-10303-21'))
        self.assertIn('pairs', api.interference(bid))
        import server
        srv = server.make(18911)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            port = srv.server_address[1]
            def req(path, body=None):
                q = urllib.request.Request(f'http://127.0.0.1:{port}{path}', data=json.dumps(body).encode() if body is not None else None,
                                           headers={'X-Token': server.TOKEN, 'Content-Type': 'application/json'})
                with urllib.request.urlopen(q) as h:
                    return h.read()
            self.assertEqual(json.loads(req('/api/cad/solve', dict(sketch=rect_sketch(20))))['solve']['dof'], 0)
            self.assertTrue(json.loads(req(f'/api/beys/{bid}/cad', dict(part='wheel')))['features'][1]['ok'])
            self.assertTrue(req(f'/api/beys/{bid}/model.step?part=wheel').startswith(b'ISO-10303-21'))
            self.assertIn('pairs', json.loads(req(f'/api/beys/{bid}/interference?tolerance=0.2')))
        finally:
            srv.shutdown()
            srv.server_close()
        cli = subprocess.run([sys.executable, str(ROOT / 'beysim.py'), '--json', 'step', bid, '-o', str(TMP / 'cli.step')], capture_output=True, text=True, env=dict(os.environ))
        self.assertEqual(cli.returncode, 0, cli.stderr)
        self.assertTrue((TMP / 'cli.step').exists())
        cli = subprocess.run([sys.executable, str(ROOT / 'beysim.py'), '--json', 'interference', bid], capture_output=True, text=True, env=dict(os.environ))
        self.assertEqual(cli.returncode, 0, cli.stderr)
        self.assertIn('pairs', json.loads(cli.stdout))


if __name__ == '__main__':
    unittest.main()
