"""Generators/validators for the per-car ini files that must stay consistent with body.bgm.

lights.ini  every light entry needs a dummy (Position/Orientation) and a material with the same name inside body.bgm,
            entries whose dummy or material is missing are dropped (and reported) instead of crashing the game.
panels.ini  every detachable model (door/hood/trunk/exhaust/licenseplate/part_*) needs a block; the game crashes without it.
            Missing blocks are added with typical values, `parent` pointing to a missing model is removed.
The flare 'Mapping' numbers are kept at the stock defaults (their meaning is not confirmed), and are exposed in LIGHT_DEFAULTS.
"""
import re

TOGGLE = {'off': 'TOGGLE_OFF', 'brake': 'TOGGLE_BRAKE', 'reverse': 'TOGGLE_REVERSE'}
# name -> (toggle, size w,h, sharpness, minalpha, maxalpha, mapping, damage speeds)   (values copied from the stock lights.ini)
LIGHT_DEFAULTS = {
    'light_brake_l':   ('brake',   (0.25, 0.20), 3.5, 0.15, 0.50, (0.00, 0.50, 0.50, 1.00)),
    'light_brake_r':   ('brake',   (0.25, 0.20), 3.5, 0.15, 0.50, (0.00, 0.50, 0.50, 1.00)),
    'light_front_l':   ('off',     (0.25, 0.25), 4.0, 0.05, 0.35, (0.50, 0.50, 0.00, 0.00)),
    'light_front_l_2': ('off',     (0.25, 0.25), 4.0, 0.05, 0.35, (0.50, 0.50, 0.00, 0.00)),
    'light_front_r':   ('off',     (0.25, 0.25), 4.0, 0.05, 0.35, (0.50, 0.50, 0.00, 0.00)),
    'light_front_r_2': ('off',     (0.25, 0.25), 4.0, 0.05, 0.35, (0.50, 0.50, 0.00, 0.00)),
    'light_reverse_l': ('reverse', (0.15, 0.15), 3.5, 0.10, 0.50, (0.50, 0.50, 0.00, 0.00)),
    'light_reverse_r': ('reverse', (0.15, 0.15), 3.5, 0.10, 0.50, (0.50, 0.50, 0.00, 0.00)),
}
ORDER = list(LIGHT_DEFAULTS)


def write_lights(path, bgm, overrides=None):
    """overrides: {light name: dict(size=(w,h), mapping=(a,b,c,d), ...)}; returns list of warnings."""
    dummies = {o.name1 for o in bgm.objects}; mats = {m.name for m in bgm.materials}
    warn, blocks = [], []
    for nm in ORDER:
        if nm not in dummies: warn.append('lights.ini: %s skipped, dummy missing in body.bgm' % nm); continue
        if nm not in mats: warn.append('lights.ini: %s skipped, material missing in body.bgm' % nm); continue
        tg, size, sh, mn, mx, mp = LIGHT_DEFAULTS[nm]
        o = (overrides or {}).get(nm, {})
        size = o.get('size', size); mp = o.get('mapping', mp)
        blocks.append((nm, tg, size, sh, mn, mx, mp))
    L = ['TOGGLE_OFF\t\t= 0', 'TOGGLE_BRAKE\t\t= 1', 'TOGGLE_REVERSE\t\t= 2', '', '#### number of lights in car ###',
         'Count = %d' % len(blocks), '### light definitions ##########', 'Lights = {']
    for i, (nm, tg, size, sh, mn, mx, mp) in enumerate(blocks, 1):
        L += ['\t[%d] = {' % i, '\t\tPosition\t=\t"%s",' % nm, '\t\tDamageSpeed\t=\t{ 10.0, 25.0 },',
              '\t\tMaterial\t=\t"%s",' % nm, '\t\tNumFlares\t=\t1,', '\t\tFlares = {', '\t\t\t[1] = {',
              '\t\t\t\tOrientation\t= "%s",' % nm,
              '\t\t\t\tMapping\t\t= {%.2f, %.2f, %.2f, %.2f},' % tuple(mp),
              '\t\t\t\tSize\t\t= {%.2f, %.2f},' % tuple(size),
              '\t\t\t\tSharpness\t= %.1f,' % sh, '\t\t\t\tMinAlpha\t= %.2f,' % mn, '\t\t\t\tMaxAlpha\t= %.2f,' % mx,
              '\t\t\t\tToggle\t\t= %s,' % TOGGLE[tg], '\t\t\t},', '\t\t},', '\t},', '']
    L.append('}')
    open(path, 'w').write('\n'.join(L) + '\n')
    return warn


NEEDS = ('door_l', 'door_r', 'hood', 'trunk', 'exhaust_l', 'exhaust_r', 'licenseplate_front', 'licenseplate_rear')


def needs_panel(name):
    return name.startswith('part_') or name in NEEDS


def default_block(name):
    rel = 60.0
    if any(k in name for k in ('bumper', 'fender')): rel = 200.0
    elif 'hood' == name: rel = 400.0
    elif any(k in name for k in ('door',)): rel = 90.0
    elif any(k in name for k in ('mirror', 'light', 'visor', 'spoiler', 'mask')): rel = 50.0
    return ('%s =\n{\n\tMass = 50.0,\n\tCrashVolume =\t\t{ 0.4, 1.3 },\n\tCrashMomentum =\t\t{ 10.0, 75.0 },\n'
            '\tCrashNominal =\t\t100.0,\n\tUnlockMomentum =\t{50.0, 300.0},\n\tReleaseMomentum\t=\t%.1f,\n}\n') % (name, rel)


def fix_panels(src, dst, bgm):
    """keep blocks of exported models, add missing ones, drop dangling parents. returns warnings."""
    models = {m.name for m in bgm.models}
    t = open(src, errors='replace').read()
    parts = re.split(r'\n(?=[A-Za-z_0-9]+\s*=\s*\n?\{)', t)
    out, have, warn = [], set(), []
    for p in parts:
        m = re.match(r'([A-Za-z_0-9]+)\s*=', p)
        if not m: out.append(p); continue                      # header comment
        nm = m.group(1)
        if nm in models or nm == 'body':
            have.add(nm); out.append(p)
    for nm in sorted(models):
        if needs_panel(nm) and nm not in have:
            out.append(default_block(nm)); have.add(nm); warn.append('panels.ini: added default block for %s' % nm)
    txt = '\n'.join(out)
    def drop(mo):
        if mo.group(2) in models: return mo.group(0)
        warn.append('panels.ini: parent "%s" is not a model, line removed' % mo.group(2)); return ''
    txt = re.sub(r'^([ \t]*parent[ \t]*=[ \t]*)"([^"]+)"[ \t]*,?[ \t]*\n', drop, txt, flags=re.I | re.M)
    open(dst, 'w').write(txt)
    return warn


def check_panels(path, bgm):
    models = {m.name for m in bgm.models}
    have = set(re.findall(r'^([A-Za-z_0-9]+)\s*=\s*\n?\{', open(path, errors='replace').read(), flags=re.M))
    return [n for n in models if needs_panel(n) and n not in have]
