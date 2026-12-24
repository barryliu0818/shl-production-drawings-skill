"""检查公开发布包。自动备份并更新独立安装目录，不运行下载的代码。"""
import argparse
from contextlib import contextmanager
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import re
import stat
import tempfile
import time
from urllib.request import urlopen
import zipfile

REPO = "barryliu0818/shl-production-drawings-skill"
ROOT = Path(__file__).resolve().parents[1]
STATE = Path.home() / ".cad-skill" / "updates" / sha256(os.fsencode(ROOT)).hexdigest()[:20]
COMPANIONS = {"cad-coder", "cad-drawings", "cadquery-modeling", "cad-dimension-audit", "skill-creator"}
LIMIT = 16 * 1024 * 1024


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def digest(data):
    return sha256(data).hexdigest() if data is not None else None


def revision(value):
    require(isinstance(value, str) and re.fullmatch("[0-9a-f]{40}", value), "无效版本")
    return value


def safe_name(name):
    pieces = name.split("/")
    require(all(re.fullmatch(r"[a-zA-Z0-9_-][a-zA-Z0-9_.-]*", p)
                and not p.endswith(".") and not Path(p).is_reserved()
                for p in pieces), "包内路径不合规")
    valid = name in {"SKILL.md", "README.md", "requirements.txt", "requirements-cad.txt"}
    valid |= len(pieces) > 1 and pieces[0] in {"scripts", "references", "agents", "tests"}
    valid |= len(pieces) > 2 and pieces[0] == "companions" and pieces[1] in COMPANIONS
    require(valid and (pieces[-1] == "LICENSE" or Path(name).suffix in {
        ".txt", ".md", ".py", ".ps1", ".json", ".yaml", ".svg", ".png"
    }), "发现未批准的文件类型或目录")
    return name


def unpack(raw, expected=None):
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        version = revision(archive.comment.decode("ascii"))
        require(not expected or version == expected, "下载版本与确认版本不同")
        items = archive.infolist()
        require(len(items) <= 1000 and sum(i.file_size for i in items) <= LIMIT, "更新包过大")
        files, seen = {}, set()
        for item in items:
            if item.is_dir():
                continue
            root, name = item.filename.split("/", 1)
            require(root in {REPO.split("/")[1]+"-main", REPO.split("/")[1]+"-"+version},
                    "未知包来源")
            if name == ".gitignore":
                continue
            safe_name(name)
            require(stat.S_IFMT(item.external_attr >> 16) in (0, stat.S_IFREG), "拒绝链接")
            require(name.lower() not in seen, "包内文件名冲突")
            seen.add(name.lower())
            data = files[name] = archive.read(item)
            if name.endswith(".py"):
                compile(data, name, "exec", dont_inherit=True)
            if name.endswith("/SKILL.md") or name == "SKILL.md":
                required = name.split("/")[1] if "/" in name else "shl-production-drawings"
                require(re.search(r"(?m)^name:\s*"+re.escape(required)+r"\s*$",
                                  data.decode("utf-8-sig")), "技能名称不符")
        require("SKILL.md" in files, "缺少入口")
        return version, files


def download(pin=None):
    suffix = revision(pin) if pin else "refs/heads/main"
    url = "https://codeload.github.com/" + REPO + "/zip/" + suffix
    with urlopen(url, timeout=12) as resp:
        require(resp.url == url, "下载地址已变更")
        body = resp.read(LIMIT + 1)
    require(len(body) <= LIMIT, "下载超限")
    return unpack(body, pin)


def linked(path):
    return path.is_symlink() or getattr(path, "is_junction", lambda: False)()


def target(root, name, layout):
    parts = safe_name(name).split("/")
    base = root
    if layout == "split" and parts[0] == "companions":
        base = root.parent / parts[1]
        parts = parts[2:]
        require((base / "SKILL.md").is_file(), "分目录技能缺失，禁止新装")
    require(not linked(base) and not (base / ".git").exists(), "拒绝链接或 Git 工作区")
    path = base
    for part in parts:
        path = path / part
        require(not linked(path) and path.resolve().is_relative_to(base.resolve()), "拒绝目录跳转")
        if path.is_dir():
            require(not (path / ".git").exists(), "禁止修改嵌套仓库")
    require(not path.exists() or path.is_file(), "目标不是普通文件")
    return path


def selected(files, layout):
    require(layout in {"main", "bundle", "split"}, "无效安装方式")
    if layout == "main":
        return {f:b for f,b in files.items() if not f.startswith("companions/")}
    for skill in COMPANIONS:
        require("companions/"+skill+"/SKILL.md" in files, "附加技能不完整")
    return files


def read(path):
    return path.read_bytes() if path.exists() else None


def write(path, data):
    if data is None:
        path.unlink(missing_ok=True)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    finally:
        Path(tmp).unlink(missing_ok=True)


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True).encode()


def manifest(version, files, layout):
    return dict(version=revision(version), layout=layout,
                hashes={k:digest(b) for k,b in selected(files,layout).items()})


def plan(root, old, new):
    require(old["layout"] == new["layout"], "安装方式变化")
    changes, conflicts = {}, []
    for key in sorted(set(old["hashes"]) | set(new["hashes"])):
        start, end = old["hashes"].get(key), new["hashes"].get(key)
        if start == end:
            continue
        current = digest(read(target(root, key, old["layout"])))
        if current == end:
            continue
        if current != start:
            conflicts.append(key)
        else:
            changes[key] = [start, end]
    return changes, conflicts


def restore(root, folder, state):
    log = json.loads((folder/"journal.json").read_bytes())
    files = log["changes"]
    todo = []
    for key, (before, after) in files.items():
        path = target(root, key, log["layout"])
        data = read(folder/"before"/key)
        require(digest(data) == before, "备份受损")
        local = digest(read(path))
        require(local in (before, after), "有新的本地修改，停止回滚 " + key)
        if local != before:
            todo.append((path, data))
    for path, data in todo:
        write(path, data)
    write(state/"installed.json", encode(log["previous"]))
    write(folder/"restored", b"ok")
    return len(todo)


def apply(root, state, old, new, files):
    changes, conflicts = plan(root, old, new)
    require(not conflicts, "本地修改冲突 " + ", ".join(conflicts))
    folder = state / str(time.time_ns())
    folder.mkdir(parents=True, mode=0o700)
    for key, (before, after) in changes.items():
        data = read(target(root,key,new["layout"]))
        require(digest(data)==before and digest(files.get(key))==after, "文件已变化")
        if data is not None:
            write(folder/"before"/key, data)
    log = dict(previous=old, changes=changes, layout=new["layout"], version=new["version"])
    write(folder/"journal.json", encode(log))
    try:
        for key, (before, after) in changes.items():
            path = target(root,key,new["layout"])
            require(digest(read(path))==before, "更新期间出现新的本地修改")
            write(path, files.get(key))
            require(digest(read(path))==after, "写入校验失败")
        write(state/"installed.json", encode(new))
        write(folder/"complete", b"ok")
    except BaseException:
        restore(root, folder, state)
        raise
    return folder.name


@contextmanager
def lock(state):
    state.mkdir(mode=0o700, parents=True, exist_ok=True)
    guard = state/"busy"
    guard.mkdir()
    try:
        yield
    finally:
        guard.rmdir()


def run(args, root=ROOT, state=STATE):
    require((root/"SKILL.md").is_file(), "找不到独立技能入口")
    require(not linked(root) and not (root/".git").exists(), "请使用独立安装副本，禁止操作 Git 工作区")
    previous = read(state/"installed.json")
    saved = json.loads(previous) if previous else None
    layout = args.layout or (saved and saved["layout"]) or (
        "bundle" if (root/"companions").is_dir() else "main")
    history = sorted((f for f in state.glob("[0-9]*") if f.name.isdigit()
                      and (f/"journal.json").exists() and not (f/"restored").exists()), reverse=True)
    if args.action == "rollback":
        require(history and history[0].name == args.confirm, "请明确确认最近备份编号")
        # Remember an explicit rollback so the next invocation will not undo it.
        journal = json.loads((history[0]/"journal.json").read_bytes())
        held = revision(journal["version"])
        n = restore(root, history[0], state)
        write(state/"skip-auto.json", encode(held))
        return dict(restored=n)
    if args.action == "status":
        return dict(installed=saved and saved["version"],layout=layout,
                    backups=[f.name for f in history])
    require(not history or (history[0]/"complete").exists(), "上次更新中断，请先回滚")
    version, files = download()
    require({"scripts/skill_update.py","scripts/skill_feedback.py","references/maintenance.md"} <= set(files), "远端尚未发布更新工具，保留本地版本")
    new = manifest(version, files, layout)
    if saved:
        require(not args.base, "已有基线，禁止重新指定")
    elif args.base:
        base, original = download(revision(args.base))
        saved = manifest(base, original, layout)
    else:
        different = [k for k,v in new["hashes"].items()
                     if digest(read(target(root,k,layout))) != v]
        if different:
            return dict(status="需要原安装提交 --base，未改动技能",latest=version,
                        differences=different,layout=layout)
        saved = new
    changes, conflicts = plan(root, saved, new)
    payload = dict(current=saved["version"],latest=version,layout=layout,
                   files=list(changes),conflicts=conflicts)
    if saved["version"] == version:
        require(saved == new, "相同版本内容发生变化")
        if not previous:
            write(state/"installed.json",encode(saved))
        return dict(status="已是最新版",**payload)
    if conflicts:
        return dict(status="暂停，需手工合并",**payload)
    if args.action == "auto" and read(state/"skip-auto.json") == encode(version):
        return dict(status="已跳过手动回滚的版本", **payload)
    if not changes and args.action in ("check", "auto"):
        write(state/"installed.json", encode(new))
        return dict(status="所选技能内容已同步",**payload)
    token = digest(encode([str(root),saved,new,changes]))[:20]
    if args.action == "check":
        return dict(status="有可用更新",confirmation=token,**payload)
    # Apply exactly the package checked in this invocation, without a second download.
    require(args.action=="auto" or (args.action=="apply" and args.confirm==token),
            "版本或变更已改变，重新确认")
    backup = apply(root,state,saved,new,files)
    return dict(status="更新完成",backup=backup,**payload)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("action",choices=["auto","check","apply","status","rollback"])
    p.add_argument("--layout",choices=["main","bundle","split"])
    p.add_argument("--base")
    p.add_argument("--confirm")
    args = p.parse_args()
    try:
        with lock(STATE):
            print(json.dumps(run(args),ensure_ascii=False))
    except (OSError, ValueError, SyntaxError, zipfile.BadZipFile, KeyError, EOFError) as error:
        print("操作未完成，请检查网络、版本和本地备份。",type(error).__name__,str(error)[:180])
        raise SystemExit(1)


if __name__ == "__main__":
    main()
