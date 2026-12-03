import json, math
from pathlib import Path
import numpy as np
from scipy import ndimage, optimize, signal
from scipy.integrate import solve_ivp

AUDIO_EXT = {'.wav', '.m4a', '.mp3', '.aac', '.flac', '.ogg'}
VIDEO_EXT = {'.mp4', '.mov', '.webm', '.m4v', '.mkv'}
MEDIA_EXT = AUDIO_EXT | VIDEO_EXT
MAX_BYTES = 512 << 20


def _av():
    try:
        import av
    except ImportError:
        raise RuntimeError('reading audio and video files needs PyAV: pip install av') from None
    return av


def _file(path, kinds):
    p = Path(path)
    if p.suffix.lower() not in kinds:
        raise ValueError(f'unsupported file type "{p.suffix}". Use {", ".join(sorted(kinds))}')
    if not p.is_file():
        raise FileNotFoundError(f'no file at {p}')
    if p.stat().st_size > MAX_BYTES:
        raise ValueError(f'{p.name} is larger than {MAX_BYTES >> 20} MB')
    return p


def load_audio(path, sr=22050):
    av = _av()
    out = []
    with av.open(str(_file(path, MEDIA_EXT))) as c:
        if not c.streams.audio:
            raise ValueError('this file has no audio track')
        rs = av.AudioResampler(format='flt', layout='mono', rate=sr)
        for fr in c.decode(audio=0):
            out += [r.to_ndarray().reshape(-1) for r in rs.resample(fr)]
        out += [r.to_ndarray().reshape(-1) for r in rs.resample(None)]
    if not out:
        raise ValueError('the audio track is empty')
    return np.concatenate(out).astype(np.float32), sr


def _runs(mask, gap):
    idx = np.flatnonzero(mask)
    if not len(idx):
        return None
    cuts = np.flatnonzero(np.diff(idx) > gap)
    starts, ends = np.r_[idx[0], idx[cuts + 1]], np.r_[idx[cuts], idx[-1]]
    k = int(np.argmax(ends - starts))
    return int(starts[k]), int(ends[k])


def rpm_from_audio(path=None, pcm=None, sr=None, contacts=None, rpm_min=300, rpm_max=15000, harmonics=6, hop=.05, rpm_hint=None, fit=True):
    if pcm is None:
        x, sr = load_audio(path)
    else:
        x = np.asarray(pcm, float)
        x = x.mean(axis=1) if x.ndim > 1 else x
        if not sr:
            raise ValueError('raw PCM needs a sample rate')
    x = x - x.mean()
    sr = float(sr)
    win = int(sr * .25)
    step = max(1, int(sr * hop))
    if len(x) < win * 2:
        raise ValueError('the recording is too short (needs at least half a second)')
    nfft = 1 << int(math.ceil(math.log2(win * 4)))
    f, t, Z = signal.stft(x, sr, window='hann', nperseg=win, noverlap=win - step, nfft=nfft, boundary=None, padded=False)
    W = np.log(np.abs(Z) + 1e-9)
    W = np.maximum(W - ndimage.uniform_filter1d(W, 96, axis=0), 0)
    W = ndimage.maximum_filter1d(W, 3, axis=0)
    df = f[1] - f[0]
    n_lo, n_hi = (int(contacts), int(contacts)) if contacts else (1, 8 if rpm_hint else 1)
    fs = np.geomspace(rpm_min / 60 * n_lo, min(rpm_max / 60 * n_hi, sr / 2.2), 900)
    S, cnt = np.zeros((len(fs), W.shape[1])), np.zeros(len(fs))
    for h in range(1, harmonics + 1):
        ok = h * fs < .95 * sr / 2
        on, off = np.round(h * fs[ok] / df).astype(int), np.round((h - .5) * fs[ok] / df).astype(int)
        S[ok] += (W[on] - W[off]) / h
        cnt += ok / h
    S /= np.maximum(cnt, 1)[:, None]
    med = np.median(S, axis=0)
    E = (S - med) / (1.4826 * np.median(np.abs(S - med), axis=0) + 1e-9)
    K, T = E.shape
    lam, jump, band = .08, 10.0, 12
    acc, back = E[:, 0].copy(), np.zeros((T, K), np.int32)
    ks = np.arange(K)
    for i in range(1, T):
        best, arg = np.full(K, -np.inf), np.zeros(K, np.int32)
        for d in range(-band, band + 1):
            src = np.clip(ks - d, 0, K - 1)
            v = acc[src] - lam * d * d
            m = v > best
            best[m], arg[m] = v[m], src[m]
        g = int(np.argmax(acc))
        m = acc[g] - jump > best
        best[m], arg[m] = acc[g] - jump, g
        acc, back[i] = best + E[:, i], arg
    path = np.zeros(T, int)
    path[-1] = int(np.argmax(acc))
    for i in range(T - 1, 0, -1):
        path[i - 1] = back[i, path[i]]
    e = E[path, np.arange(T)]
    lo, hi = np.clip(path - 1, 0, K - 1), np.clip(path + 1, 0, K - 1)
    a, b, c = E[lo, np.arange(T)], e, E[hi, np.arange(T)]
    den = a - 2 * b + c
    off = np.where((path > 0) & (path < K - 1) & (den < 0), .5 * (a - c) / np.where(den == 0, -1, den), 0)
    lf = np.log(fs)
    fsnd = np.exp(lf[path] + off * (lf[1] - lf[0]))
    conf = np.clip((e - 3) / 8, 0, 1)
    run = _runs(ndimage.uniform_filter1d(conf, max(1, int(1 / hop))) >= .1, int(1 / hop))
    if run is None:
        raise ValueError('no steady spin tone found. Record closer to the stadium, or set contacts and the rpm range')
    strong = np.flatnonzero(conf[run[0]:run[1] + 1] >= .15) + run[0]
    i0, i1 = (int(strong[0]), int(strong[-1])) if len(strong) else run
    if not contacts:
        contacts = max(1, round(np.median(fsnd[i0:i0 + 10]) * 60 / rpm_hint)) if rpm_hint else 1
    rpm = fsnd * 60 / contacts
    out = dict(kind='media_rpm', t=np.round(t, 3).tolist(), rpm=np.round(rpm).astype(int).tolist(), confidence=np.round(conf, 3).tolist(),
               contacts=int(contacts), launch_time=round(float(t[i0]), 3), end_time=round(float(t[i1]), 3), spin_time=round(float(t[i1] - t[i0]), 2),
               launch_rpm=int(round(np.median(rpm[i0:i0 + 5]))), active=[i0, i1], sample_rate=int(sr))
    if fit and i1 - i0 >= 8:
        sel = np.arange(i0, i1 + 1)
        d = fit_decay(t[sel], rpm[sel], conf[sel])
        out['decay'] = d
        out['launch_rpm'] = d['launch_rpm']
    return out


def fit_decay(t, rpm, weight=None):
    t = np.asarray(t, float) - float(t[0])
    w = np.asarray(rpm, float) * 2 * math.pi / 60
    wt = np.ones_like(t) if weight is None else np.sqrt(np.maximum(np.asarray(weight, float), 1e-3))
    if len(t) > 400:
        k = np.linspace(0, len(t) - 1, 400).astype(int)
        t, w, wt = t[k], w[k], wt[k]
    ref = float(np.percentile(w, 95)) or 1.0
    u = w / ref

    def curve(x, tt):
        u0, A, B, C = x
        r = solve_ivp(lambda _, y: [-(A + B * max(y[0], 0) + C * max(y[0], 0) ** 2) if y[0] > 0 else 0.0], (0, tt[-1]), [u0], t_eval=tt, rtol=1e-7, atol=1e-9)
        y = r.y[0] if r.success and r.y.shape[1] == len(tt) else np.full(len(tt), u0)
        return np.maximum(y, 0)

    s = max(1e-4, -np.polyfit(t, u, 1)[0])
    x0 = [float(np.clip(np.median(u[:5]), .35, 2.5)), s / 3, s / 3, s / 3]
    r = optimize.least_squares(lambda x: (curve(x, t) - u) * wt, x0, bounds=([.3, 0, 0, 0], [3, np.inf, np.inf, np.inf]), x_scale=[.1, s, s, s])
    u0, A, B, C = r.x
    a, b, c = A * ref, B, C / ref
    w0 = u0 * ref
    stop = optimize.brentq(lambda T: curve(r.x, np.array([0, T]))[-1] - 1e-3, 1e-3, 1e5) if curve(r.x, np.array([0, 1e5]))[-1] < 1e-3 else None
    return dict(model='d(omega)/dt = -(a + b*omega + c*omega^2), omega in rad/s', a=float(a), b=float(b), c=float(c),
                launch_rpm=int(round(w0 * 60 / 2 / math.pi)), predicted_stop=round(stop, 2) if stop else None,
                t=np.round(t, 3).tolist(), rpm=np.round(curve(r.x, t) * ref * 60 / 2 / math.pi).astype(int).tolist(),
                rms_rpm=round(float(np.sqrt(np.mean((curve(r.x, t) - u) ** 2))) * ref * 60 / 2 / math.pi, 1))


def decel(d, rpm):
    w = np.asarray(rpm, float) * 2 * math.pi / 60
    return d['a'] + d['b'] * w + d['c'] * w * w


def _video(src, fps=None, max_side=480):
    if not isinstance(src, (str, Path)):
        arr = np.asarray(src)
        if arr.ndim != 4 or arr.shape[-1] != 3:
            raise ValueError('frames must be an array shaped (n, height, width, 3)')
        fps = float(fps or 30)
        return (lambda stride=1: ((i / fps, arr[i]) for i in range(0, len(arr), stride))), fps, 1.0, (arr.shape[2], arr.shape[1]), len(arr)
    av = _av()
    p = _file(src, VIDEO_EXT)
    with av.open(str(p)) as c:
        if not c.streams.video:
            raise ValueError('this file has no video track')
        s = c.streams.video[0]
        W, H = s.codec_context.width, s.codec_context.height
        rate = float(s.average_rate or s.guessed_rate or 30)
        n = s.frames or int(float(c.duration or 0) / 1e6 * rate) or 0
    sc = min(1.0, max_side / max(W, H))
    w, h = int(W * sc) // 2 * 2, int(H * sc) // 2 * 2

    def frames(stride=1):
        with av.open(str(p)) as c:
            s = c.streams.video[0]
            s.thread_type = 'AUTO'
            for i, fr in enumerate(c.decode(s)):
                if i % stride == 0:
                    yield (fr.time if fr.time is not None else i / rate), fr.to_ndarray(format='rgb24', width=w, height=h)
    return frames, float(fps or rate), w / W, (W, H), n


def find_circle(img):
    g = img.astype(float).mean(axis=2) if img.ndim == 3 else img.astype(float)
    k = max(1, int(round(max(g.shape) / 160)))
    g = g[:g.shape[0] // k * k, :g.shape[1] // k * k].reshape(g.shape[0] // k, k, g.shape[1] // k, k).mean(axis=(1, 3))
    gx, gy = ndimage.sobel(g, 1), ndimage.sobel(g, 0)
    h, w = g.shape
    ang = np.linspace(0, 2 * np.pi, 120, endpoint=False)
    ca, sa = np.cos(ang), np.sin(ang)

    def score(cx, cy, r):
        x, y = cx[..., None] + r[..., None] * ca, cy[..., None] + r[..., None] * sa
        ok = (x >= 0) & (x < w - 1) & (y >= 0) & (y < h - 1)
        xi, yi = np.rint(np.clip(x, 0, w - 1)).astype(int), np.rint(np.clip(y, 0, h - 1)).astype(int)
        v = np.abs(gx[yi, xi] * ca + gy[yi, xi] * sa) * ok
        return v.sum(-1) / 120

    best = None
    for span, dr, n in ((.2, None, 15), (.03, .07, 9), (.008, .02, 9), (.002, .005, 9)):
        if best is None:
            cxs, cys = np.linspace(w * (.5 - span), w * (.5 + span), n), np.linspace(h * (.5 - span), h * (.5 + span), n)
            rr = np.linspace(.2 * min(h, w), .55 * max(h, w), 40)
        else:
            cxs, cys = np.linspace(best[0] - span * w, best[0] + span * w, n), np.linspace(best[1] - span * h, best[1] + span * h, n)
            rr = np.linspace(best[2] * (1 - dr), best[2] * (1 + dr), 11)
        CX, CY, R = np.meshgrid(cxs, cys, rr, indexing='ij')
        sc = score(CX, CY, R)
        i = np.unravel_index(int(np.argmax(sc)), sc.shape)
        best = (CX[i], CY[i], R[i])
    return dict(cx=float(best[0] * k + (k - 1) / 2), cy=float(best[1] * k + (k - 1) / 2), r_px=float(best[2] * k))


def _split(lab, d, j, seeds):
    yy, xx = np.nonzero(lab == j)
    pts, wt = np.c_[xx, yy].astype(float), d[yy, xx].astype(float) + 1
    c = np.array(seeds, float)
    for _ in range(6):
        k = np.argmin(((pts[:, None] - c[None]) ** 2).sum(-1), axis=1)
        for i in range(len(c)):
            if (k == i).any():
                c[i] = (pts[k == i] * wt[k == i, None]).sum(0) / wt[k == i].sum()
    return c


def track_video(src, circle=None, seeds=None, n_beys=2, fps=None, max_side=480, background='median', threshold=None, bey_mm=22.0, r_mm=None, progress=None):
    frames, fps, sc, (W, H), n_est = _video(src, fps, max_side)
    stride = max(1, n_est // 48) if n_est else 1
    sample = [f for _, f in frames(stride)][:64]
    if not sample:
        raise ValueError('no video frames could be read')
    bg = np.median(np.stack(sample[:max(3, min(10, len(sample)))] if background == 'start' else sample), axis=0).astype(np.int16)
    circ = dict(circle or {})
    if not circ.get('r_px'):
        f = find_circle(bg)
        circ.update(cx=f['cx'] / sc, cy=f['cy'] / sc, r_px=f['r_px'] / sc, auto=True)
    circ['r_mm'] = float(circ.get('r_mm') or r_mm or 200)
    cx, cy, R = circ['cx'] * sc, circ['cy'] * sc, circ['r_px'] * sc
    mmpp = circ['r_mm'] / R
    h, w = bg.shape[:2]
    yy, xx = np.mgrid[:h, :w]
    roi = (xx - cx) ** 2 + (yy - cy) ** 2 < (R * 1.1) ** 2
    bey_px = bey_mm / mmpp
    amin = max(4, .2 * math.pi * bey_px ** 2)
    gate = max(3 * bey_px, 4000 / mmpp / fps)
    k = int(n_beys)
    pos = np.full((0, k, 2), np.nan)
    obs, ts, areas = [], [], [[] for _ in range(k)]
    cur = np.array(seeds, float) * sc if seeds else None
    vel = np.zeros((k, 2))
    rows = []
    for fi, (t, fr) in enumerate(frames()):
        d = np.abs(fr.astype(np.int16) - bg).sum(axis=2)
        d[~roi] = 0
        thr = threshold or max(36.0, float(np.percentile(d[roi], 50)) * 4)
        m = ndimage.binary_opening(d > thr, iterations=1)
        lab, nl = ndimage.label(m)
        ids = np.arange(1, nl + 1)
        if nl:
            ar = ndimage.sum(m, lab, ids)
            keep = ids[ar >= amin]
            cents = np.array(ndimage.center_of_mass(d * m, lab, keep))[:, ::-1] if len(keep) else np.zeros((0, 2))
            ar = ndimage.sum(m, lab, keep)
        else:
            keep, cents, ar = ids, np.zeros((0, 2)), np.zeros(0)
        o = np.zeros(k, bool)
        if cur is None:
            if len(keep) >= k:
                top = np.argsort(-ar)[:k]
                cur = cents[top]
                o[:] = True
                for i in range(k):
                    areas[i].append(ar[top[i]])
        else:
            pred = cur + vel
            if len(keep):
                D = np.hypot(*(pred[:, None] - cents[None]).transpose(2, 0, 1))
                r_, c_ = optimize.linear_sum_assignment(D)
                got = {i: j for i, j in zip(r_, c_) if D[i, j] < gate}
                new = cur.copy()
                for i, j in got.items():
                    new[i] = cents[j]
                    o[i] = True
                    areas[i].append(ar[j])
                for i in range(k):
                    if o[i]:
                        continue
                    j = int(np.argmin(D[i]))
                    if D[i, j] < gate:
                        mates = [q for q, jj in got.items() if jj == j]
                        idx = [i] + mates
                        c = _split(lab, d, keep[j], pred[idx])
                        for q, cc in zip(idx, c):
                            new[q] = cc
                            o[q] = True
                vel = np.where(o[:, None], .6 * (new - cur) + .4 * vel, 0)
                cur = new
            else:
                vel[:] = 0
        ts.append(t)
        obs.append(o)
        rows.append(np.full((k, 2), np.nan) if cur is None else cur.copy())
        if progress and fi % 30 == 0:
            progress(fi, n_est or fi + 1)
    P, O, t = np.array(rows), np.array(obs), np.array(ts) - ts[0]
    beys = []
    for i in range(k):
        u, v = P[:, i, 0], P[:, i, 1]
        x, y = (u - cx) * mmpp, -(v - cy) * mmpp
        good = ~np.isnan(x)
        if good.sum() >= 7:
            wl = min(int(fps * .15) // 2 * 2 + 1, good.sum() // 2 * 2 - 1)
            wl = max(wl, 5)
            xs, ys = x.copy(), y.copy()
            xs[good] = signal.savgol_filter(x[good], wl, 2)
            ys[good] = signal.savgol_filter(y[good], wl, 2)
            vx, vy = np.gradient(xs, t), np.gradient(ys, t)
        else:
            xs, ys, vx, vy = x, y, np.zeros_like(x), np.zeros_like(x)
        r = np.hypot(xs, ys)
        spd = np.hypot(vx, vy) / 1e3
        out_ = np.flatnonzero(good & (r > circ['r_mm'] * 1.02))
        moving = np.flatnonzero(good & (spd > .03))
        rad = math.sqrt(np.median(areas[i]) / math.pi) * mmpp if areas[i] else bey_mm
        beys.append(dict(x=_l(xs, 2), y=_l(ys, 2), r=_l(r, 1), speed=_l(spd, 3), vx=vx, vy=vy, observed=O[:, i].astype(int).tolist(),
                         radius_mm=round(rad, 1), ring_out=round(float(t[out_[0]]), 3) if len(out_) else None,
                         still_from=round(float(t[moving[-1]]), 3) if len(moving) and moving[-1] < len(t) - 1 else None,
                         start=round(float(t[np.argmax(good)]), 3) if good.any() else None))
    hits = []
    if k >= 2:
        for a in range(k):
            for b in range(a + 1, k):
                A, B = beys[a], beys[b]
                dist = np.hypot(np.array(A['x'], float) - np.array(B['x'], float), np.array(A['y'], float) - np.array(B['y'], float))
                near = dist < (A['radius_mm'] + B['radius_mm']) * 1.3
                dv = np.zeros(len(t))
                for q in (A, B):
                    v_ = np.c_[q['vx'], q['vy']] / 1e3
                    dv = np.maximum(dv, np.r_[0, 0, np.hypot(*(v_[4:] - v_[:-4]).T), 0, 0] if len(t) > 4 else dv)
                last = -9
                for j in np.flatnonzero(near & (dv > .15)):
                    if t[j] - last > .2:
                        hits.append(dict(t=round(float(t[j]), 3), a=a, b=b))
                    last = t[j]
    for q in beys:
        q.pop('vx'), q.pop('vy')
    if progress:
        progress(1, 1)
    return dict(kind='media_track', fps=fps, t=_l(t, 4), circle={k_: (round(v, 2) if isinstance(v, float) else v) for k_, v in circ.items()},
                size=[W, H], beys=beys, collisions=hits, frames=len(t))


def _l(a, nd):
    return [None if not np.isfinite(v) else round(float(v), nd) for v in a]


def _tip_kind(b):
    import engine as E
    tip = [x for x in b['parts'] if x['role'] == 'tip'][0]
    return 'flat' if E.tip_contact(tip, .4, 2.3, 1.0)['flat'] >= .3 else 'point'


SPACE = dict(tip_scale=(1.0, .1, 10.0), drag=(1.0, .1, 10.0), grip=(None, .3, 3.0), damping=(1.0, .1, 2.0))


def _measured(x):
    if not x:
        return None
    t, r = np.asarray(x['t'], float), np.asarray(x['rpm'], float)
    if x.get('active'):
        i0, i1 = x['active']
        t, r = t[i0:i1 + 1], r[i0:i1 + 1]
    return t - t[0], r


def _quant(r, R):
    r = np.asarray([v for v in r if v is not None], float) / R
    return np.quantile(r, [.1, .25, .5, .75, .9]) if len(r) else None


def _upto(track, i, T):
    return [v for tt, v in zip(track['t'], track['beys'][i]['r']) if tt <= T]


def fit(p, progress=None):
    import api, engine as E, stadium as S
    beys = [dict(id=x) if isinstance(x, str) else dict(x) for x in p['beys']]
    n = len(beys)
    rpm_in = p.get('rpm') or []
    rpm_in = [rpm_in] if isinstance(rpm_in, dict) else list(rpm_in)
    meas = [_measured(rpm_in[i]) if i < len(rpm_in) else None for i in range(n)]
    spin = list(p.get('spin_time') or [None] * n)
    for i, m in enumerate(rpm_in[:n]):
        if m and spin[i] is None and m.get('spin_time') and m.get('active'):
            spin[i] = m['spin_time']
        if m and 'rpm' not in beys[i] and (m.get('launch_rpm') or m.get('rpm')):
            beys[i]['rpm'] = m.get('launch_rpm') or m['rpm'][0]
    track = p.get('track')
    if track:
        t0 = min([b['start'] for b in track['beys'] if b.get('start') is not None] or [0])
        track = dict(track, t=[x - t0 for x in track['t']], collisions=[dict(h, t=h['t'] - t0) for h in track.get('collisions', [])])
    st0 = p.get('stadium') or 'classic'
    st0 = dict(preset=st0) if isinstance(st0, str) else dict(st0)
    sres = S.resolve(st0)
    R = float(sres['radius'])
    if track:
        t_end = float(track['t'][-1])
    else:
        t_end = max([m[0][-1] for m in meas if m is not None] + [s for s in spin if s] + [5])
    T = float(min(t_end, p.get('max_time', 20)))
    keys = [k if k != 'restitution' else 'damping' for k in (p.get('fit') or (['tip_scale', 'grip'] if track else ['tip_scale']))]
    bad = [k for k in keys if k not in SPACE]
    if bad:
        raise ValueError(f'cannot fit {", ".join(bad)}. Options: {", ".join(SPACE)}, restitution')
    if not any(m is not None for m in meas) and not track and not any(spin):
        raise ValueError('give a measured rpm curve, a spin time or a tracked video to fit against')
    cfgs = [E.read_cfg(api.folder(b['id'])) for b in beys]
    kinds = {_tip_kind(E.load_bey(api.folder(b['id']))) for b in beys}
    cal = E.calibration()
    start = {k: (sres.get('grip', 1.0) if k == 'grip' else SPACE[k][0]) for k in keys}
    lo = np.log([SPACE[k][1] for k in keys])
    hi = np.log([SPACE[k][2] for k in keys])
    seeds = int(p.get('n', 1))
    cache, budget = {}, int(p.get('budget', 16))

    def setup(v):
        st = dict(st0)
        sc = v.get('tip_scale', 1.0)
        st['flat_scale'] = float(st0.get('flat_scale', cal['flat_scale'])) * sc
        st['point_scale'] = float(st0.get('point_scale', cal['point_scale'])) * sc
        if 'grip' in v:
            st['grip'] = v['grip']
        if 'damping' in v:
            st['dampratio'] = v['damping']
        bl = []
        for b, c in zip(beys, cfgs):
            e = {k_: b[k_] for k_ in b if k_ != 'cfg'}
            if 'drag' in v:
                e['cfg'] = dict(c, drag=float(c.get('drag', 1.6)) * v['drag'])
            bl.append(e)
        return dict(beys=bl, n=seeds, time=T + .5, quality=p.get('quality', 'fast'), stadium=st, seed=int(p.get('seed', 0)), judge='spin')

    def evaluate(v):
        key = tuple(round(v[k_], 4) for k_ in keys)
        if key in cache:
            return cache[key]
        res = api._run(api._sim_jobs(setup(v)))
        terms, curves, rq = {}, [], []
        for i in range(n):
            spins, rs = [], []
            for r in res:
                s = r['series']
                st_, sr_ = np.asarray(s['t'], float), np.asarray(s['rpm'][i], float)
                if meas[i] is not None:
                    mt_, mr_ = meas[i]
                    sel = mt_ <= T
                    sim = np.interp(mt_[sel], st_, sr_, right=0)
                    spins.append(np.sqrt(np.mean(np.log((sim + 100) / (mr_[sel] + 100)) ** 2)))
                rs += [v for tt, v in zip(s['t'], s['r'][i]) if tt <= T]
            if spins:
                terms[f'spin_{i}'] = float(np.mean(spins))
            s0 = res[0]['series']
            curves.append(dict(t=s0['t'][::2], rpm=s0['rpm'][i][::2]))
            if spin[i] and spin[i] <= T:
                el = [next((e['t'] for e in r['eliminations'] if e['bey'] == i), r['time']) for r in res]
                terms[f'stop_{i}'] = float(np.mean([math.log(max(x, .1) / spin[i]) ** 2 for x in el]))
            q = _quant(rs, R)
            rq.append(None if q is None else q.round(3).tolist())
            if track and i < len(track['beys']):
                mq = _quant(_upto(track, i, T), track['circle']['r_mm'])
                if mq is not None and q is not None:
                    terms[f'radius_{i}'] = float(2 * np.mean(np.abs(q - mq)))
        if track and n > 1 and 'collisions' in track:
            hits = np.mean([sum(1 for x in r['impacts'] if x['t'] <= T) for r in res])
            terms['collisions'] = float((math.log1p(hits) - math.log1p(sum(1 for h in track['collisions'] if h['t'] <= T))) ** 2)
        out = cache[key] = (float(sum(terms.values())), terms, curves, rq)
        if progress:
            progress(len(cache), budget + 2)
        return out

    vec = lambda x: {k_: float(math.exp(z)) for k_, z in zip(keys, x)}
    f = lambda x: evaluate(vec(np.clip(x, lo, hi)))[0]
    x0 = np.clip(np.log([start[k_] for k_ in keys]), lo, hi)
    before = evaluate(vec(x0))
    if len(keys) == 1:
        optimize.minimize_scalar(lambda z: f([z]), bounds=(lo[0], hi[0]), method='bounded', options=dict(maxiter=budget, xatol=.01))
    else:
        optimize.minimize(f, x0, method='Powell', bounds=list(zip(lo, hi)), options=dict(maxfev=budget, xtol=.02, ftol=1e-4))
    best_key = min(cache, key=lambda q: cache[q][0])
    vb = dict(zip(keys, best_key))
    after = cache[best_key]
    apply = dict(calibration={}, stadium={}, beys={})
    if 'tip_scale' in vb:
        if 'flat' in kinds:
            apply['calibration']['flat_scale'] = round(cal['flat_scale'] * vb['tip_scale'], 4)
        if 'point' in kinds:
            apply['calibration']['point_scale'] = round(cal['point_scale'] * vb['tip_scale'], 4)
    if 'grip' in vb:
        apply['stadium']['grip'] = round(vb['grip'], 3)
    if 'damping' in vb:
        apply['stadium']['dampratio'] = round(vb['damping'], 3)
    if 'drag' in vb:
        apply['beys'] = {b['id']: dict(drag=round(float(c.get('drag', 1.6)) * vb['drag'], 4)) for b, c in zip(beys, cfgs)}
    return dict(kind='media_fit', fitted={k_: round(v, 4) for k_, v in vb.items()}, start=start, loss_before=round(before[0], 4), loss_after=round(after[0], 4),
                terms_before={k_: round(v, 4) for k_, v in before[1].items()}, terms_after={k_: round(v, 4) for k_, v in after[1].items()},
                series=dict(measured=[None if m is None else dict(t=np.round(m[0], 3).tolist(), rpm=np.round(m[1]).tolist()) for m in meas], before=before[2], after=after[2]),
                radius_quantiles=dict(q=[.1, .25, .5, .75, .9], before=before[3], after=after[3],
                                      measured=[None if (q := _quant(_upto(track, i, T), track['circle']['r_mm'])) is None else q.round(3).tolist() for i in range(len(track['beys']))] if track else None),
                apply=apply, stadium=st0, beys=[b['id'] for b in beys], evaluations=len(cache), sim_time=T, params={k_: v for k_, v in p.items() if k_ not in ('rpm', 'track')})


def apply_fit(apply, stadium=None, name='calibrated'):
    import api, engine as E, stadium as S
    done = {}
    if apply.get('calibration'):
        cal = dict(E.calibration(), **{k: float(v) for k, v in apply['calibration'].items() if k in E.CAL_DEFAULT})
        (api.HOME / 'calibration.json').write_text(json.dumps(cal, indent=1), encoding='utf-8')
        done['calibration'] = cal
    if apply.get('stadium'):
        base = dict(preset=stadium) if isinstance(stadium, str) or not stadium else dict(stadium)
        done['stadium'] = api.save_stadium(name, dict(base, **apply['stadium'], label=apply.get('label') or f'Calibrated from video ({base.get("preset", "classic")})'))
    for bid, over in (apply.get('beys') or {}).items():
        cfg = E.read_cfg(api.folder(bid))
        api.save_bey(bid, dict(cfg, **over))
        done.setdefault('beys', {})[bid] = over
    return done
