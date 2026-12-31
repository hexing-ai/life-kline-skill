#!/usr/bin/env python3
"""从整理好的分镜和只读人物资料生成一个独立工程。"""
import argparse,json,math,sys,shutil,subprocess as sp,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parent
ENGINE=ROOT/"engine"
sys.dont_write_bytecode=True
sys.path.insert(0,str(ENGINE))

def load(cli):
    if cli.music is not None or cli.offset:
        if cli.index or cli.cover_only:
            raise ValueError("选图或仅封面时无需配乐")
        if not math.isfinite(cli.offset) or cli.offset < 0 or not cli.music:
            raise ValueError("请同时指定 --配乐，起点须为非负秒数")
        track=cli.music.expanduser().resolve(strict=True)
        if track.suffix.lower() != ".mp3" or not track.is_file():
            raise ValueError("--配乐 需要可读取的本地 MP3 文件")
    src=cli.source.resolve(strict=True)
    out=cli.output.resolve()
    if not src.is_dir() or out.is_relative_to(src) or out.is_relative_to(ROOT):
        raise ValueError("工程需另存于模板和人物资料以外的独立目录")
    if out.exists() or out.is_symlink():
        raise ValueError("目标已存在，请新建其他目录，不覆盖原稿")
    if cli.index:
        if cli.cover_only:
            raise ValueError('仅封面模式请同时提供 --分镜')
        from scan import inventory
        inventory(src,out)
        return
    profile=cli.profile.resolve(strict=True)
    module=ROOT/"封面"/"生成.py"
    def cover(dest):
        sp.run([sys.executable,"-B",str(module),"--分镜",str(profile),"--素材",str(src),"--输出",str(dest)],check=True)
    if cli.cover_only:
        if not module.is_file():
            raise ValueError("模板未包含封面模块")
        cover(out)
        return
    import intake
    out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent,prefix=".prepare-") as tmp:
        folder=Path(tmp)/"工程"
        shutil.copytree(ENGINE,folder,ignore=shutil.ignore_patterns("*.pyc","__pycache__",".DS_Store","intake.py","scan.py"))
        info=intake.prepare(profile,src,folder)
        # 工程保留可重渲的本地配乐。起点仅由本次命令行控制，不采信外部 JSON。
        info["bgm_start"]=cli.offset
        if cli.music:
            shutil.copyfile(track,folder/"参考"/"配乐.mp3")
        (folder/"人物.json").write_text(json.dumps(info,ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf-8")
        for e in info["events"]:
            if e["sub"].count("|")%2:
                raise ValueError("副句里的高亮标记需要成对出现")
            for key,limit in [("accent",8),("date",16)]:
                if key in e and (not isinstance(e[key],str) or len(e[key])>limit):
                    raise ValueError(f"{key} 应是最多 {limit} 字的短句")
        folder.rename(out)
    def launch(script,*args):
        sp.run([sys.executable,"-B",str(out/"render"/script),*map(str,args)],cwd=out,check=True)
    launch("review.py")
    cover_failed=False
    if not cli.skip_cover and module.is_file() and info.get("cover") is not False:
        try:
            cover(out/"封面")
        except sp.CalledProcessError:
            cover_failed=True
            print("本次封面未完成。视频照常制作，稍后可单独补做封面。",file=sys.stderr)
    if not cli.preview:
        movie=out/(info["name"]+"-人生K线.mp4")
        launch("build.py","--out",movie,"--jobs",cli.jobs)
        launch("review.py",movie)
    print("已另存至",out)
    if cover_failed:
        sys.exit("视频流程已完成。请检查上述封面提示，使用 --仅封面 在新目录重试。")

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    group=parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--分镜","--profile",type=Path,dest="profile")
    group.add_argument("--选图","--index",action="store_true",dest="index")
    parser.add_argument("--素材","--source",type=Path,required=True,dest="source")
    parser.add_argument("--输出","--out",type=Path,required=True,dest="output")
    parser.add_argument("--仅预览","--preview",action="store_true",dest="preview")
    parser.add_argument("--配乐","--music",type=Path,dest="music",help="可选，本地 MP3。保留至少 41.44 秒可用音频")
    parser.add_argument("--配乐起点","--music-start",type=float,dest="offset",default=0.0,help="自选配乐的起始秒数，默认 0")
    modes=parser.add_mutually_exclusive_group()
    modes.add_argument("--仅封面","--cover-only",action="store_true",dest="cover_only",help="单独生成封面，无需视频分镜和配乐")
    modes.add_argument("--不做封面","--no-cover",action="store_true",dest="skip_cover",help="只运行原视频流程")
    parser.add_argument("-j","--jobs",type=int,choices=range(1,17),default=4)
    try:
        load(parser.parse_args())
    except (ValueError,OSError,sp.CalledProcessError,ImportError) as e:
        sys.exit(f"制作中止 · {e}")
