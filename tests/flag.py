"""the shooting flag C09B7EE8 and the page state around a TIME exposure, official program without a roll"""
import sys
sys.argv = ['events.py', '99', '100']
src = open('tests/events.py', encoding='utf-8').read(); src = src[:src.index('\nn = same = 0')]
exec(compile(src, 'events.py', 'exec'))
e.code_hooks[0x7D254] = lambda m: s.log.append(('** ENDED (7D254)',))
do = lambda k: s.evd(k[0], k[3]) if k[3] is not None else s.ev(k[0], k[1], k[2])
H, F1, F0, H0, FOC = K(0x10030), K(0x10032), K(0x10033), K(0x10031), K(3, 1)
def say(t, l=()): print('%-22s flag %d  C09B7EE4 %d  key %d  15EB2C %d | %s' % (t, e.r8(0xC09B7EE8), e.r32(0xC09B7EE4), e.r32(0xC15147C8), e.call(0x15EB2C), '; '.join(' '.join(str(v) for v in x) for x in l)[:260]))
for speed in (0x4D, 0x20):
    back(); hooks(True); s.props = {0x13: speed}; s.slot = 4; e.w32(ROLL, 0); print('== speed %x' % speed); say('rest')
    for t, k in (('half', H), ('focus done', FOC), ('through', F1), ('off', F0), ('off', H0), ('half', H), ('through', F1), ('off', F0), ('off', H0), ('msg 5', K(5, 0)), ('msg 3 3', K(3, 3)), ('msg 5 1', K(5, 1)), ('half', H), ('focus done', FOC), ('through', F1)): say(t, do(k))
