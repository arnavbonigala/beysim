import copy, math
import numpy as np
import mujoco

SPIN = {'free_spin': dict(damping=1e-8, friction=2e-5, armature=1e-9), 'bearing': dict(damping=1e-9, friction=2e-6, armature=1e-9)}
WHEN = ('rpm_below', 'rpm_above', 'time', 'impact_above', 'spin_ratio_below', 'xdash')


def triggers(cfg):
    t = cfg.get('triggers') or []
    return list(t.values()) if isinstance(t, dict) else t


def joint(j):
    if isinstance(j, str) and j not in SPIN:
        raise ValueError(f'unknown joint "{j}". Use "free_spin", "bearing" or a joint table')
    if isinstance(j, str):
        j = dict(type=j)
    if j.get('type') not in SPIN:
        return j
    out = dict(SPIN[j['type']], **{k: v for k, v in j.items() if k != 'type'}, type='hinge', axis=[0, 0, 1], free_spin=j['type'])
    out['frictionloss'] = out.pop('friction')
    return out


def alt_parts(b):
    import engine as E
    trig = triggers(b['cfg'])
    raw = b.get('cfg_raw')
    if not trig or raw is None:
        return []
    for t in trig:
        if t.get('when') not in WHEN:
            raise ValueError(f'trigger "when" must be one of {", ".join(WHEN)}, not "{t.get("when")}"')
        if t.get('mode') not in raw.get('modes', {}) and t.get('mode') != (b.get('mode') or 'default'):
            raise ValueError(f'trigger switches to unknown mode "{t.get("mode")}". Modes: {", ".join(raw.get("modes", {})) or "none"}')
    base = {p['name']: p for p in b['parts']}
    out = []
    for m in dict.fromkeys(t['mode'] for t in trig):
        if m == (b.get('mode') or 'default'):
            continue
        alt = E.load_bey(dict(copy.deepcopy(raw), mode=m, triggers=[]), b['folder'])
        ap = {p['name']: p for p in alt['parts']}
        changed = [n for n in ap if n not in base or ap[n]['spec'] != base[n]['spec']]
        gone = [n for n in base if n not in ap]
        anchor = next((n for n in ap if n in base and n not in changed), None)
        dz = base[anchor]['mesh'].bounds[0][2] - ap[anchor]['mesh'].bounds[0][2] if anchor else 0.0
        for n in changed:
            p = dict(ap[n], name=f'{n}~{m}', mesh=ap[n]['mesh'].copy(), base=n, mode=m)
            p['mesh'].apply_translation([0, 0, dz])
            out.append(p)
        out += [dict(name=None, base=n, mode=m, gone=True) for n in gone]
    return out


def alt_xml(tag, b, alt, host, assets, env, geoms):
    jointed = {p['name'] for p in b['parts'] if p.get('joint') and p.get('action') != 'toggle'}
    ps = [p for p in alt if p['name'] and ((p['base'] == host) if host else p['base'] not in jointed)]
    return geoms(tag, b, ps, assets, env) if ps else ''


class Run:
    def __init__(self, M, D, info, dtc):
        self.M, self.info, self.dtc = M, info, dtc
        self.events, self.spin0, self.open = [], {}, {}
        self.work = [{} for _ in info]
        self.tips = {}
        self.mode = []
        self.vel = np.zeros(6)
        self.f6 = np.zeros(6)
        import burst
        self.lock = burst.Lock(M, info)
        self.roots = {I['bid']: i for i, I in enumerate(info)}
        import xseries
        self.dash = xseries.Dash(M, info, xseries.CURRENT)
        for i, I in enumerate(info):
            b = I['b']
            tag = I['tag'] + '_'
            alt = b.get('alt') or []
            self.mode.append(b.get('mode') or 'default')
            I['gm'] = dict(trig=[dict(t, k=k) for k, t in enumerate(triggers(b['cfg']))], done=set(), groups={})
            vary = {p['base'] for p in alt}
            G = I['gm']['groups']
            for g in range(M.ngeom):
                n = M.geom(g).name or ''
                if not n.startswith(tag):
                    continue
                pn = n[len(tag):].rsplit('_', 1)[0]
                if n.endswith('_t'):
                    self.tips[g] = (i, pn.split('~')[0])
                base, _, m = pn.partition('~')
                if m:
                    G.setdefault(m, []).append((g, int(M.geom_contype[g]), int(M.geom_conaffinity[g])))
                    M.geom_contype[g] = M.geom_conaffinity[g] = 0
                elif base in vary:
                    G.setdefault('', []).append((g, base, int(M.geom_contype[g]), int(M.geom_conaffinity[g])))
            I['gm']['changed'] = {m: {p['base'] for p in alt if p['mode'] == m} for m in {p['mode'] for p in alt}}
            I['gm']['low'] = {m: min([0.0] + [p['mesh'].bounds[0][2] for p in alt if p['mode'] == m and p['name']]) for m in I['gm']['changed']}

    def switch(self, D, i, to, t, reason):
        I, M = self.info[i], self.M
        low = I['gm']['low']
        D.qpos[I['q'] + 2] += max(0.0, low.get(self.mode[i], 0.0) - low.get(to, 0.0)) / 1e3
        G, ch = I['gm']['groups'], I['gm']['changed'].get(to, set())
        for g, base, ct, ca in G.get('', []):
            on = base not in ch
            M.geom_contype[g], M.geom_conaffinity[g] = (ct, ca) if on else (0, 0)
        for m, gs in G.items():
            if m == '':
                continue
            for g, ct, ca in gs:
                M.geom_contype[g], M.geom_conaffinity[g] = (ct, ca) if m == to else (0, 0)
        self.events.append(dict(t=round(t, 3), bey=i, name=I['b']['name'], **{'from': self.mode[i]}, to=to, reason=reason))
        self.mode[i] = to

    def pre(self, D):
        self.dash.pre(D, self.dtc)
        self.w = [abs(D.qvel[I['v'] + 5]) * 60 / 2 / math.pi for I in self.info]

    def post(self, D, t, now, inc, impacts):
        M = self.M
        self.lock.step(D, t, self.dtc, self.roots)
        rpm = [abs(D.qvel[I['v'] + 5]) * 60 / 2 / math.pi for I in self.info]
        for pair in now:
            if pair not in self.open:
                self.open[pair] = [self.w[pair[0]], self.w[pair[1]]]
        for pair in [p for p in self.open if p not in now]:
            self.close(pair, rpm, impacts, inc)
        for c in range(D.ncon):
            con = D.contact[c]
            for g, o in ((con.geom1, con.geom2), (con.geom2, con.geom1)):
                if g in self.tips and M.geom_bodyid[o] == 0:
                    self.slide(D, c, con, g)
        force = [0.0] * len(self.info)
        for (a, b), f in now.items():
            force[a] = max(force[a], f); force[b] = max(force[b], f)
        dash = self.dash.started()
        for i, I in enumerate(self.info):
            gm = I['gm']
            for tr in gm['trig']:
                if tr['k'] in gm['done'] or (tr.get('from') and tr['from'] != self.mode[i]) or tr['mode'] == self.mode[i]:
                    continue
                v, w = tr.get('value', 0), tr['when']
                hit = (w == 'rpm_below' and rpm[i] < v) or (w == 'rpm_above' and rpm[i] > v and t > .05) or (w == 'time' and t >= v) \
                    or (w == 'impact_above' and force[i] >= v) or (w == 'spin_ratio_below' and rpm[i] < v * I['rpm0']) or (w == 'xdash' and i in dash)
                if hit:
                    if tr.get('once', True):
                        gm['done'].add(tr['k'])
                    self.switch(D, i, tr['mode'], t, f'{w} {v:g}')
                    if w == 'xdash':
                        dash.discard(i)

    def close(self, pair, rpm, impacts, inc):
        w0 = self.open.pop(pair)
        if pair in inc:
            impacts[inc[pair]]['spin_rpm'] = [round(float(rpm[pair[0]] - w0[0]), 1), round(float(rpm[pair[1]] - w0[1]), 1)]

    def slide(self, D, c, con, g):
        M = self.M
        i, pn = self.tips[g]
        mujoco.mj_contactForce(M, D, c, self.f6)
        fn = abs(self.f6[0])
        body = M.geom_bodyid[g]
        mujoco.mj_objectVelocity(M, D, mujoco.mjtObj.mjOBJ_XBODY, body, self.vel, 0)
        n = con.frame[:3]
        vp = self.vel[3:] + np.cross(self.vel[:3], con.pos - D.xpos[body])
        vt = vp - (vp @ n) * n
        mu, tors = M.geom_friction[g][0], M.geom_friction[g][1]
        s = (math.sqrt(vt @ vt) + abs(self.vel[:3] @ n) * tors / max(mu, 1e-6)) * self.dtc
        w = self.work[i].setdefault(pn, [0.0, 0.0, 0.0, 0.0])
        w[0] += s; w[1] += fn * self.dtc; w[2] += fn * s; w[3] += self.dtc

    def result(self, D, impacts, inc):
        rpm = [abs(D.qvel[I['v'] + 5]) * 60 / 2 / math.pi for I in self.info]
        for pair in list(self.open):
            self.close(pair, rpm, impacts, inc)
        per = [[] for _ in self.info]
        for x in impacts:
            if 'spin_rpm' in x:
                per[x['a']].append(x['spin_rpm'][0]); per[x['b']].append(x['spin_rpm'][1])
        return dict(mode_events=self.events, burst=self.lock.result(), xdash=self.dash.result(),
                    spin_transfer=dict(contacts=sum('spin_rpm' in x for x in impacts), per_contact=[round(sum(d) / len(d), 1) if d else 0.0 for d in per],
                                       total=[round(float(sum(d)), 1) for d in per]),
                    contact_work=[{pn: dict(slide_m=round(float(w[0]), 4), impulse_Ns=round(float(w[1]), 4), work_J=round(float(w[2]), 5), contact_s=round(float(w[3]), 3),
                                            mean_force_N=round(float(w[1] / w[3]), 4) if w[3] else 0.0) for pn, w in W.items()} for W in self.work])
