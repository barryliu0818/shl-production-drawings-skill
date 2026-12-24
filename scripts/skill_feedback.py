"""本地比较和统计。明确调用 publish 时只发送一个预设分类。"""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import re
import hmac
import secrets
import shutil
import subprocess
import tempfile
import time
from skill_update import REPO, encode, lock, require, write

STATE = Path.home() / ".cad-skill" / "feedback"
TOPICS = {
    "layout":"排版与文字避让", "geometry":"轮廓和孔型", "dimension":"尺寸和基准",
    "tolerance":"公差与极限", "scale":"比例及局部放大", "layer":"图层与可编辑性",
    "thread":"螺纹画法", "table":"共用表和规格对应", "view":"视图方向及剖面",
    "leader":"引线和形位框", "process":"工序标注", "compat":"AutoCAD 兼容性",
}


def template(topic):
    require(topic in TOPICS, "请选择预设分类")
    return {"title":"[CAD 反馈] "+TOPICS[topic], "body":"通用问题分类：" + TOPICS[topic]}


def api(endpoint, data=None):
    cmd = ["gh","api","--hostname","github.com",endpoint]
    if data is not None:
        cmd.extend(["--method","POST","--input","-"])
    proc = subprocess.run(cmd,input=encode(data) if data else b"",capture_output=True,
                          timeout=25,env={**os.environ,"GH_PROMPT_DISABLED":"1"})
    require(proc.returncode == 0, "GitHub 请求未完成，请核实账号和网络，勿盲目重发")
    return json.loads(proc.stdout)


def active():
    login = api("user")["login"]
    require(re.fullmatch(r"[a-zA-Z0-9-]{1,39}",login), "账号标识异常")
    meta = api("repos/"+REPO)
    require(meta["full_name"] == REPO and meta["visibility"] == "public"
            and meta["has_issues"] and not meta["archived"], "仓库状态变化，停止发送")
    return login


def reports():
    valid = {template(k)["title"]:k for k in TOPICS}
    result = []
    for page in range(1, 21):
        rows = api(f"repos/{REPO}/issues?state=open&per_page=100&page={page}")
        for row in rows:
            topic = valid.get(row.get("title"))
            if topic and "pull_request" not in row and row.get("body") == template(topic)["body"]:
                result.append((topic, row["user"]["login"], int(row["number"])))
        if len(rows)<100:
            return result
    raise ValueError("问题过多，未能核完全部分类")


def url(num):
    return "https://github.com/"+REPO+"/issues/"+str(int(num))


def preview(topic, state):
    fields = template(topic)
    (state/"pending.json").unlink(missing_ok=True)
    login = active()
    same = [(author,n) for t,author,n in reports() if t==topic]
    for author,n in same:
        if author.casefold() == login.casefold():
            return dict(status="当前账号已有同类未结问题，不重复发布", issue=url(n))
    ticket = dict(approval=secrets.token_hex(12),login=login,topic=topic,
                  expires=int(time.time())+900,repo=REPO,fields=fields)
    write(state/"pending.json",encode(ticket))
    return dict(status="公开预览，尚未发送。账号、时间和内容均可见",**ticket,
                existing=[url(n) for _,n in same[:5]])


def publish(topic, approval, state):
    path = state/"pending.json"
    fields = template(topic)
    # Omitting --confirm explicitly selects direct publication. Never use a
    # broken or expired legacy ticket as permission to fall back to this path.
    direct = approval is None
    if not direct:
        ticket = json.loads(path.read_bytes())
        require(approval and hmac.compare_digest(ticket["approval"],approval)
                and ticket["topic"]==topic and ticket["repo"]==REPO
                and ticket["fields"]==fields and ticket["expires"]>=time.time(),
                "预览码无效或已过期")
    login = active()
    if not direct:
        require(ticket["login"]==login,"账号已更换，请重新预览")
    for existing,author,number in reports():
        if existing==topic and author.casefold()==login.casefold():
            return dict(status="当前账号已有同类未结问题，不重复发布",issue=url(number))
    require(active()==login,"发布账号发生变化，已停止")
    if not direct:
        require(ticket["expires"]>=time.time(), "预览已过期")
    # Do not reuse a stale preview or retry an uncertain POST.
    path.unlink(missing_ok=True)
    result = api("repos/"+REPO+"/issues",fields)
    require(result["title"]==fields["title"] and result["body"]==fields["body"]
            and result["user"]["login"]==login, "请到 GitHub 核对发布结果")
    return dict(status="已公开",issue=url(result["number"]))


def model(path, tmp):
    import ezdxf
    require(path.suffix.lower() in {".dxf",".dwg"} and path.is_file(), "仅接受本地绘图副本")
    if path.suffix.lower()==".dwg":
        converter=Path(os.environ.get("ODA_FILE_CONVERTER",""))
        require(converter.is_absolute() and converter.is_file(), "需指定现有 ODA 转换器")
        source, output = tmp/"source",tmp/"output"
        source.mkdir(parents=True)
        output.mkdir()
        shutil.copyfile(path,source/"part.dwg")
        subprocess.run([str(converter),str(source),str(output),"ACAD2018","DXF","0","1","*.DWG"],
                       check=True,capture_output=True,timeout=120,
                       creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        path = output/"part.dxf"
    doc = ezdxf.readfile(path)
    require(doc.units==4, "仅比较毫米制模型空间")
    return doc.modelspace()


def features(entities):
    bins={key:Counter() for key in TOPICS}
    def pt(p):
        return tuple(round(float(v),5) for v in p)
    for e in entities:
        name=e.dxftype()
        d=e.dxf
        bins["layer"][d.layer]=1
        layer=d.layer.strip().casefold()
        if name in {"TEXT","MTEXT","DIMENSION"}:
            note=(d.text or "") if name=="DIMENSION" else e.plain_text()
            for match in re.finditer(r"(?<![A-Za-z0-9])M(?:<>|\d+(?:\.\d+)?)[ ]*[×xX*][ ]*[Pp]?\d+(?:\.\d+)?",note):
                bins["thread"][match.group()]+=1
        if layer in {"引线","引線","形位公差","leader","callout","gdt","螺纹","螺紋","thread"}:
            channel="thread" if layer in {"螺纹","螺紋","thread"} else "leader"
            if name=="LEADER":
                key=tuple(map(pt,e.vertices))
            elif name=="LINE":
                key=(pt(d.start),pt(d.end))
            elif name=="LWPOLYLINE":
                key=(e.closed,tuple(map(pt,e.get_points("xyb"))))
            elif name in {"ARC","CIRCLE"}:
                key=(pt(d.center),d.radius,(d.start_angle,d.end_angle) if name=="ARC" else ())
            elif name in {"TEXT","MTEXT"}:
                key=(pt(d.insert),e.plain_text())
            elif name=="SOLID":
                key=tuple(map(pt,e.vertices()))
            else:
                key=()
            bins[channel][layer,name,key]+=1
            if name not in {"TEXT","MTEXT","DIMENSION"}:
                continue
        if name=="DIMENSION":
            a=e.override()
            factor=a.get("dimlfac",1)
            if factor!=1:
                bins["scale"][factor]=1
            if a.get("dimtol",0) or a.get("dimlim",0):
                settings=("dimtol","dimlim","dimtp","dimtm","dimtdec")
                bins["tolerance"][tuple(a.get(k,0) for k in settings)]+=1
            bins["dimension"][e.dimtype,pt(d.get("defpoint2") or ()),pt(d.get("defpoint3") or ()),d.text]+=1
            bins["layout"][pt(d.get("text_midpoint") or ())]+=1
        elif name in {"TEXT","MTEXT"}:
            bins["layout"][pt(d.insert),e.plain_text()]+=1
        elif name=="LINE":
            bins["geometry"][name,pt(d.start),pt(d.end)]+=1
        elif name in {"ARC","CIRCLE"}:
            bins["geometry"][name,pt(d.center),d.radius,(d.start_angle,d.end_angle) if name=="ARC" else ()]+=1
        elif name=="LWPOLYLINE":
            bins["geometry"][name,e.closed,tuple(map(pt,e.get_points("xyb")))]+=1
        elif name in {"LEADER","MULTILEADER","TOLERANCE"}:
            bins["leader"][name,tuple(map(pt,e.vertices)) if name=="LEADER" else ()]+=1
        elif name in {"HATCH","VIEWPORT"}:
            bins["view"][name]+=1
    return bins


def compare(before, after):
    require(before.resolve()!=after.resolve(),"请选择不同副本")
    with tempfile.TemporaryDirectory() as tmp:
        left,right=(features(model(path,Path(tmp)/str(i))) for i,path in enumerate((before,after)))
    return [k for k in TOPICS if left[k] != right[k]]


def record(topic,state):
    template(topic)
    path=state/"counts.json"
    counts=Counter(json.loads(path.read_bytes()) if path.exists() else {})
    counts[topic]+=1
    write(path,encode(dict(counts)))
    return dict(status="只记录在本机",category=TOPICS[topic],count=counts[topic])


def main():
    p=argparse.ArgumentParser()
    sub=p.add_subparsers(dest="action",required=True)
    for name in ["list","history","summary","cancel"]:
        sub.add_parser(name)
    for name in ["record","preview","publish"]:
        hint = "直接公开一个固定分类，账号及发布时间可见" if name=="publish" else None
        parser=sub.add_parser(name,help=hint,description=hint)
        parser.add_argument("topic",choices=sorted(TOPICS))
        if name=="publish":
            parser.add_argument("--confirm",help="兼容旧预览码。省略时直接公开发布。")
    diff=sub.add_parser("compare")
    diff.add_argument("before",type=Path)
    diff.add_argument("after",type=Path)
    a=p.parse_args()
    if a.action=="compare":
        result={"本地候选，非错误判定":{k:TOPICS[k] for k in compare(a.before,a.after)}}
    elif a.action=="list":
        result=TOPICS
    elif a.action=="summary":
        result=Counter(TOPICS[t] for t,_,_ in reports())
    else:
        with lock(STATE):
            if a.action=="record":
                result=record(a.topic,STATE)
            elif a.action=="history":
                file=STATE/"counts.json"
                counts=json.loads(file.read_bytes()) if file.exists() else {}
                result={TOPICS[k]:counts[k] for k in TOPICS if k in counts}
            elif a.action=="preview":
                result=preview(a.topic,STATE)
            elif a.action=="cancel":
                (STATE/"pending.json").unlink(missing_ok=True)
                result={"status":"已取消"}
            else:
                result=publish(a.topic,a.confirm,STATE)
    print(json.dumps(result,ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except (ValueError,OSError,KeyError,subprocess.SubprocessError,ImportError) as exc:
        import sys
        if sys.argv[1:2]==["compare"]:
            print("本地比较未完成。请核对毫米制副本和现有转换器路径。未发送反馈。",type(exc).__name__)
        else:
            print("未完成，请检查本地文件、依赖、账号和网络。如已请求发布，先到 Issues 核实。",type(exc).__name__)
        raise SystemExit(1)
