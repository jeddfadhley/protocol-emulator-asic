"""Run one hand-in's scenario on the model and record every program load and
engine configuration (pemu.host.load_writes / config_writes / start_writes).
usage: capture.py REPO HANDIN_DIR OUT.pkl [SECONDS]"""
import asyncio, importlib.util, os, pickle, random, signal, sys

repo, hdir, outp = sys.argv[1:4]; outp = os.path.abspath(outp)
secs = int(sys.argv[4]) if len(sys.argv) > 4 else 40
sys.path.insert(0, os.path.join(repo, "sw"))
import pemu.host as H  # noqa
import pemu.hostapi as HA  # noqa
from pemu.model import R_X, R_Y, R_CRC, engine_base  # noqa

rec = {"loads": [], "cfgs": [], "starts": [], "writes": {}, "status": "ok", "err": None}
_lw, _cw, _sw, _stw = H.load_writes, H.config_writes, H.setup_writes, H.start_writes


def dump():
    with open(outp, "wb") as f:
        pickle.dump(rec, f)


def load_writes(engine, program, origin=0):
    rec["loads"].append((engine, program, origin))
    return _lw(engine, program, origin)


def config_writes(engine, program, origin, cfg):
    rec["cfgs"].append((engine, program, origin, cfg))
    return _cw(engine, program, origin, cfg)


def setup_writes(engine, program, origin, cfg):
    return load_writes(engine, program, origin) + config_writes(engine, program, origin, cfg)


def start_writes(mask, loopback=False):
    rec["starts"].append((mask, loopback))
    return _stw(mask, loopback)


H.load_writes, H.config_writes, H.setup_writes, H.start_writes = load_writes, config_writes, setup_writes, start_writes
HA.load_writes, HA.config_writes, HA.start_writes = load_writes, config_writes, start_writes
for modname in list(sys.modules):
    m = sys.modules[modname]
    if (modname == "pemu" or modname.startswith("pemu.")) and m is not None:
        for n, f in (("load_writes", load_writes), ("config_writes", config_writes),
                     ("setup_writes", setup_writes), ("start_writes", start_writes)):
            if hasattr(m, n) and m.__dict__.get(n) in (_lw, _cw, _sw, _stw):
                setattr(m, n, f)

from pemu.bench import ModelBench  # noqa
_w = ModelBench.write


async def write(self, addr, value):
    rec["writes"][addr] = rec["writes"].get(addr, 0) + 1
    return await _w(self, addr, value)


ModelBench.write = write


class Stop(Exception):
    pass


def alarm(*_):
    rec["status"] = "timeout"
    dump()
    os._exit(0)


signal.signal(signal.SIGALRM, alarm)
signal.alarm(secs)
os.chdir(hdir)
sys.path.insert(0, hdir)
try:
    spec = importlib.util.spec_from_file_location("attempt_cap", os.path.join(hdir, "attempt.py"))
    att = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(att)
    b = ModelBench()
    asyncio.run(att.scenario(b, random.Random("timing-count")))
except Stop:
    rec["status"] = "timeout"
except BaseException as e:  # noqa
    rec["status"] = "error"
    rec["err"] = repr(e)[:300]
signal.alarm(0)
dump()
