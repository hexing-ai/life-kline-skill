#!/usr/bin/env python3
"""整理本次封面配置，在新目录里编译和运行本地排版器。"""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent

def one(value, field):
    if not isinstance(value, str) or not value.strip() or len(value.splitlines()) != 1 or len(value) > 150 or "\x00" in value:
        raise ValueError(f"{field} 需要一行简短文字")
    return value.strip().replace("|", "")

def pair(value, field):
    if not isinstance(value, list) or len(value) != 2:
        raise ValueError(f"{field} 需要两行")
    return [one(t, field) for t in value]

def configure(profile, root):
    d = json.loads(profile.read_text(encoding="utf-8-sig"))
    if not isinstance(d, dict):
        raise ValueError("字段应为 JSON 对象")
    spec = d.get("cover", {})
    if not isinstance(spec, dict):
        raise ValueError("请检查 cover 字段")
    name = one(d.get("name"), "name")
    if not name or name in (".", "..") or any(ch in name for ch in "/\\:"):
        raise ValueError("姓名不可为空或含路径分隔符")
    if spec.get("plate") and spec.get("portrait"):
        raise ValueError("cover.plate 和 cover.portrait 二选一")
    path = spec.get("plate") or spec.get("portrait") or d.get("portrait")
    if not isinstance(path, str) or not path or Path(path).is_absolute():
        raise ValueError("请指定资料目录内的肖像或无字底图相对路径")
    src = (root / path).resolve(strict=True)
    if not src.is_file() or not src.is_relative_to(root):
        raise ValueError("图片不在本人物的资料目录内")
    # 旧分镜也可以试排。正式制作时由 Codex 依据原资料写短句，避免文意被裁断。
    birth = d.get("birth")
    label = (f"{birth//10%10}0后 · " if type(birth) is int and 1900<=birth<=2099 else "") + name
    events = d.get("events") or []
    if "lines" in spec:
        lines = spec["lines"]
    elif len(events)>=2:
        lines = [events[0]["main"], events[-1]["main"]]
    else:
        lines = d.get("opening")
    notes = spec.get("notes")
    if notes is None:
        notes = [events[0]["sub"], events[-1]["sub"]] if len(events)>=2 else d.get("opening")
    if "lines" not in spec or "notes" not in spec:
        print("封面使用已有分镜试排，请在交付前检查两行主句和说明。",flush=True)
    focus = spec.get("focus", None if spec.get("portrait") else d.get("portrait_focus"))
    if focus is not None and not (isinstance(focus,list) and len(focus)==2 and all(type(v) in (int,float) and 0<=v<=1 for v in focus)):
        raise ValueError("封面焦点应为 [x,y]，各值在 0–1 之间")
    widths = spec.get("smallWidths")
    if widths is not None and not (isinstance(widths,list) and len(widths)==3 and all(type(v) in (int,float) and 1<=v<=340 for v in widths)):
        raise ValueError("小字宽度参数错误")
    params = dict(name=name,label=one(spec.get("label",label),"label"),lines=pair(lines,"lines"),
                  notes=pair(notes,"notes"),focus=focus,smallWidths=widths,prepared=bool(spec.get("plate")))
    credit = spec.get("credit", "" if spec.get("portrait") or spec.get("plate") else d.get("portrait_credit",""))
    return src,params,credit

def run(profile, source, out):
    if out.exists() or out.is_symlink() or out.is_relative_to(source) or out.is_relative_to(HERE):
        raise ValueError("请在素材和模板外指定尚不存在的目录")
    src,data,credit = configure(profile,source)
    if not shutil.which("swiftc"):
        raise ValueError("封面需要 Mac 上的 Swift 编译器，请检查 Xcode 命令行工具")
    out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent,prefix=".cover-") as td:
        tmp=Path(td)
        dest=tmp/"封面"
        dest.mkdir()
        runner=tmp/"typeset"
        settings=tmp/"params.json"
        settings.write_text(json.dumps(data,ensure_ascii=False,allow_nan=False),encoding="utf-8")
        subprocess.run(["swiftc","-O",str(HERE/"main.swift"),str(HERE/"Background.swift"),"-o",str(runner)],check=True)
        subprocess.run([str(runner),str(settings),str(src),str(dest)],check=True)
        # 编辑包自带这个人物的原料、配置和排版代码，不依赖桌面模板。
        photo="输入"+(src.suffix.lower() if src.suffix.lower() in {".png",".jpg",".jpeg",".webp",".heic",".heif",".tif",".tiff",".avif"} else ".img")
        shutil.copyfile(src,dest/photo)
        for f in ("生成.py","main.swift","Background.swift"):
            shutil.copyfile(HERE/f,dest/f)
        cfg={k:v for k,v in data.items() if k not in ("name","prepared") and v is not None}
        cfg["plate" if data["prepared"] else "portrait"]=photo
        cfg["credit"]=credit
        (dest/"封面.json").write_text(json.dumps({"name":data["name"],"cover":cfg},indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
        (dest/"重新出图.txt").write_text("修改本目录的封面.json 后，在此目录执行以下命令，结果会另存。\npython3 -B 生成.py --输出 ../封面改稿\n再次改稿请用新的输出目录。只改字时可删除 cover.portrait 并将 cover.plate 设为 底图校样.png，直接复用本次底图。\n",encoding="utf-8")
        (dest/"封面.png").rename(dest/(data["name"]+"-抖音封面.png"))
        dest.rename(out)
    print("封面已生成 ·",out/(data["name"]+"-抖音封面.png"),flush=True)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--分镜",type=Path,default=HERE/"封面.json",dest="profile")
    p.add_argument("--素材",type=Path,default=HERE,dest="src")
    p.add_argument("--输出",type=Path,required=True,dest="out")
    a=p.parse_args()
    try:
        run(a.profile.resolve(strict=True),a.src.resolve(strict=True),a.out.resolve())
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError) as error:
        sys.exit(f"封面生成失败 · {error}")
