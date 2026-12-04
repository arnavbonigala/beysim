import io, json, math, os, sys, tempfile, unittest, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault('BEYSIM_HOME', tempfile.mkdtemp(prefix='beysim_mfg_'))
sys.path.insert(0, str(ROOT / 'src'))

import numpy as np
import trimesh
import engine as E
import fea
import library as L
import manufacture as MF


def corner_stress(r, case):
    n = len(r['corner'])
    return r['nodes'][:n], r['stress'][case]['node'][:n]


class FEA(unittest.TestCase):
    def test_cantilever_bending_stress_matches_beam_theory(self):
        Lb, b, h, F = 20.0, 3.0, 3.0, 10.0
        m = trimesh.creation.box([Lb, b, h])
        m.apply_translation([Lb / 2, 0, 0])
        r = fea.solve(m, 200, fix=lambda P: P[:, 0] < 1e-6, forces=[([Lb, 0, 0], [0, 0, -F], 1.0)], quality='normal')
        X, s = corner_stress(r, 'hit')
        top = (np.abs(X[:, 0] - Lb / 2) < 1.5) & (X[:, 2] > h / 2 - 1e-6)
        self.assertAlmostEqual(s[top, 0].mean() / (6 * F * (Lb / 2) / (b * h * h)), 1, delta=.1)
        tip = r['u']['hit'][r['nodes'][:, 0] > Lb - 1e-6, 2].mean()
        self.assertAlmostEqual(tip / (-F * Lb ** 3 / (3 * 200e3 * b * h ** 3 / 12)), 1, delta=.1)

    def test_spinning_ring_hoop_stress_matches_analytic(self):
        ri, ro, rpm, rho, nu = 17.0, 20.0, 30000, 7.8, .3
        r = fea.solve(trimesh.creation.annulus(ri, ro, 2.0, sections=96), 200, nu, density=rho, rpm=rpm, fix='free', quality='normal')
        X, s = corner_stress(r, 'spin')
        th, rr = np.arctan2(X[:, 1], X[:, 0]), np.hypot(X[:, 0], X[:, 1])
        hoop = s[:, 0] * np.sin(th) ** 2 + s[:, 1] * np.cos(th) ** 2 - 2 * s[:, 5] * np.sin(th) * np.cos(th)
        w, a, c = rpm * 2 * math.pi / 60, ri / 1e3, ro / 1e3
        exact = (3 + nu) / 4 * rho * 1e3 * w * w * (c * c + (1 - nu) / (3 + nu) * a * a) / 1e6
        self.assertAlmostEqual(hoop[rr < ri + .05].mean() / exact, 1, delta=.15)

    def test_safety_factor_falls_as_the_hit_grows(self):
        ring = trimesh.creation.annulus(4, 15, 4, sections=48)
        ring.apply_translation([0, 0, 2])
        p = dict(name='ring', mesh=ring, mat=dict(L.MATERIALS['steel'], name='steel'), role='wheel')
        hit = lambda F: dict(point=[15, 0, 2], dir=[-1, 0, 0], force=F)
        lo, hi = fea.part(p, (), 6500, hit(50), 'fast'), fea.part(p, (), 6500, hit(500), 'fast')
        self.assertGreater(hi['max_mpa'], 5 * lo['max_mpa'])
        self.assertLess(hi['safety_factor'], lo['safety_factor'])
        self.assertEqual(len(hi['surface']['stress']) * 3, len(hi['surface']['vertices']))
        self.assertTrue(hi['fatigue']['source'])

    def test_fatigue_life_shrinks_with_stress(self):
        m = dict(L.MATERIALS['aluminum'], name='aluminum')
        a, b = (fea.fatigue_row('aluminum', m, 0, [s] * 20, 275)['life_battles'] for s in (200, 300))
        self.assertGreater(a, b)
        self.assertTrue(fea.fatigue_row('steel', dict(L.MATERIALS['steel'], name='steel'), 0, [100] * 20, 450)['infinite'])


class Manufacture(unittest.TestCase):
    def plate_with_boss(self):
        boss = trimesh.creation.cylinder(5, 8)
        boss.apply_translation([0, 0, 5.5])
        return trimesh.boolean.union([trimesh.creation.box([30, 30, 3]), boss], engine='manifold')

    def test_orientation_puts_the_flat_face_down(self):
        for proc in ('lpbf', 'fdm', 'binder_jet'):
            best = MF.orient(self.plate_with_boss(), proc)[0]
            self.assertLess(best['down'][2], -.99, proc)
            self.assertEqual(best['support_mm3'], 0, proc)
            R = np.array(best['rotation'])
            self.assertTrue(np.allclose(R @ np.array(best['down']), [0, 0, -1], atol=1e-6))

    def test_supports_only_under_overhangs(self):
        self.assertEqual(MF.supports(trimesh.creation.box([10, 10, 10]).apply_translation([0, 0, 5]), 45)[1], 0)
        self.assertEqual(MF.supports(self.plate_with_boss().apply_translation([0, 0, 1.5]), 45)[1], 0)
        t = trimesh.boolean.union([trimesh.creation.box([4, 4, 10]), trimesh.creation.box([20, 20, 2]).apply_translation([0, 0, 6])], engine='manifold')
        t.apply_translation([0, 0, 5])
        mesh, vol = MF.supports(t, 45)
        self.assertGreater(vol, .7 * (400 - 16) * 10)
        self.assertGreater(len(mesh.faces), 0)
        self.assertEqual(MF.supports(t, None)[1], 0)

    def test_shrink_compensation_undoes_the_shrink(self):
        m = self.plate_with_boss()
        for name, P in MF.PROCESSES.items():
            c = MF.compensate(m, name)
            back = c.vertices * np.array([1 - P['xy'], 1 - P['xy'], 1 - P['z']])
            self.assertTrue(np.allclose(back, m.vertices, atol=1e-9), name)
        bj = MF.PROCESSES['binder_jet']
        self.assertTrue(.15 <= bj['xy'] < bj['z'] <= .22)

    def test_machining_allowance_adds_bore_and_face_stock(self):
        ring = trimesh.creation.annulus(4, 20, 5, sections=64)
        stock, ops = MF.allowance(ring, None, .3)
        r0, r1 = np.hypot(*ring.vertices[:, :2].T).min(), np.hypot(*stock.vertices[:, :2].T).min()
        self.assertAlmostEqual(r0 - r1, .3, places=6)
        self.assertAlmostEqual(np.ptp(stock.vertices[:, 2]) - np.ptp(ring.vertices[:, 2]), .6, places=6)
        self.assertGreater(stock.volume, ring.volume)
        ream = next(o for o in ops if o['op'] == 'ream')
        self.assertAlmostEqual(ream['dia_mm'], 8, places=3)
        self.assertEqual({o['op'] for o in ops}, {'ream', 'face'})

    def test_plan_and_pack_for_a_preset(self):
        b = E.load_bey(L.PRESETS['stock-attack'], '.')
        plans = [MF.part_plan(p, 'binder_jet') for p in b['parts']]
        wheel = next(p for p in plans if p['name'] == 'wheel')
        self.assertTrue(wheel['printed'])
        self.assertAlmostEqual(wheel['shrink']['scale_z'], 1.25)
        self.assertGreater(wheel['volume_printed_mm3'], wheel['volume_finished_mm3'] * 1.7)
        self.assertIn('ream', [o['op'] for o in wheel['machining']])
        z = zipfile.ZipFile(io.BytesIO(MF.pack(b, plans)))
        names = z.namelist()
        for f in ('wheel/wheel_print.stl', 'wheel/wheel_finished.stl', 'wheel/wheel_build.3mf', 'wheel/traveler.json', 'wheel/traveler.md', 'TRAVELER.md'):
            self.assertIn(f, names)
        tj = json.loads(z.read('wheel/traveler.json'))
        self.assertEqual(tj['process'], 'binder_jet')
        printed = trimesh.load(io.BytesIO(z.read('wheel/wheel_print.stl')), file_type='stl')
        self.assertAlmostEqual(printed.bounds[0][2], 0, places=6)
        self.assertNotIn('_meshes', tj)


if __name__ == '__main__':
    unittest.main()
