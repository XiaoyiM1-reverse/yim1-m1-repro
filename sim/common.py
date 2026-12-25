"""what several tests share: paths, the module under test (built once per state of the sources), the list of looks"""
import json, os, struct, sys, types
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.chdir(ROOT); sys.dont_write_bytecode = True
sys.path[:0] = [p for p in (os.path.join(ROOT, d) for d in ('sim', 'tests', 'tools')) if p not in sys.path]
OUT = os.path.join(ROOT, 'work', 'test'); os.makedirs(OUT, exist_ok=True)
LIST = 'data/looks/looks.json'
def built():
    """(file, object with sym, patches, bss, map)"""
    import build_module
    return build_module.cached()
def word(p):
    """the new word of a patch (address, old word, kind of branch or 0, target)"""
    return p[2] | (p[3] - p[0] - 8) >> 2 & 0xFFFFFF if p[2] else p[3]
def looks():
    """the looks of the list as the generator reads them"""
    import look_data
    return look_data.load(os.path.join(ROOT, LIST))[1]
def look_patches(o): return [p for p in o.patches if is_look(o, p)]
def is_look(o, p): return any(n.startswith('look_') and n.endswith('_v') and v == p[3] for n, v in o.sym.items())
# places of the two labels LIVE and DATE on the photo screen: touch zones and the box that may change
GEO = dict(DATE=(221, 315), LIVE=(315, 425), box=(224, 399), word=(224, 315), tap=268)
