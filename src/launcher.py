import math
import numpy as np

WIKI = 'Beyblade Wiki (beyblade.fandom.com)'

LAUNCHERS = {
    'light_launcher': dict(label='Light Launcher', kind='ripcord', spins=['right'], length=.20, radius=.0055, gear=2.6, efficiency=.50,
                           max_rpm=9000, inertia=1.5e-6, grips=True,
                           source=f'{WIKI}, "Light Launcher (Metal Saga)": Takara Tomy ripcord launcher packed with BB-01 Storm Pegasus and most starters, right spin only. Cord length, gearing, efficiency and rpm ceiling are beysim estimates sized to typical 8 to 10k rpm ripcord launches.'),
    'light_launcher_2': dict(label='Light Launcher 2', kind='ripcord', spins=['right'], length=.24, radius=.0055, gear=2.8, efficiency=.55,
                             max_rpm=10000, inertia=1.6e-6, grips=True,
                             source=f'{WIKI}, "Light Launcher 2": revised Takara Tomy ripcord launcher with a longer ripcord and stronger clutch, grip compatible, right spin.'),
    'ripcord_launcher': dict(label='Ripcord Launcher (Hasbro)', kind='ripcord', spins=['right'], length=.20, radius=.0055, gear=2.5, efficiency=.45,
                             max_rpm=8500, inertia=1.5e-6, grips=True,
                             source=f'{WIKI}, "Ripcord Launcher": Hasbro Metal Fusion ripcord launcher, mechanically a Light Launcher clone with softer plastics and a lower ceiling.'),
    'string_launcher': dict(label='String Launcher', kind='string', spins=['right'], length=.50, radius=.0090, gear=3.2, efficiency=.50,
                            max_rpm=12000, inertia=2.2e-6, grips=True,
                            source=f'{WIKI}, "String Launcher (Metal Saga)": Takara Tomy string launcher (Hasbro sells it as the Metal Fusion String Launcher). The roughly half-metre wound string gives a longer pull and the highest launch power of the Metal Saga launchers.'),
    'beylauncher_lr': dict(label='Beylauncher LR', kind='string', spins=['right', 'left'], length=.45, radius=.0090, gear=3.0, efficiency=.48,
                           max_rpm=11500, inertia=2.4e-6, grips=True,
                           source=f'{WIKI}, "Beylauncher LR": Takara Tomy string launcher from the Metal Fight 4D era with a switch for left or right spin, made for L-Drago and other left-spin beys.'),
    'light_launcher_burst': dict(label='Light Launcher (Burst)', kind='ripcord', spins=['right'], length=.22, radius=.0055, gear=2.7, efficiency=.52,
                                 max_rpm=10000, inertia=1.5e-6, grips=True,
                                 source=f'{WIKI}, "Light Launcher (Burst)": first Burst ripcord launcher (B-01 to B-04, 2015-07-18), right spin, standard winder with 5 rotations, grip and BeyLogger compatible. Length, gearing and rpm ceiling approximate.'),
    'light_launcher_burst_long': dict(label='Light Launcher (Burst) + Long Winder', kind='ripcord', spins=['right'], length=.265, radius=.0055, gear=2.7, efficiency=.52,
                                      max_rpm=11000, inertia=1.5e-6, grips=True,
                                      source=f'{WIKI}, "Light Launcher (Burst)": the Long Winder gives 6 rotations against the standard 5, so a longer pull. Values scaled from the standard winder.'),
    'light_launcher_lr_burst': dict(label='Light Launcher LR (Burst)', kind='ripcord', spins=['right', 'left'], length=.22, radius=.0055, gear=2.7, efficiency=.50,
                                    max_rpm=10000, inertia=1.6e-6, grips=True,
                                    source=f'{WIKI}, "Light Launcher LR (Burst)": ripcord launcher for either spin, first packed with B-86 Legend Spriggan 7 Merge (2017-07-01). Values approximate.'),
    'entry_launcher_burst': dict(label='Entry Launcher (Burst)', kind='ripcord', spins=['right'], length=.16, radius=.0050, gear=2.4, efficiency=.45,
                                 max_rpm=8000, inertia=1.3e-6, grips=False,
                                 source=f'{WIKI}, "Entry Launcher (Burst)": smaller right-spin ripcord launcher with a shorter ripcord and simpler mechanism, no accessory support. Values approximate.'),
    'beylauncher_lr_burst': dict(label='BeyLauncher LR (Burst, string)', kind='string', spins=['right', 'left'], length=.50, radius=.0090, gear=3.1, efficiency=.50,
                                 max_rpm=12500, inertia=2.3e-6, grips=True,
                                 source=f'{WIKI}, "BeyLauncher LR (Burst)": string launcher for either spin, Burst Evolution era (2017). Values approximate.'),
    'long_beylauncher': dict(label='Long BeyLauncher (Burst, string)', kind='string', spins=['right', 'left'], length=.60, radius=.0090, gear=3.1, efficiency=.50,
                             max_rpm=13500, inertia=2.4e-6, grips=True,
                             source=f'{WIKI}, "Long BeyLauncher": string launcher with a longer string, released 2018-09-22. Values approximate.'),
    'winder_launcher_x': dict(label='Winder Launcher (X)', kind='ripcord', spins=['right'], length=.22, radius=.0055, gear=2.7, efficiency=.52,
                              max_rpm=10500, inertia=1.5e-6, grips=True,
                              source=f'{WIKI}, "Winder Launcher": Beyblade X right-spin ripcord launcher, standard winder with 81 teeth, takes grips and the Beybattle Pass. Length scaled from the winder tooth count; gearing and rpm ceiling approximate.'),
    'winder_launcher_x_long': dict(label='Winder Launcher (X) + Long Winder', kind='ripcord', spins=['right'], length=.244, radius=.0055, gear=2.7, efficiency=.52,
                                   max_rpm=11000, inertia=1.5e-6, grips=True,
                                   source=f'{WIKI}, "Winder Launcher": Long Winder with 90 teeth against the standard 81. Length scaled by tooth count.'),
    'winder_launcher_l_x': dict(label='Winder Launcher L (X)', kind='ripcord', spins=['left'], length=.233, radius=.0055, gear=2.7, efficiency=.50,
                                max_rpm=10500, inertia=1.6e-6, grips=True,
                                source=f'{WIKI}, "Winder Launcher L": Beyblade X left-spin ripcord launcher; the Dragon Winder has 86 teeth. Length scaled by tooth count.'),
    'entry_launcher_x': dict(label='Entry Launcher (X)', kind='ripcord', spins=['right'], length=.16, radius=.0050, gear=2.4, efficiency=.50,
                             max_rpm=8500, inertia=1.1e-6, grips=False,
                             source=f'{WIKI}, "Entry Launcher (Beyblade X)": shortest winder in Beyblade X, no accessories; prongs fixed to the gear so they free spin easily. Values approximate.'),
    'hold_launcher_x': dict(label='Hold Launcher / Victory Grip Launcher (X)', kind='ripcord', spins=['right'], length=.244, radius=.0055, gear=2.7, efficiency=.52,
                            max_rpm=11000, inertia=1.5e-6, grips=False,
                            source=f'{WIKI}, "Hold Launcher": built-in grip, Long Winder with 90 teeth, only the Beybattle Pass attaches. Values approximate.'),
    'string_launcher_x': dict(label='String Launcher (X)', kind='string', spins=['right'], length=.50, radius=.0090, gear=3.1, efficiency=.50,
                              max_rpm=12500, inertia=2.3e-6, grips=True,
                              source=f'{WIKI}, "String Launcher (Beyblade X)": Beyblade X right-spin string launcher (BX-18 and set versions). Values approximate.'),
    'string_launcher_l_x': dict(label='String Launcher L (X)', kind='string', spins=['left'], length=.50, radius=.0090, gear=3.1, efficiency=.50,
                                max_rpm=12500, inertia=2.3e-6, grips=True,
                                source=f'{WIKI}, "String Launcher L": Beyblade X left-spin string launcher (BX-34, BX-47). Values approximate.'),
    'ripcord_launcher_burst': dict(label='Ripcord Launcher (Hasbro, Burst)', kind='ripcord', spins=['right'], length=.20, radius=.0055, gear=2.5, efficiency=.45,
                                   max_rpm=9000, inertia=1.5e-6, grips=True,
                                   source=f'{WIKI}, "Ripcord Launcher (Burst)": Hasbro ripcord launcher packed with every Burst Series starter. Values approximate.'),
}

GRIPS = {
    'none': dict(label='No grip', force=1.0, scatter=1.0, source='Bare launcher held by its handle.'),
    'launcher_grip': dict(label='Launcher Grip', force=1.12, scatter=.65,
                          source=f'{WIKI}, "Launcher Grip": Takara Tomy pistol grip that clips under Light Launcher, Light Launcher 2 and string launchers for a steadier, stronger pull.'),
    'grip_compass': dict(label='Launcher Grip + Angle Compass', force=1.12, scatter=.5,
                         source=f'{WIKI}, "Angle Compass": a tilt gauge that sits on the Launcher Grip so the blader can hold a repeatable launch angle.'),
}

PULLS = {'weak': dict(force=25.0, speed=2.5), 'normal': dict(force=45.0, speed=3.5), 'strong': dict(force=70.0, speed=4.6)}

TECHNIQUES = {
    'flat': dict(label='Flat launch', tilt=(0, 2.0), speed=(.1, .08), aim=(90, 25), radius=(.35, .06), rpm=1.0,
                 info='Launcher held level over the center. Little drift, most spin kept.'),
    'bank': dict(label='Banking shoot', tilt=(14, 4.0), speed=(.9, .25), aim=(110, 15), radius=(.45, .07), rpm=.95,
                 info='Launcher tilted toward the wall so the bey rides the tornado ridge in a fast flower pattern.'),
    'sliding': dict(label='Sliding shoot', tilt=(7, 3.0), speed=(1.3, .3), aim=(200, 20), radius=(.40, .08), rpm=.92,
                    info='Launcher dragged sideways during the pull so the bey lands already moving toward the opponent.'),
    'angled': dict(label='Power (angled) launch', tilt=(24, 6.0), speed=(.55, .2), aim=(160, 30), radius=(.30, .08), rpm=.97,
                   info='Steep downward launch that slams the bey in at an angle for an early hit.'),
}

KEYS = ('rpm', 'tilt', 'speed', 'aim', 'radius')


def pull_of(pull):
    if isinstance(pull, dict):
        return dict(PULLS['normal'], **pull)
    if isinstance(pull, (int, float)):
        return dict(force=float(pull), speed=PULLS['normal']['speed'] * math.sqrt(float(pull) / PULLS['normal']['force']))
    if pull not in PULLS:
        raise ValueError(f'unknown pull "{pull}". Options: {", ".join(PULLS)}, a force in N, or {{force, speed}}')
    return PULLS[pull]


def launch_rpm(launcher, Iz, pull='normal', grip='none'):
    L = LAUNCHERS[launcher]
    g = GRIPS[grip]
    p = pull_of(pull)
    w_hand = L['gear'] * p['speed'] / L['radius']
    w_energy = math.sqrt(2 * L['efficiency'] * p['force'] * g['force'] * L['length'] / (Iz * 1e-9 + L['inertia']))
    w_cap = L['max_rpm'] * 2 * math.pi / 60
    w = sum(x ** -6 for x in (w_hand, w_energy, w_cap)) ** (-1 / 6)
    return w * 60 / 2 / math.pi


def profile_of(la):
    pr = dict(la.get('profile') or {})
    if la.get('launcher'):
        pr.setdefault('launcher', la['launcher'])
    pr.setdefault('launcher', 'light_launcher_2')
    pr.setdefault('pull', 'normal'); pr.setdefault('technique', 'flat'); pr.setdefault('consistency', .7)
    pr.setdefault('grip', 'launcher_grip' if pr['consistency'] >= .5 else 'none')
    if pr['launcher'] not in LAUNCHERS:
        raise ValueError(f'unknown launcher "{pr["launcher"]}". Options: {", ".join(LAUNCHERS)}')
    if pr['technique'] not in TECHNIQUES:
        raise ValueError(f'unknown technique "{pr["technique"]}". Options: {", ".join(TECHNIQUES)}')
    if pr['grip'] not in GRIPS:
        raise ValueError(f'unknown grip "{pr["grip"]}". Options: {", ".join(GRIPS)}')
    return pr


def resolve(la, Iz, seed=0, i=0, R=200.0, n=2, spin='right'):
    if not la or not (la.get('profile') or la.get('launcher')):
        return la
    pr = profile_of(la)
    L, T = LAUNCHERS[pr['launcher']], TECHNIQUES[pr['technique']]
    sp = la.get('spin') or spin
    if sp not in L['spins']:
        raise ValueError(f'{L["label"]} only launches {" or ".join(L["spins"])} spin')
    z = np.random.default_rng([int(seed), int(i), 4242]).standard_normal(5)
    c = min(max(float(pr['consistency']), 0.0), 1.0)
    k = (1.6 - 1.4 * c) * GRIPS[pr['grip']]['scatter']
    rpm = launch_rpm(pr['launcher'], Iz, pr['pull'], pr['grip']) * T['rpm'] * (1 + .08 * k * z[0])
    out = dict(rpm=round(min(max(rpm, 1000), L['max_rpm'])),
               tilt=round(abs(T['tilt'][0] + T['tilt'][1] * k * z[1]), 2),
               speed=round(max(T['speed'][0] + T['speed'][1] * k * z[2], 0), 3),
               aim=round(T['aim'][0] + T['aim'][1] * k * z[3], 1),
               radius=round(abs((T['radius'][0] if n > 1 else 0) + T['radius'][1] * k * z[4] * (1 if n > 1 else .3)) * R, 1))
    rest = {x: v for x, v in la.items() if x not in ('profile', 'launcher')}
    return {**out, 'spin': sp, **rest}


def catalog():
    return dict(launchers=LAUNCHERS, grips=GRIPS, pulls=PULLS, techniques=TECHNIQUES,
                profile=dict(launcher='light_launcher_2', pull='normal', technique='flat', consistency=.7, grip='launcher_grip'))


def wilson(k, n, z=1.96):
    if n == 0:
        return [0.0, 1.0]
    p = k / n
    d = 1 + z * z / n
    m = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [max(0.0, m - h), min(1.0, m + h)]
