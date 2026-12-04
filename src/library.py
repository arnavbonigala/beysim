import json, math
import numpy as np
import trimesh

MATERIALS = {
    'tungsten':  dict(density=17.0, friction=.30, E=340, metal=True,  process='binder_jet', yield_mpa=750, brittle=False, label='Tungsten heavy alloy (W-Ni-Cu)'),
    'steel':     dict(density=7.80, friction=.30, E=200, metal=True,  process='lpbf', yield_mpa=450, brittle=False, label='Stainless steel (17-4PH / 316L)'),
    'maraging':  dict(density=8.00, friction=.30, E=190, metal=True,  process='lpbf', yield_mpa=1800, brittle=False, label='Maraging steel'),
    'titanium':  dict(density=4.43, friction=.35, E=114, metal=True,  process='lpbf', yield_mpa=880, brittle=False, label='Titanium Ti-6Al-4V'),
    'aluminum':  dict(density=2.68, friction=.40, E=70,  metal=True,  process='lpbf', yield_mpa=275, brittle=False, label='Aluminum AlSi10Mg'),
    'zinc':      dict(density=6.60, friction=.30, E=96,  metal=True,  process='die_cast', yield_mpa=210, brittle=False, label='Zinc alloy (die-cast, stock metal wheels)'),
    'brass':     dict(density=8.50, friction=.30, E=100, metal=True,  process='machined', yield_mpa=250, brittle=False, label='Brass'),
    'dlc_steel': dict(density=7.80, friction=.10, E=200, metal=True,  process='lpbf', yield_mpa=450, brittle=False, label='Steel with DLC coating'),
    'ceramic':   dict(density=3.20, friction=.15, E=310, metal=False, process='bought', yield_mpa=800, brittle=True, label='Silicon nitride ceramic'),
    'pom':       dict(density=1.41, friction=.35, E=3,   metal=False, process='machined', yield_mpa=65, brittle=False, label='POM (Delrin)'),
    'abs':       dict(density=1.05, friction=.40, E=2.3, metal=False, process='injection', yield_mpa=40, brittle=False, label='ABS (stock plastic parts)'),
    'pc':        dict(density=1.20, friction=.40, E=2.4, metal=False, process='sla', yield_mpa=60, brittle=False, label='Polycarbonate (clear)'),
    'nylon':     dict(density=1.14, friction=.40, E=2.5, metal=False, process='sls', yield_mpa=50, brittle=False, label='Nylon PA12'),
    'pla':       dict(density=1.24, friction=.35, E=3.5, metal=False, process='fdm', yield_mpa=50, brittle=True, label='PLA (FDM print)'),
    'petg':      dict(density=1.27, friction=.40, E=2.1, metal=False, process='fdm', yield_mpa=50, brittle=False, label='PETG (FDM print)'),
    'resin':     dict(density=1.18, friction=.40, E=2.5, metal=False, process='sla', yield_mpa=45, brittle=True, label='SLA resin'),
    'rubber':    dict(density=1.20, friction=.90, E=.05, metal=False, process='cast', yield_mpa=15, brittle=False, label='Rubber / urethane'),
}

_PIN = 'Archard k = K x H from typical published pin-on-disc specific wear rates K (mm³/N·m) and indentation hardness H; order of magnitude, calibrate against real worn tips: '
WEAR = {
    'pom':    dict(wear_k=3e-7, hardness_mpa=150, wear_source=_PIN + 'POM K about 2e-6, ball indentation hardness about 150 MPa (acetal datasheets, ISO 2039-1)'),
    'abs':    dict(wear_k=1e-6, hardness_mpa=100, wear_source=_PIN + 'ABS K about 1e-5, ball indentation hardness about 100 MPa'),
    'pc':     dict(wear_k=3.3e-6, hardness_mpa=110, wear_source=_PIN + 'polycarbonate K about 3e-5, ball indentation hardness about 110 MPa'),
    'nylon':  dict(wear_k=4e-7, hardness_mpa=100, wear_source=_PIN + 'PA12 K about 4e-6, ball indentation hardness about 100 MPa'),
    'pla':    dict(wear_k=1.5e-6, hardness_mpa=120, wear_source=_PIN + 'FDM PLA K about 1e-5, hardness about 120 MPa'),
    'petg':   dict(wear_k=1.5e-6, hardness_mpa=90, wear_source=_PIN + 'FDM PETG K about 1.5e-5, hardness about 90 MPa'),
    'resin':  dict(wear_k=2e-6, hardness_mpa=120, wear_source=_PIN + 'SLA acrylate resin K about 1.5e-5, hardness about 120 MPa'),
    'rubber': dict(wear_k=2.5e-7, hardness_mpa=5, grip_loss=.3, wear_source=_PIN + 'rubber on smooth plastic K about 5e-5, indentation hardness about 5 MPa (Shore A 70); grip loss of 30% per mm worn is an estimate of surface glazing'),
    'steel':  dict(wear_k=2e-8, hardness_mpa=2000, wear_source=_PIN + 'steel on a polymer counterface K about 1e-8 (mild-wear range, Rabinowicz, Friction and Wear of Materials), hardness about 2 GPa'),
    'zinc':   dict(wear_k=5e-8, hardness_mpa=900, wear_source=_PIN + 'zinc alloy on polymer K about 5e-8 (mild-wear range), Brinell about 90 HB'),
    'brass':  dict(wear_k=5e-8, hardness_mpa=1000, wear_source=_PIN + 'brass on polymer K about 5e-8 (mild-wear range), Brinell about 100 HB'),
    'ceramic': dict(wear_k=1e-9, hardness_mpa=15000, wear_source='silicon nitride: hardness about 15 GPa, negligible wear against plastic'),
}
for _m in ('tungsten', 'maraging', 'titanium', 'aluminum', 'dlc_steel'):
    WEAR[_m] = dict(WEAR['steel'], hardness_mpa={'tungsten': 3000, 'maraging': 5000, 'titanium': 3300, 'aluminum': 1000, 'dlc_steel': 20000}[_m])
for _m, _w in WEAR.items():
    MATERIALS[_m].update(_w)

PROCESSES = {
    'lpbf':       dict(label='Metal laser powder bed (LPBF)', min_wall=.4, good_wall=.8, overhang=45, powder=True),
    'binder_jet': dict(label='Metal binder jetting', min_wall=1.0, good_wall=1.5, overhang=90, powder=True),
    'sla':        dict(label='Resin SLA', min_wall=.6, good_wall=1.0, overhang=30, powder=False),
    'sls':        dict(label='Nylon SLS', min_wall=.7, good_wall=1.2, overhang=90, powder=True),
    'fdm':        dict(label='FDM', min_wall=.8, good_wall=1.2, overhang=45, powder=False),
    'machined':   dict(label='CNC machined', min_wall=.5, good_wall=1.0, overhang=None, powder=False),
    'die_cast':   dict(label='Die-cast (stock)', min_wall=None, good_wall=None, overhang=None, powder=False),
    'injection':  dict(label='Injection molded (stock)', min_wall=None, good_wall=None, overhang=None, powder=False),
    'cast':       dict(label='Cast', min_wall=None, good_wall=None, overhang=None, powder=False),
    'bought':     dict(label='Bought part', min_wall=None, good_wall=None, overhang=None, powder=False),
}

RULESETS = {
    'team':  dict(label='Team class: 45 mm, 100 g', max_diameter=45.0, max_mass=100.0, max_height=None, min_mass=None),
    'metal': dict(label='Stock-style: 50 mm, 70 g', max_diameter=50.0, max_mass=70.0, max_height=None, min_mass=None),
    'burst': dict(label='Burst: no size or mass limits', max_diameter=None, max_mass=None, max_height=None, min_mass=None),
    'x': dict(label='Beyblade X: no size or mass limits', max_diameter=None, max_mass=None, max_height=None, min_mass=None),
    'open':  dict(label='Open: no limits', max_diameter=None, max_mass=None, max_height=None, min_mass=None),
}

STADIUMS = {
    'classic':  dict(label='Classic bowl, no pockets', shape='bowl', radius=200, depth=30, wall=30, pockets=0, pocket_width=40, grip=1.0),
    'attack':   dict(label='Attack stadium: steep cone, 3 pockets', shape='cone', radius=200, depth=40, wall=30, pockets=3, pocket_width=35, grip=1.0),
    'stamina':  dict(label='Stamina stadium: shallow bowl', shape='bowl', radius=220, depth=18, wall=30, pockets=0, pocket_width=40, grip=1.0),
    'flat':     dict(label='Flat floor with curved edge', shape='flat', radius=200, depth=30, wall=30, pockets=0, pocket_width=40, grip=1.0),
    'grippy':   dict(label='Classic bowl, worn and grippy', shape='bowl', radius=200, depth=30, wall=30, pockets=0, pocket_width=40, grip=1.6),
    'bb10':     dict(label='BB-10 Attack Type BeyStadium (Takara Tomy, Metal Fight)', shape='profile', radius=170, depth=30, wall=30, pockets=3, pocket_width=45, grip=1.0,
                     profile=[[0, 0], [60, 2], [110, 7], [125, 11], [150, 19], [170, 30]], ridge=dict(r=125, height=2.5, width=8),
                     source='beyblade.fandom.com/wiki/Beystadium_Attack_Type_(Metal_Series): 34 cm diameter, 25 cm tornado ridge diameter, 3 cm depth, about 30 deg outer slope, 15.5 cm walls alternating with 15 cm exits. Ridge height and profile shape approximate.'),
    'burst_standard': dict(label='B-09 Beystadium Standard Type (Takara Tomy, Burst)', shape='profile', radius=180, depth=32, wall=30, pockets=3, pocket_width=50, grip=1.0,
                           profile=[[0, 0], [60, 2], [115, 8], [135, 13], [160, 22], [180, 32]], ridge=dict(r=135, height=2.5, width=8),
                           source='beyblade.fandom.com/wiki/Beystadium_Standard_Type_(Burst): WBBA tournament standard 2015-07-18 to 2020-11-14, three exits. Dimensions and profile approximate.'),
    'burst_db': dict(label='Beystadium DB Standard Type (Takara Tomy, Burst DB and BU)', shape='profile', radius=200, depth=32, wall=30, pockets=2, pocket_width=55, grip=1.0,
                     profile=[[0, 0], [70, 2], [130, 8], [150, 13], [180, 22], [200, 32]], ridge=[dict(r=150, height=2.5, width=8), dict(r=60, height=1.5, width=6)],
                     source='beyblade.fandom.com/wiki/Beystadium_DB_Standard_Type: tournament standard from 2021-04-24, 125 percent larger battle area than the Standard Type, two exits instead of three, a secondary ridge in the center. Dimensions approximate.'),
    'burst_fence': dict(label='Burst Beystadium with spiked fences (Takara Tomy, Burst)', shape='profile', radius=180, depth=32, wall=30, pockets=3, pocket_width=50, grip=1.0,
                        profile=[[0, 0], [60, 2], [115, 8], [135, 13], [160, 22], [180, 32]], ridge=dict(r=135, height=2.5, width=8), bumps=dict(n=6, r=150, height=6, width=10),
                        source='beyblade.fandom.com/wiki/Burst_Beystadium: spiked fences that can be rearranged, made to raise burst finishes. Fences modeled as six bumps at 150 mm; size approximate.'),
    'xtreme': dict(label='BX-10 Xtreme Stadium (Takara Tomy, Beyblade X)', shape='profile', radius=182.5, depth=16, wall=30, pockets=3, pocket_width=40, grip=1.0,
                   profile=[[0, 0], [70, 1], [105, 4], [140, 8], [170, 13], [182.5, 16]], ridge=dict(r=105, height=1.0, width=8),
                   pocket_at=[[270, 60], [210, 38], [330, 38]],
                   rail=dict(r=165.0, gaps=[[270, 60], [210, 38], [330, 38]]),
                   zones=[dict(angle=270, width=60, kind='xtreme'), dict(angle=210, width=38, kind='over'), dict(angle=330, width=38, kind='over')],
                   source='beyblade.fandom.com/wiki/Xtreme_Stadium: 36.5 cm battle zone, 21 cm tornado ridge, three exits on one side (two 12 cm corner Over Zones, one 19 cm central Xtreme Zone), Xtreme Line gear rail around the rest of the edge. Exit arcs computed at the battle zone radius. The rail sits 17.5 mm inside the battle zone edge so a 23 mm blade overhangs it, as on the real stadium; rail radius and floor profile approximate.'),
    'bb46':     dict(label='BB-46 Standard Type BeyStadium (Takara Tomy, Metal Fight)', shape='bowl', radius=165, depth=25, wall=30, pockets=0, pocket_width=40, grip=1.0,
                     source='beysandbricks.com/takara-tomy-metal-fusion-beyblade-standard-type-beystadium-bb-46: about 13 in (33 cm) play surface. Depth and curve approximate.'),
    'rip_grind': dict(label='Rip Grind BeyStadium (Hasbro, Metal Fury)', shape='bowl', radius=207, depth=35, wall=40, pockets=0, pocket_width=40, grip=1.0,
                      ridge=dict(r=87.5, height=3, width=10),
                      source='beyblade.fandom.com/wiki/Rip_Grind_Beystadium: 41.5 cm shortest diameter (50.5 cm longest, modeled round on the short axis), 17.5 cm tornado ridge diameter. Depth and ridge height approximate.'),
    'lightning_force': dict(label='Lightning Force BeyStadium (Hasbro, Metal Fusion)', shape='bowl', radius=180, depth=40, wall=50, pockets=0, pocket_width=40, grip=1.0,
                            ridge=dict(r=120, height=2, width=8),
                            source='entertainmentearth.com/product/beyblade-metal-fusion-lightning-force-beystadium/hy21355: 21 x 15 x 4.5 in overall. Bowl sized from the 15 in short side; ridge placement approximate.'),
}


def P(name, default, lo=None, hi=None, unit='mm', help='', options=None):
    return dict(name=name, default=default, min=lo, max=hi, unit=unit, help=help, options=options)


def rev(profile, n=96):
    pts = [tuple(p) for p in profile]
    if pts[0][0] > 0 and pts[0] != pts[-1]:
        pts.append(pts[0])
    return trimesh.creation.revolve(np.array(pts, float), sections=n)


def tip(shape='sharp', height=6.0, body_r=3.5, contact_r=0.5, flat_r=0.0, cone_h=3.0):
    rc = contact_r
    pts = [(0, 0)]
    if flat_r > 0:
        pts.append((flat_r, 0))
    for phi in np.linspace(0, math.pi / 2, 16)[1:]:
        r, z = flat_r + rc * math.sin(phi), rc - rc * math.cos(phi)
        if r >= body_r or z >= cone_h:
            break
        pts.append((r, z))
    pts += [(body_r, max(cone_h, pts[-1][1] + .05)), (body_r, height), (0, height)]
    return rev(pts)


TIP_SHAPES = {
    'sharp':      dict(contact_r=.4, flat_r=0, cone_h=3.0),
    'ball':       dict(contact_r=2.5, flat_r=0, cone_h=2.5),
    'wide_ball':  dict(contact_r=6.0, flat_r=0, cone_h=2.0),
    'semi_flat':  dict(contact_r=1.2, flat_r=1.0, cone_h=2.0),
    'flat':       dict(contact_r=.5, flat_r=2.5, cone_h=1.5),
    'wide_flat':  dict(contact_r=.6, flat_r=4.0, cone_h=1.5),
}


def track(height=10.5, shaft_r=4.0, base_r=6.0, wing_r=0.0, wing_h=1.5, wing_z=5.0):
    pts = [(0, 0), (base_r, 0), (base_r, 1.5), (shaft_r, 2.5)]
    if wing_r > shaft_r:
        pts += [(shaft_r, wing_z), (wing_r, wing_z), (wing_r, wing_z + wing_h), (shaft_r, wing_z + wing_h)]
    pts += [(shaft_r, height), (0, height)]
    return rev(pts)


def wheel(style='smash', r_in=6.0, r_out=19.0, height=7.0, lip=4.0, web=3.0, blades=3, blade_len=3.0, blade_w=6.0, blade_h=0.0):
    web = min(web, height)
    m = rev([(r_in, 0), (r_out, 0), (r_out, height), (r_out - lip, height), (r_out - lip, web), (r_in, web)])
    bh = blade_h or height
    extra = []
    for k in range(int(blades) if style != 'smooth' else 0):
        a = 2 * math.pi * k / blades
        if style == 'smash':
            b = trimesh.creation.box([blade_len, blade_w, bh])
        elif style == 'upper':
            b = trimesh.creation.box([blade_len, blade_w, bh])
            b.vertices[b.vertices[:, 0] > 0, 2] = np.where(b.vertices[b.vertices[:, 0] > 0, 2] > 0, -bh / 2 + .6, b.vertices[b.vertices[:, 0] > 0, 2])
        else:
            b = trimesh.creation.cylinder(blade_len / 2 + .01, bh, sections=24)
        b.apply_translation([r_out + blade_len / 2, 0, bh / 2])
        b.apply_transform(trimesh.transformations.rotation_matrix(a, [0, 0, 1]))
        extra.append(b)
    return trimesh.util.concatenate([m] + extra)


def ring(r_in=6.0, r_out=17.0, height=4.0, wings=0, wing_len=2.5, wing_w=5.0):
    m = rev([(r_in, 0), (r_out, 0), (r_out, height), (r_in, height)])
    extra = []
    for k in range(int(wings)):
        b = trimesh.creation.box([wing_len, wing_w, height])
        b.apply_translation([r_out + wing_len / 2, 0, height / 2])
        b.apply_transform(trimesh.transformations.rotation_matrix(2 * math.pi * k / wings, [0, 0, 1]))
        extra.append(b)
    return trimesh.util.concatenate([m] + extra)


def face(r=8.0, height=4.0, dome=1.5):
    return rev([(0, 0), (r, 0), (r, height - dome), (r * .6, height), (0, height)])


def disc(r_in=0.0, r_out=10.0, height=2.0):
    if r_in <= 0:
        return rev([(0, 0), (r_out, 0), (r_out, height), (0, height)])
    return rev([(r_in, 0), (r_out, 0), (r_out, height), (r_in, height)])


def revolve(profile='0,0 10,0 10,2 0,2'):
    pts = [tuple(float(v) for v in p.split(',')) for p in profile.split()]
    return rev(pts)


def core(post_r=3.0, post_len=20.0, puck_r=7.0, puck_h=5.0):
    post = trimesh.creation.cylinder(post_r, post_len - puck_h, sections=48)
    post.apply_translation([0, 0, (post_len - puck_h) / 2])
    puck = trimesh.creation.cylinder(puck_r, puck_h, sections=48)
    puck.apply_translation([0, 0, post_len - puck_h / 2])
    return trimesh.util.concatenate([post, puck])


def blades(count=3, r=19.0, length=3.5, width=5.0, height=5.0, shape='box', slope=0.0, twist=0.0, phase=0.0):
    out = []
    for k in range(int(count)):
        if shape == 'round':
            b = trimesh.creation.cylinder(min(length, width) / 2, height, sections=24)
        elif shape == 'spike':
            b = trimesh.creation.cone(min(width, height) / 2, length, sections=24)
            b.apply_transform(trimesh.transformations.rotation_matrix(math.pi / 2, [0, 1, 0]))
            b.apply_translation([-length / 2, 0, 0])
        else:
            b = trimesh.creation.box([length, width, height])
            if shape == 'wedge':
                v = b.vertices.copy()
                v[(v[:, 0] > 0) & (v[:, 2] > 0), 2] = -height / 2 + min(.6, height / 3)
                b = trimesh.Trimesh(v, b.faces)
        b.apply_translation([0, 0, height / 2])
        if slope:
            b.apply_transform(trimesh.transformations.rotation_matrix(math.radians(-slope), [0, 1, 0], [-length / 2, 0, height / 2]))
        if twist:
            b.apply_transform(trimesh.transformations.rotation_matrix(math.radians(twist), [0, 0, 1]))
        b.apply_translation([r + length / 2, 0, 0])
        b.apply_transform(trimesh.transformations.rotation_matrix(math.radians(phase) + 2 * math.pi * k / count, [0, 0, 1]))
        out.append(b)
    return trimesh.util.concatenate(out)


def counterweight(r=15.0, angle=0.0, z=5.0, dia=3.0, height=1.0):
    m = trimesh.creation.cylinder(dia / 2, height, sections=32)
    a = math.radians(angle)
    m.apply_translation([r * math.cos(a), r * math.sin(a), z])
    return m


TEMPLATES = {
    'tip': dict(fn=tip, slot=0, material='pom', role='tip', label='Tip / performance tip', params=[
        P('shape', 'sharp', unit='', options=list(TIP_SHAPES), help='Contact shape. Sets sensible contact and flat sizes.'),
        P('height', 6.0, 2, 20, help='Total tip height'),
        P('body_r', 3.5, 1, 10, help='Tip body radius'),
        P('contact_r', None, .1, 12, help='Radius of the rounded contact (blank: from shape)'),
        P('flat_r', None, 0, 8, help='Radius of the flat area at the bottom (blank: from shape)'),
        P('cone_h', None, .5, 10, help='Height of the contact taper (blank: from shape)'),
    ]),
    'tip_profile': dict(fn=lambda profile='0,0 1,0.2 3.5,3 3.5,6 0,6': revolve(profile), slot=0, material='pom', role='tip', label='Custom tip from a drawn profile', params=[
        P('profile', '0,0 1,0.2 3.5,3 3.5,6 0,6', unit='', help='r,z points in mm from the bottom center up to the top center. Any shape you like.'),
    ]),
    'track': dict(fn=track, slot=1, material='abs', label='Track / spin track', params=[
        P('height', 10.5, 3, 40, help='Track height (a 105 track is 10.5 mm)'),
        P('shaft_r', 4.0, 2, 10), P('base_r', 6.0, 2, 12),
        P('wing_r', 0.0, 0, 22, help='Radius of a defense ring or wing (0 for none)'),
        P('wing_h', 1.5, .5, 8), P('wing_z', 5.0, 0, 30),
    ]),
    'wheel': dict(fn=wheel, slot=2, material='zinc', label='Metal / fusion wheel', params=[
        P('style', 'smash', unit='', options=['smooth', 'smash', 'upper', 'bumps'], help='Smooth for stamina, smash or upper for attack, bumps for defense'),
        P('r_in', 6.0, 2, 15), P('r_out', 19.0, 8, 25, help='Ring outer radius, before blades'),
        P('height', 7.0, 2, 20), P('lip', 4.0, .5, 15, help='Radial width of the full-height outer lip'),
        P('web', 3.0, .5, 20, help='Thickness of the inner web'),
        P('blades', 3, 0, 12, unit='', help='Number of blades or bumps'),
        P('blade_len', 3.0, .5, 8, help='How far blades stick out past the ring'),
        P('blade_w', 6.0, 1, 15), P('blade_h', 0.0, 0, 20, help='Blade height (0: same as ring)'),
    ]),
    'ring': dict(fn=ring, slot=3, material='pc', label='Clear wheel / energy ring', params=[
        P('r_in', 6.0, 2, 15), P('r_out', 17.0, 6, 25), P('height', 4.0, 1, 12),
        P('wings', 0, 0, 8, unit=''), P('wing_len', 2.5, .5, 8), P('wing_w', 5.0, 1, 12),
    ]),
    'face': dict(fn=face, slot=4, material='abs', label='Face bolt', params=[
        P('r', 8.0, 3, 15), P('height', 4.0, 1, 12), P('dome', 1.5, 0, 6),
    ]),
    'blades': dict(fn=blades, slot=None, material='steel', label='Blades, bumps or spikes around a radius', params=[
        P('count', 3, 1, 16, unit=''), P('r', 19.0, 2, 25, help='Radius where the blades start'),
        P('length', 3.5, .5, 15, help='How far each blade sticks out'), P('width', 5.0, .5, 20), P('height', 5.0, .3, 20),
        P('shape', 'box', unit='', options=['box', 'wedge', 'round', 'spike'], help='Wedge slopes down to the outside, like an upper attack blade'),
        P('slope', 0.0, -60, 60, unit='deg', help='Tilt the blade down (positive) or up (negative)'),
        P('twist', 0.0, -80, 80, unit='deg', help='Angle the hitting face'),
        P('phase', 0.0, 0, 360, unit='deg', help='Rotate the whole set'),
    ]),
    'core': dict(fn=core, slot=None, material='steel', label='Smart Core (post + electronics puck)', params=[
        P('post_r', 3.0, 1, 6), P('post_len', 20.0, 5, 40), P('puck_r', 7.0, 2, 15), P('puck_h', 5.0, 1, 12),
    ]),
    'disc': dict(fn=disc, slot=None, material='steel', label='Disc or ring', params=[
        P('r_in', 0.0, 0, 25), P('r_out', 10.0, 1, 25), P('height', 2.0, .2, 20),
    ]),
    'counterweight': dict(fn=counterweight, slot=None, material='tungsten', label='Balance counterweight (from the balance tool)', params=[
        P('r', 15.0, 0, 25, help='Distance from the spin axis'), P('angle', 0.0, 0, 360, unit='deg', help='Counterclockwise from +X, seen from above'),
        P('z', 5.0, 0, 60, help='Height of the weight center'), P('dia', 3.0, .5, 10), P('height', 1.0, .1, 10),
    ]),
    'revolve': dict(fn=revolve, slot=None, material='steel', label='Custom revolved profile', params=[
        P('profile', '0,0 10,0 10,2 0,2', unit='', help='r,z points in mm, space separated, from the axis round to the axis'),
    ]),
}


def make(name, params=None):
    t = TEMPLATES[name]
    kw = {p['name']: p['default'] for p in t['params']}
    kw.update({k: v for k, v in (params or {}).items() if v is not None and v != ''})
    if name == 'tip':
        for k, v in TIP_SHAPES[kw['shape']].items():
            if kw.get(k) is None:
                kw[k] = v
    return t['fn'](**kw)


def _stock(name, wheel_kw, tip_kw, track_h, masses, spin='right', wing=0.0):
    return dict(name=name, spin=spin, rules='metal', launch=dict(style='attack' if wheel_kw.get('style') in ('smash', 'upper') else 'stamina'), parts={
        'tip': dict(template='tip', params=tip_kw, material='rubber' if tip_kw.get('rubber') else 'pom', mass=masses[0]),
        'track': dict(template='track', params=dict(height=track_h, wing_r=wing), material='abs', mass=masses[1]),
        'wheel': dict(template='wheel', params=wheel_kw, material='zinc', mass=masses[2]),
        'ring': dict(template='ring', params=dict(wings=3 if wheel_kw.get('style') != 'smooth' else 0), material='pc', mass=masses[3]),
        'face': dict(template='face', material='abs', mass=masses[4]),
    })


def _strip(d):
    for p in d['parts'].values():
        p['params'] = {k: v for k, v in p.get('params', {}).items() if k != 'rubber'}
    return d


PRESETS = {
    'stock-attack': _strip(_stock('Stock Attack', dict(style='smash', blades=3, blade_len=3.5), dict(shape='flat', rubber=True), 8.5, [.8, 1.2, 33, 3, 1.5])),
    'stock-upper': _strip(_stock('Stock Upper Attack', dict(style='upper', blades=3, blade_len=3.5), dict(shape='flat'), 10.0, [.7, 1.3, 34, 3, 1.5])),
    'stock-defense': _strip(_stock('Stock Defense', dict(style='bumps', blades=6, blade_len=3, r_out=19), dict(shape='wide_ball'), 10.0, [.9, 1.5, 38, 3, 1.5], wing=0)),
    'stock-stamina': _strip(_stock('Stock Stamina', dict(style='smooth', r_out=21.5, lip=5), dict(shape='sharp'), 14.5, [.6, 2.2, 36, 3, 1.5], spin='left', wing=19)),
    'stock-balance': _strip(_stock('Stock Balance', dict(style='bumps', blades=4, blade_len=2.5, r_out=20), dict(shape='semi_flat'), 10.0, [.7, 1.3, 35, 3, 1.5])),
}


def _variant(base, name, spin=None, **parts):
    d = json.loads(json.dumps(PRESETS[base]))
    d['name'] = name
    if spin:
        d['spin'] = spin
    for k, v in parts.items():
        if v is None:
            d['parts'].pop(k, None)
        else:
            d['parts'][k] = v
    return d


PRESETS.update({
    'stock-hybrid': _variant('stock-attack', 'Stock 4D Hybrid', wheel=None,
                             core_wheel=dict(template='wheel', params=dict(style='smooth', r_in=6, r_out=15, height=6, lip=3, web=3), material='zinc', mass=18),
                             frame=dict(template='wheel', params=dict(style='smash', r_in=15, r_out=19.5, height=4, lip=4.5, web=4, blades=4, blade_len=2.5), material='zinc', mass=20, attach='core_wheel', offset=[0, 0, 1])),
    'stock-bearing': _variant('stock-stamina', 'Stock Bearing Stamina',
                              tip=dict(template='tip', params=dict(shape='sharp'), material='pom', mass=.8,
                                       joint=dict(type='bearing'))),
    'stock-mode-change': _variant('stock-balance', 'Stock Mode Change (sharp to flat)',
                                  tip=dict(template='tip', params=dict(shape='sharp', height=6.5), material='pom', mass=.5),
                                  tip_flat=dict(template='disc', params=dict(r_in=4.2, r_out=6.5, height=1.5), material='pom', mass=.3, role='tip',
                                                attach='tip', offset=[0, 0, 1.2], joint=dict(type='slide', axis=[0, 0, 1], throw=-1.3), action='toggle', trigger=dict(below_rpm=3500))),
    'stock-wing-defense': _variant('stock-defense', 'Stock Free-Wing Defense',
                                   wings=dict(template='ring', params=dict(r_in=6.5, r_out=17, height=1.6, wings=4, wing_len=3, wing_w=6), material='abs', mass=1.2,
                                              attach='track', offset=[0, 0, 2.5], joint=dict(type='free_spin'))),
    'stock-rubber-attack': _variant('stock-attack', 'Stock Rubber Attack',
                                    tip=dict(template='tip', params=dict(shape='wide_flat'), material='rubber', mass=.9),
                                    bumper=dict(template='ring', params=dict(r_in=19, r_out=21, height=2, wings=0), material='rubber', mass=1.0, attach='wheel', offset=[0, 0, 2.5])),
})
