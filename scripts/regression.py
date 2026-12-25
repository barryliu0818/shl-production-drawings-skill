"""复核历史重画与统一入口实测记录。不可替代生产图审查。"""
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def need(ok, label):
    if not ok:
        raise ValueError(label)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def safe(name):
    need(re.fullmatch(r"[A-Za-z0-9_-]+", name), "无效标识")
    return name


def verify(baseline, run, batch):
    from exact_check import pixels
    base = read(baseline/"tc.json")["stats"]
    curr = read(run/"tc.json")
    need(run.resolve()!=baseline.resolve() and len(base)>=5 and base.keys()==curr["stats"].keys(),
         "重画组不完整")
    files = {p.relative_to(ROOT).as_posix():sha(p) for p in ROOT.rglob("*")
             if p.is_file() and p.suffix!=".pyc" and ".git" not in p.relative_to(ROOT).parts}
    need(files==curr["skill"], "技能已变化，须重新出图")
    for key, old in base.items():
        a = curr["stats"][safe(key)]
        need(a["checks"]==old["checks"]==[True]*4 and
             all(a[k]==old[k] for k in ("scale","entities","dims","pixels")), key)
        need(a["source"]==sha(run/"source"/(key+".dxf")) and
             a["hash"]==sha(run/"dwg"/(key+".dwg")) and
             a["pixels"]==pixels(run/key/"proof.pdf")[0], "重画记录不符 "+key)
    seal = read(batch/"seal.json")
    for name in ("unified.py","production.py","turned.py"):
        need(seal["code"][name]==files["scripts/"+name],name)
    for name in ("标准.md","groups.json"):
        need(seal["code"][name]==sha(batch/"code"/name)==sha(batch.parent/name), name)
    groups = read(batch/"code/groups.json")
    need(set(seal["results"])=={k for g in groups.values() for k in g} and groups,"分组不全")
    for key, record in seal["results"].items():
        safe(key)
        need(record["sha"]==sha(batch/"bin"/(key+".dwg")) and
             record["card"]==sha(batch/"input"/(key+".json")),key)
        proof = read(batch/("check"+key)/"verified.json")
        need(proof["edit"] is True and proof["issues"]==[] and proof["dim"], "回读失败 "+key)
    return len(base),len(seal["results"])


if __name__ == "__main__":
    print("历史重画、统一入口回读通过数",verify(*(Path(p) for p in sys.argv[1:])))
