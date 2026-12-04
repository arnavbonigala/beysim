import math, os, sys, tempfile, unittest, wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TMP = Path(tempfile.mkdtemp(prefix='beysim_media_'))
os.environ.setdefault('BEYSIM_HOME', str(TMP / 'home'))
sys.path.insert(0, str(ROOT / 'src'))

import numpy as np
from scipy.integrate import solve_ivp
import calibrate_media as CM

try:
    import av
except ImportError:
    av = None

A_, B_, C_ = 8.0, .04, 5e-5


def spin_audio(rpm0=6000, contacts=3, sr=16000, pre=1.0, noise=.8, seed=1):
    w0 = rpm0 * 2 * math.pi / 60
    r = solve_ivp(lambda t, y: [-(A_ + B_ * y[0] + C_ * y[0] ** 2)], (0, 80), [w0], events=lambda t, y: y[0] - 30, dense_output=True, max_step=.01)
    tend = r.t_events[0][0]
    tt = np.arange(0, pre + tend + 1.0, 1 / sr)
    w = r.sol(np.clip(tt - pre, 0, tend))[0] * ((tt >= pre) & (tt - pre <= tend))
    phase = np.cumsum(w) / sr
    rng = np.random.default_rng(seed)
    x = sum(a * np.sin(contacts * h * phase + rng.uniform(0, 6)) for h, a in zip(range(1, 6), [1, .6, .4, .3, .2])) * (w > 0)
    return x + rng.normal(0, noise, len(x)), r, tend, pre


def discs(paths, n, bg, cx, cy, R, Rmm, rad=22, empty=0):
    H, W = bg.shape[:2]
    yy, xx = np.mgrid[:H, :W]
    fr = np.repeat(bg[None], n + empty, 0)
    for k in range(n):
        for p, c in zip(paths, [(220, 40, 40), (30, 60, 200)]):
            u, v = cx + p[k, 0] / Rmm * R, cy - p[k, 1] / Rmm * R
            fr[k + empty][(xx - u) ** 2 + (yy - v) ** 2 < (rad / Rmm * R) ** 2] = c
    return fr


def stadium_bg(H=480, W=640, cx=330, cy=236, R=210):
    rng = np.random.default_rng(0)
    yy, xx = np.mgrid[:H, :W]
    bg = np.full((H, W, 3), 60, np.uint8) + rng.integers(0, 20, (H, W, 1), dtype=np.uint8)
    inside = (xx - cx) ** 2 + (yy - cy) ** 2 < R ** 2
    bg[inside] = np.array([170, 175, 185], np.uint8) + rng.integers(0, 12, (int(inside.sum()), 1), dtype=np.uint8)
    return bg


def rms_best(o, p):
    errs = [np.hypot(np.array(b['x'], float) - p[:, 0], np.array(b['y'], float) - p[:, 1]) for b in o['beys']]
    e = min(errs, key=lambda e: np.nanmean(e))
    return float(np.sqrt(np.nanmean(e ** 2)))


class Audio(unittest.TestCase):
    def test_rpm_curve_launch_and_decay_from_synthetic_spin(self):
        x, sol, tend, pre = spin_audio()
        o = CM.rpm_from_audio(pcm=x, sr=16000, contacts=3)
        self.assertLess(abs(o['launch_rpm'] / 6000 - 1), .03)
        self.assertLess(abs(o['launch_time'] - pre), .15)
        self.assertLess(abs(o['spin_time'] / tend - 1), .05)
        i0, i1 = o['active']
        t = np.array(o['t'])[i0:i1]
        true = sol.sol(np.clip(t - pre, 0, tend))[0] * 30 / math.pi
        self.assertLess(np.median(np.abs(np.array(o['rpm'])[i0:i1] / true - 1)), .01)
        rp = np.linspace(1500, 5500, 9)
        w = rp * math.pi / 30
        ratio = CM.decel(o['decay'], rp) / (A_ + B_ * w + C_ * w * w)
        self.assertTrue(np.all(np.abs(ratio - 1) < .1), ratio)
        self.assertEqual(len(o['t']), len(o['rpm']))
        self.assertEqual(len(o['t']), len(o['confidence']))

    def test_contact_count_from_rpm_hint(self):
        x, *_ = spin_audio(rpm0=5000, contacts=2, noise=.5)
        o = CM.rpm_from_audio(pcm=x, sr=16000, rpm_hint=4800, fit=False)
        self.assertEqual(o['contacts'], 2)
        self.assertLess(abs(o['launch_rpm'] / 5000 - 1), .03)

    @unittest.skipIf(av is None, 'PyAV not installed')
    def test_wav_file_through_the_job_api(self):
        import api
        sr, rpm, n = 22050, 3000, 2
        t = np.arange(int(sr * 3)) / sr
        x = np.sin(2 * np.pi * rpm / 60 * n * t) + .5 * np.sin(4 * np.pi * rpm / 60 * n * t) + np.random.default_rng(2).normal(0, .3, len(t))
        f = TMP / 'spin.wav'
        with wave.open(str(f), 'wb') as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
            w.writeframes((np.clip(x / 2, -1, 1) * 32000).astype('<i2').tobytes())
        j = api.wait(api.start_job('media_rpm', dict(path=str(f), contacts=n))['id'], 60)
        self.assertEqual(j['state'], 'done', j.get('error'))
        self.assertLess(abs(j['result']['launch_rpm'] / rpm - 1), .03)
        with self.assertRaises(ValueError):
            CM.rpm_from_audio(str(TMP / 'spin.txt'))


class Video(unittest.TestCase):
    def test_tracks_two_beys_with_auto_stadium_circle(self):
        fps, n = 30, 90
        t = np.arange(n) / fps
        paths = [np.c_[120 * np.cos(2 * t), 120 * np.sin(2 * t)], np.c_[-60 + 40 * np.cos(-3 * t), 30 * np.sin(-3 * t) - 20]]
        o = CM.track_video(discs(paths, n, stadium_bg(), 330, 236, 210, 200), fps=fps, r_mm=200, n_beys=2)
        self.assertLess(abs(o['circle']['cx'] - 330) + abs(o['circle']['cy'] - 236) + abs(o['circle']['r_px'] - 210), 3)
        for p in paths:
            self.assertLess(rms_best(o, p), 2.0)
        self.assertEqual(len(o['beys'][0]['x']), len(o['t']))

    @unittest.skipIf(av is None, 'PyAV not installed')
    def test_mp4_file_collision_and_start_background(self):
        fps, n, empty = 30, 60, 10
        t = np.arange(n) / fps
        a = np.c_[np.where(t < 1, -150 + 250 * t, 100 - 120 * (t - 1)), np.zeros(n)]
        b = np.c_[np.where(t < 1, 145 - 10 * t, 135 + 40 * (t - 1)), np.full(n, 0.0)]
        fr = discs([a, b], n, stadium_bg(), 330, 236, 210, 200, empty=empty)
        f = TMP / 'clash.mp4'
        with av.open(str(f), 'w') as c:
            s = c.add_stream('mpeg4', rate=fps)
            s.width, s.height, s.pix_fmt, s.bit_rate = 640, 480, 'yuv420p', 6_000_000
            for x in fr:
                for pk in s.encode(av.VideoFrame.from_ndarray(x, format='rgb24')):
                    c.mux(pk)
            for pk in s.encode():
                c.mux(pk)
        o = CM.track_video(str(f), circle=dict(cx=330, cy=236, r_px=210, r_mm=200), n_beys=2, background='start')
        cut = lambda p: np.r_[np.full((empty, 2), np.nan), p]
        for p in (a, b):
            self.assertLess(rms_best(o, cut(p)), 2.0)
        self.assertTrue(any(abs(h['t'] - (empty / fps + 1)) < .2 for h in o['collisions']), o['collisions'])
        self.assertTrue(all(abs(h['t'] - (empty / fps + 1)) < .3 for h in o['collisions']), o['collisions'])


class Fit(unittest.TestCase):
    def test_fit_recovers_friction_scale_from_simulated_measurement(self):
        import api, engine as E
        true = 1.6
        cal = E.calibration()
        q = dict(beys=[dict(id='stock-balance', rpm=3000)], n=1, time=5, quality='fast', stadium=dict(preset='classic', flat_scale=cal['flat_scale'] * true))
        s = E.simulate(api._sim_jobs(q)[0])['series']
        meas = dict(t=s['t'], rpm=s['rpm'][0])
        r = CM.fit(dict(beys=['stock-balance'], rpm=[meas], fit=['tip_scale'], stadium='classic', max_time=5, budget=10))
        self.assertLess(abs(r['fitted']['tip_scale'] / true - 1), .15, r['fitted'])
        self.assertLess(r['loss_after'], r['loss_before'])
        self.assertIn('flat_scale', r['apply']['calibration'])
        self.assertEqual(len(r['series']['after'][0]['t']), len(r['series']['after'][0]['rpm']))


if __name__ == '__main__':
    unittest.main()
