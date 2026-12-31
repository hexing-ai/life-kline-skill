"""基于同一渲染器检查真实画面、时间线和声音。"""
import os, sys, csv, json, shutil, subprocess as sp, math, argparse, tempfile
from pathlib import Path
import build, sfx, person as p, staging as st, render as film, chart
import numpy as np
from PIL import Image, ImageDraw, ImageFont

def check(ok, msg):
    if not ok:
        raise ValueError(msg)

def table(path,header,rows):
    with path.open("w",encoding="utf-8-sig",newline="") as f:
        w=csv.writer(f)
        w.writerow(header)
        for row in rows:
            w.writerow(["'"+s if isinstance(s,str) and s.lstrip().startswith(("=","-","+","@")) else s for s in row])

def prepare(folder):
    folder.mkdir(parents=True,exist_ok=True)
    cues=sfx.cues()
    points=[x["frame"] for x in cues if x["kind"]=="02"]
    check(points==[a-p.IN_FRAME for a,_,_ in st.RINGS],"声音和光环未对齐")
    check(all(st.exposure(k)==0 and film.pos(k)==film.pos(a) for a,b in st.HOLDS for k in range(a,b)), "停顿期间背景或折线有变化")
    check(all(abs(float(film.value(n))-e["score"])<.001 for n,e in zip(st.SHORT,p.EVENTS)), "片尾标签位置与事件指数不一致")
    table(folder/"声音.csv",["类型","成片帧","文件起秒","击中秒","持续秒","音量dB"],
          [("片尾 B" if c["kind"]=="B" else ("02 完整" if c["mode"]=="full" else "02 短尾"), c["frame"],round(c["seconds"],4),round(c["hit_seconds"],4),round(c["duration"],3),round(c["db"],2)) for c in cues])
    table(folder/"分镜.csv",["幕","年份","主句","副句","片尾标签","剧情值","开始秒","停顿始秒","停顿帧数","图片","来源"],
          [(i+1, e["year"],e["main"],e["sub"].replace("|",""),e["tag"],e["score"],round((st.CUTS[i]-p.IN_FRAME)/30,3),
            round((st.HOLDS[i][0]-p.IN_FRAME)/30,3) if i<len(st.HOLDS) else "", st.HOLDS[i][1]-st.HOLDS[i][0] if i<len(st.HOLDS) else 0,e["image"],e.get("credit","")) for i,e in enumerate(p.EVENTS)])
    build.FF=[build.ffmpeg(),"-nostdin","-hide_banner","-v","error","-xerror"]
    with tempfile.TemporaryDirectory(dir=folder) as td:
        build.mix(p,Path(td),p.PLAY_SECONDS)
    # 每次生成一页，逐幕拍摄实际合成画面，包含完整光圈和片尾构图。
    frames={0:"首帧",12:"开场",chart.FIT_END+24-p.IN_FRAME:"片尾全貌"}
    for j,(a,knots) in enumerate(st.SHOTS):
        frames[(a+knots[-1][0])//2-p.IN_FRAME]=f'{j+1:02d}   {p.EVENTS[j]["year"]}'
    for f,_,_ in st.RINGS:
        if st.at_hold(f):
            frames[f+9-p.IN_FRAME]="停顿 · 双环"
    frames=sorted(frames.items())
    sheet=Image.new("RGB",(1440,math.ceil(len(frames)/3)*311+86),"#0c1018")
    draw=ImageDraw.Draw(sheet)
    draw.text((15,21),p.NAME+"    /    人生 K 线",font=film.font(32,1),fill="#f3d6a0")
    draw.text((1420,29),"1920 × 1080    /    30 fps    /    41.43 s",font=film.tfont(20),anchor="ra",fill="#babec9")
    for k,(f,label) in enumerate(frames):
        im=Image.fromarray(film.render(f))
        if label in ("首帧","开场","片尾全貌"):
            im.save(folder/(label+".jpg"),quality=96,subsampling=0)
        x,y=k%3*480,k//3*311+79
        sheet.paste(im.resize((472,266),Image.Resampling.LANCZOS),(x+4,y))
        draw.text((x+12,y+274),label,font=film.font(19,1),fill="#f2e9d7")
        draw.text((x+460,y+275),f"{f/30:.2f} s",font=film.tfont(16),anchor="ra",fill="#bdcbe4")
    sheet.save(folder/"镜头总览.jpg",quality=94,subsampling=0)
    print(f'分镜自检通过，共 {len(p.EVENTS)} 幕，{len(points)} 次光环，{sum(c["kind"]=="02" and c["mode"]=="full" for c in cues)} 次完整余震。',flush=True)

def verify(video,folder):
    import cv2 as cv
    cap=cv.VideoCapture(str(video))
    check((cap.get(3),cap.get(4),cap.get(5))==(1920.,1080.,30.),"规格错误")
    frames=0
    while cap.grab():
        frames+=1
    cap.release()
    check(frames==film.NF,"画面未能解码到片尾")
    ff=build.ffmpeg()
    build.FF=[ff,"-nostdin","-v","error","-xerror"]
    build.check_track(video,p.PLAY_SECONDS)
    pcm=sp.check_output(build.FF+["-i",str(video),"-vn","-ar","44100","-ac","2","-f","f32le","-"])
    y=np.frombuffer(pcm,"<f4").reshape(-1,2)
    check(0<=len(y)-frames*1470<1024 and np.max(abs(y))<1,"音轨异常")
    with tempfile.TemporaryDirectory(dir=folder) as td:
        ref=sfx._read(build.mix(p,Path(td),p.PLAY_SECONDS))
    # 静音片段的相关系数无定义，直接核验解码后仍然足够安静。
    scores=[]
    for k in range(0,len(ref),14700):
        original=ref[k:k+14700].ravel()
        decoded=y[k:k+14700].ravel()[:len(original)]
        if np.std(original)<1e-4:
            check(np.max(abs(decoded-original))<0.01,"静音处有异常声音")
            continue
        corr=float(np.corrcoef(decoded,original)[0,1])
        check(math.isfinite(corr),"音轨相关性无法计算")
        scores.append(corr)
    check(scores,"音轨全部静音")
    score=min(scores)
    check(score>.965,"请检查导出后的音轨是否与预混一致")
    result=dict(name=p.NAME,frames=frames,seconds=round(frames/30,4),width=1920,height=1080,fps=30,
                scenes=len(st.CUTS),rings=len(st.RINGS),audio_peak_db=round(float(20*np.log10(np.max(abs(y)))),2),audio_correlation_min=round(score,5))
    (folder/"成片检查.json").write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
    print("成片检查通过",result)

if __name__=="__main__":
    folder=p.ROOT/"校样"
    if len(sys.argv)==1:
        prepare(folder)
    else:
        folder.mkdir(exist_ok=True)
        verify(Path(sys.argv[1]),folder)
