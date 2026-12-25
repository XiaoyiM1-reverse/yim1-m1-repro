"""photos every `step` ms with effects that take long: every clip has pictures up to its exposure and sound without a silent part.
python tests/pace.py pace step=5000 slow=2500 n=4 [hold=1: finger on half press between the photos] name=..
The live view is started the official way first (FE834 lays out the photo memory), so the second photo has nothing to wait for."""
import os, sys; ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.chdir(ROOT); os.makedirs('work/test', exist_ok=True); sys.dont_write_bytecode = True
sys.path[:0] = [os.path.join(ROOT, d) for d in ('sim', 'tests', 'tools')]
src = open('tests/cam_fx.py', encoding='utf-8').read()
new = '''
def pace(c, old):
    a = next(k for k in c.code_hooks if c.code_hooks[k].__name__ == 'turn') - 8; c.code_hooks[a + 0x14] = lambda m: setattr(m, 'z', int(m.r[4] & (7 if m.r32(0xC15147C8) & 1 else 15) == 0))
    c.call_gui(0xFE834, 1) if OPT.get('lay', 1) else 0; c.run(300); n = OPT.get('n', 4); step = OPT.get('step', 5000)
    half(c); c.run(2200)
    for k in range(n):
        if k:
            while c.ms() < c.exps[0] + k * step - 500: c.run(20)
            half(c); c.w32(0xC15147C8, 1); c.run(400)
        photo(c); c.w32(0xC15147C8, 4); print('photo', k, 'at %d ms' % c.ms(), 'pc time %.0f s' % (time.time() - t0), flush=True)
        if OPT.get('hold'): c.run_until(lambda m: m.lvlog and m.lvlog[-1][1] == 'on', 20000); c.w32(0xC15147C8, 1)
    done = lambda: sum(x.startswith('photo file is closed') for _, x in c.marks) >= len(c.exps) and not any(q[0] for q in c.clips())
    for _ in range(80):                                  # in small steps: the guard of run_until counts the computer's seconds
        if done(): break
        c.run(500)
    c.run(150); show(c); r = look(c, old, None); q = getattr(c, 'quietlog', [])
    print('exposures at', [round(x - c.exps[0]) for x in c.exps], 'effects took', V(c, 'fx_longest'), 'pictures of the clips', [(a, b, m) for a, b, m, *_ in c.film])
    m = OPT.get('less', 0)                               # two clips that wait can fill the memory of the pictures: a third photo soon after has none then
    chk(n - m <= len(c.film) <= n and all(b > -130 and a < -1300 for a, b, *_ in c.film), 'every photo has a clip of 1.5 s that reaches its exposure', len(c.film), 'of', n)
    chk(not q, 'no silent part', q); return r
'''
src = src.replace("c, old = begin(); attach(c)\n", new + "import camsim as _S\n_sc = _S.sound_check\ndef _look(c, x, t):\n    q = _sc(c, x, t); c.quietlog = getattr(c, 'quietlog', []) + q['silent']; return q\n_S.sound_check = _look\nc, old = begin(); attach(c)\n")
exec(compile(src, 'tests/cam_fx.py', 'exec'))
