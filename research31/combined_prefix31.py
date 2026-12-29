"""Cross-check the clock boundary with the retry loader and both guard revisions.
No distributable image; do not execute the original incompatible overlay."""
from paired_guards31 import paired,combined,check,offset,test,syms,segments,sha,json,image,folder,p,trial
from guard_test31 import ram
from overlay_cache31 import run
if not __debug__:raise RuntimeError('checks required')
model=paired[:offset]+combined[offset:]
assert check(model)==0 and model[offset:]==ram[offset:]!=trial[offset:] and model[:32]==paired[:32]
prior=json.loads((p.parent/'overlay-cache31.json').read_text());assert prior['module']==sha(ram)
report={}
def observe(u,events):
 run(u,events,resident=model,firmware=image,output=report)
 assert report['module']==sha(model) and report['firmware']==sha(image)
 assert report==dict(prior,module=sha(model),firmware=sha(image))
 assert bytes(u.mem_read(0x55f0000,len(model)-offset))==model[offset:]
test('valid',observe,module=model,decoded=segments,loader_symbols=syms)
print('matched model prefix',report);(folder/'combined-prefix31.json').write_text(json.dumps(dict(prefix=report,reference=prior,overlay=sha(model[offset:]),preserved_control=sha(paired),scope='alternate simulation only, no overlay export; no real cache or radio; HOLD'),indent=2))
