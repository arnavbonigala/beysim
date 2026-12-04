import math, os, sys, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault('BEYSIM_HOME', tempfile.mkdtemp(prefix='beysim_gm_'))
sys.path.insert(0, str(ROOT / 'src'))

import mujoco
import numpy as np
import engine as E
import wear as W

SOFT_POM = dict(name='soft_pom', density=1.41, friction=.35, E=3, wear_k=1e-3, hardness_mpa=150)


def cfg(tip='sharp', ring=None, tip_joint=None, **over):
    parts = dict(tip=dict(template='tip', params=dict(shape=tip), material='pom'),
                 wheel=dict(template='wheel', params=dict(style='smooth', r_out=18, height=6), material='steel'))
    if tip_joint:
        parts['tip']['joint'] = tip_joint
    if ring is not None:
        parts['ring'] = dict(template='ring', params=dict(r_in=18, r_out=22, height=4, wings=4, wing_len=2, wing_w=4), material='steel', attach='wheel', offset=[0, 0, 1])
        if ring:
            parts['ring']['joint'] = ring
    c = dict(name='G', spin='right', parts=parts)
    c.update(over)
    return c


def solo(c, time=4.0, rpm=6000):
    return E.simulate(dict(beys=[dict(cfg=c, folder='.', launch=dict(rpm=rpm, radius=0))], time=time, quality='fast'))


def clash(a, time=1.2):
    beys = [dict(cfg=a, folder='.', launch=dict(rpm=6000, speed=1.2, aim=180)), dict(cfg=cfg(ring=False, spin='left'), folder='.', launch=dict(rpm=6000, speed=1.2, aim=180))]
    return E.simulate(dict(beys=beys, time=time, quality='fast', seed=1))


class FreeSpin(unittest.TestCase):
    def test_joint_shorthand(self):
        b = E.load_bey(cfg(ring='free_spin'), '.')
        j = next(p for p in b['parts'] if p['name'] == 'ring')['joint']
        self.assertEqual((j['type'], j['axis'], j['free_spin']), ('hinge', [0, 0, 1], 'free_spin'))
        self.assertGreater(j['frictionloss'], 0)
        j = E.load_bey(cfg(ring=dict(type='bearing', friction=1e-6)), '.')['parts'][-1]['joint']
        self.assertEqual(j['frictionloss'], 1e-6)
        with self.assertRaises(ValueError):
            E.load_bey(cfg(ring='spinny'), '.')

    def test_free_ring_spins_relative_after_hits(self):
        b = [E.load_bey(cfg(ring='free_spin'), '.'), E.load_bey(cfg(ring=False, spin='left'), '.')]
        M, D, _, _, _ = E.setup(b, [dict(rpm=6000, speed=1.2, aim=180), dict(rpm=6000, speed=1.2, aim=180)], None, 'fast', 1)
        dof = M.jnt_dofadr[M.joint('B0_ring').id]
        peak = 0.0
        for _ in range(250):
            mujoco.mj_step(M, D, nstep=40)
            peak = max(peak, abs(D.qvel[dof]))
        self.assertGreater(peak, 20)

    def test_free_outer_part_resists_spin_steal(self):
        free, fixed = clash(cfg(ring='free_spin')), clash(cfg(ring=False))
        self.assertGreater(free['spin_transfer']['contacts'], 0)
        self.assertGreater(fixed['spin_transfer']['contacts'], 0)
        self.assertLess(fixed['spin_transfer']['total'][0], 0)
        self.assertGreater(free['spin_transfer']['total'][0], fixed['spin_transfer']['total'][0])

    def test_bearing_tip_outlasts_fixed_tip(self):
        fixed = solo(cfg(tip='flat'), time=4)
        bearing = solo(cfg(tip='flat', tip_joint='bearing'), time=4)
        lost = lambda r: r['series']['rpm'][0][0] - r['series']['rpm'][0][-1]
        self.assertLess(lost(bearing), lost(fixed) * .7)


class ModeTriggers(unittest.TestCase):
    def test_rpm_below_switches_once_and_raises_tip(self):
        c = cfg(modes={'tall': dict(tip=dict(params=dict(shape='sharp', height=8)))}, triggers=[dict(when='rpm_below', value=5900, mode='tall')])
        r = solo(c, time=5)
        self.assertEqual(len(r['mode_events']), 1)
        ev = r['mode_events'][0]
        self.assertEqual((ev['from'], ev['to'], ev['bey']), ('default', 'tall', 0))
        t, rpm, z = (np.array(r['series'][k]) for k in ('t', 'rpm', 'z'))
        z = z[0]; rpm = rpm[0]
        at = np.interp(ev['t'], t, rpm)
        self.assertTrue(5850 < at <= 5905, at)
        before = z[(t > ev['t'] - .6) & (t < ev['t'] - .05)].mean()
        after = z[t > ev['t'] + 1.0].mean()
        self.assertAlmostEqual(after - before, 2.0, delta=.4)

    def test_no_triggers_means_no_events_and_unknown_mode_errors(self):
        self.assertEqual(solo(cfg(), time=.5)['mode_events'], [])
        with self.assertRaises(ValueError):
            E.setup([E.load_bey(cfg(triggers=[dict(when='time', value=1, mode='nope')]), '.')], [dict()], None, 'fast', 0)


class Wear(unittest.TestCase):
    def test_contact_work_is_recorded(self):
        w = solo(cfg(), time=4)['contact_work'][0]['tip']
        weight = E.stats(E.load_bey(cfg(), '.'))['M'] / 1e3 * 9.81
        self.assertGreater(w['slide_m'], 0)
        self.assertAlmostEqual(w['mean_force_N'], weight, delta=weight * .25)

    def test_cut_removes_volume_and_depth_inverts(self):
        tip = E.load_bey(cfg(), '.')['parts'][0]['mesh']
        d = W.depth_for(tip, .05)
        self.assertAlmostEqual(abs(tip.volume) - abs(W.cut(tip, d).volume), .05, delta=.002)

    def test_wear_grows_with_battles_and_sharp_tip_flattens(self):
        c = cfg()
        c['parts']['tip']['material'] = SOFT_POM
        r = W.series(c, Path('.'), dict(battles=600, checkpoints=3, time=2), lambda jobs: [E.simulate(j) for j in jobs])
        v, fl, h = r['series']['wear_mm3']['tip'], r['series']['flat_mm']['tip'], r['series']['height_loss_mm']['tip']
        self.assertEqual(r['series']['battle'], [0, 200, 400, 600])
        self.assertTrue(all(b > a for a, b in zip(v, v[1:])), v)
        self.assertTrue(all(b > a for a, b in zip(h, h[1:])), h)
        self.assertTrue(all(b > a for a, b in zip(fl, fl[1:])), fl)
        self.assertGreater(fl[-1], .3)

    def test_worn_copy_has_less_stamina(self):
        import api
        c = cfg(name='Wear Test')
        c['parts']['tip']['material'] = SOFT_POM
        bid = api._new_id('wear-test')
        E.save_cfg(api.BEYS / bid, c)
        new = api.apply_wear(bid, dict(battles=600, checkpoints=1, time=2))
        self.assertNotEqual(new['id'], bid)
        self.assertGreater(new['cfg']['parts']['tip']['worn'], .1)
        fresh = solo(c, time=4)
        worn = solo(E.read_cfg(api.folder(new['id'])), time=4)
        lost = lambda r: r['series']['rpm'][0][0] - r['final_rpm'][0]
        self.assertGreater(lost(worn), lost(fresh) * 1.1)


if __name__ == '__main__':
    unittest.main()
