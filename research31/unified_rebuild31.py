"""Independent dual-directory clean rebuild (seeds 17 and 39) of the SINGLE unified pure-3.1 pair:
  - retry-lab/31-l1.NOT-FOR-FLASH.img
  - unified31/M1PLUS-31.NOT-FOR-FLASH.bin
Verifies bit-for-bit reproducibility and zero drift vs build/lab31/."""
from pathlib import Path
import hashlib, json, os, shutil, subprocess, sys, tempfile

if not __debug__:
    raise RuntimeError('assertions required')

ROOT = Path(__file__).resolve().parents[1]
LAB = ROOT / 'build/lab31'
STOCK = Path(sys.argv[1]).resolve(strict=True)

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def run_step(snapshot, cmd, env, log_name):
    with (snapshot / (log_name + '.log')).open('wb') as log:
        subprocess.run(cmd, cwd=snapshot, env=env, stdout=log, stderr=subprocess.STDOUT, check=True)

def build_one(seed):
    snap = Path(tempfile.mkdtemp(prefix=f'clean-u31-s{seed}-', dir=ROOT / 'build'))
    print('snapshot', snap, flush=True)
    for folder in ('src', 'tools', '地址参考', 'research31'):
        shutil.copytree(ROOT / folder, snap / folder, ignore=shutil.ignore_patterns('__pycache__', '*.pyc', '.git'))
    for rel in ('official/3.2-cn.zip', 'out/4_Live图版/firmware.bin', 'out/7_3.2+增强版/M1PLUS.BIN'):
        dst = snap / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / rel, dst)

    env = dict(
        os.environ,
        PYTHONHASHSEED=str(seed),
        PYTHONPATH=str(ROOT / 'build/py31'),
        M1_TABLES31='1',
        M1_CALLBACKS31='1',
        M1_DEEP31='1',
    )
    env.pop('M1_EPOCH31', None)
    env.pop('M1_WIFI_GUARD31', None)

    py = [sys.executable, '-B', '-X', 'utf8']
    s_zip = str(STOCK)

    steps = [
        ('compare',           py + ['research31/compare.py', s_zip], env),
        ('build31',           py + ['research31/build31.py', s_zip], env),
        ('export31',          py + ['research31/export31.py', s_zip], env),
        ('map31',             py + ['research31/map31.py'], env),
        ('drift31',           py + ['research31/drift31.py'], env),
        ('link31',            py + ['research31/link31.py'], env),
        ('tables31',          py + ['research31/tables31.py'], env),
        ('seeds31',           py + ['research31/seeds31.py'], env),
        ('edges-base',        py + ['research31/edgecheck31.py'], dict(env, M1_CALLBACKS31='0')),
        ('edgecheck31',       py + ['research31/edgecheck31.py'], env),
        ('readback31',        py + ['research31/readback31.py', s_zip], env),
        ('suite31',           py + ['research31/suite31.py', s_zip], env),
        ('overlay_deps31',    py + ['research31/overlay_deps31.py'], env),
        ('model_suite31',     py + ['research31/model_suite31.py', s_zip], env),
        ('retry-image',       py + ['research31/build31.py', s_zip, '--retry-lab'], env),
        ('sections31',        py + ['research31/sections31.py', s_zip], env),
        ('retry_test31',      py + ['research31/retry_test31.py', s_zip], env),
        ('retry_export31',    py + ['research31/retry_export31.py', s_zip], env),
        ('retry_joint31',     py + ['research31/retry_joint31.py', s_zip], env),
        ('boot_check31',      py + ['research31/boot_check31.py', s_zip], env),
        ('link31-epoch',      py + ['research31/link31.py'], dict(env, M1_WIFI_GUARD31='1', M1_EPOCH31='1')),
        ('overlay_callers31', py + ['research31/overlay_callers31.py'], env),
        ('service_complete31',py + ['research31/service_complete31.py'], env),
        ('post_clock31',      py + ['research31/post_clock31.py', s_zip, '--service', '--handoff'], env),
        ('service_215eb0_31', py + ['research31/service_215eb0_31.py'], env),
        ('unified31',         py + ['research31/unified31.py', s_zip], env),
        ('unified_extra31',   py + ['research31/unified_extra31.py', s_zip], env),
    ]
    for name, cmd, step_env in steps:
        print(f'  [seed={seed}] {name}', flush=True)
        run_step(snap, cmd, step_env, name)

    out = snap / 'build/lab31'
    tracked = [
        'retry-lab/31-l1.NOT-FOR-FLASH.img',
        'retry-lab/loader.raw',
        'retry-lab/boot-check31.json',
        'retry-lab/post-clock/handoff.json',
        'retry-lab/service-215eb0-31.json',
        'unified31/M1PLUS-31.NOT-FOR-FLASH.bin',
        'unified31/unified31.json',
        'unified31/unified-extra31.json',
    ]
    hashes = {rel: digest(out / rel) for rel in tracked}
    return dict(seed=seed, dir=snap.name, hashes=hashes)

if __name__ == '__main__':
    runs = [build_one(17), build_one(39)]
    assert runs[0]['hashes'] == runs[1]['hashes'], (runs[0]['hashes'], runs[1]['hashes'])
    drift = [k for k, v in runs[0]['hashes'].items() if not (LAB / k).exists() or digest(LAB / k) != v]
    assert not drift, f'drift vs build/lab31: {drift}'
    rep = dict(
        stock_zip=digest(STOCK),
        firmware=runs[0]['hashes']['retry-lab/31-l1.NOT-FOR-FLASH.img'],
        module=runs[0]['hashes']['unified31/M1PLUS-31.NOT-FOR-FLASH.bin'],
        runs=runs,
        diff_vs_lab=drift,
        scope='dual-directory clean rebuild (seeds 17, 39) of unified pure-3.1 pair; offline verification only',
    )
    (LAB / 'unified31/unified-rebuild31.json').write_text(json.dumps(rep, indent=2))
    print('DUAL-DIRECTORY CLEAN REBUILD 100% BIT-IDENTICAL, ZERO DRIFT!', json.dumps(rep, indent=2))
