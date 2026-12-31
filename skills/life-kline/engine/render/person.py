"""每个成片工程只读本目录的 JSON、照片和音频。姓名与年份来自本次分镜。"""
from pathlib import Path
import json
from director import cuts_for, END

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "素材" / "raw"
P = json.loads((ROOT / "人物.json").read_text(encoding="utf-8-sig"))
NAME = P["name"]
BIRTH = P.get("birth")
EVENTS = P["events"]
FOCUS = P.get("focus_map", {})
FACE_HEIGHT = P.get("face_height", {})
OPEN_LINES = P["opening"]
OPEN_CREDIT = P.get("portrait_credit", "")
OPEN_SIZE = 55
DUR, IN_FRAME = 42.3, 26
PLAY_SECONDS = (round(30 * DUR) - IN_FRAME) / 30
FAR_CANDLES = True
BGM_FILE = "../参考/配乐.mp3"
BGM_START = P.get("bgm_start", 0.0)
OUT_NAME = NAME + "-人生K线.mp4"
PULLBACK_FRAMES = 47

def b(k):
    return round(0.016 + 0.43153 * k, 3)

UP, DN = (226, 58, 52), (34, 186, 104)
YEL, WHITE, GRAY, LGRAY = (255, 204, 64), (240, 240, 236), (170, 170, 165), (200, 200, 195)
GOLD_ART = ((255, 250, 235), (255, 168, 50))
CURVE_RGB = (255, 217, 153)
FADEOUT = (DUR - .9, DUR)
PORTRAIT = ("portrait", 0.0, b(6))
TIMES_F = cuts_for(len(EVENTS)) + [END]
EV, BG, BIGNUM = [], [], []
CREDITS = {"night": P.get("night_credit", "")}
SCENE_LOOKS = {"night": ("night", "gold", .26, .32, 1.24), "portrait": ("dawn", "gold", .205, .69, 1.22)}
STYLES = [
    ("dawn","sky",.34,.64,1.18), ("ice","ice",.23,.34,1.08),
    ("honey","gold",.25,.68,1.07), ("rust","amber",.20,.29,1.30),
    ("night","sky",.27,.67,1.38), ("violet","lilac",.29,.30,1.22),
    ("ice","mint",.32,.27,1.10), ("night","ice",.20,.60,1.27),
    ("violet","lilac",.25,.28,1.20), ("ice","sky",.29,.73,1.16),
    ("amber","amber",.24,.33,1.32), ("honey","gold",.245,.69,1.18)]
for i,e in enumerate(EVENTS):
    start, end = TIMES_F[i]/30, TIMES_F[i+1]/30
    stem = f"s{i+1:02d}"
    EV.append((e["year"],start,end,e["main"],e["sub"],stem))
    BG.append((start,stem))
    CREDITS[stem]=e.get("credit","")
    look = STYLES[round(i*11/(len(EVENTS)-1))]
    if i and EVENTS[i-1]["score"] - e["score"] >= 24:
        look = ("crisis","ruby",.41,.61,1.20)
    elif i and i < len(EVENTS)-1 and EVENTS[i-1]["score"] - e["score"] <= -40:
        look = ("ice","mint",.32,.27,1.10) if i < len(EVENTS)*.75 else ("amber","amber",.24,.33,1.32)
    SCENE_LOOKS[stem]=look
    if e.get("accent"):
        BIGNUM.append((start,end,str(e["accent"])))
BG.append((END/30,"night"))
ZOOM = [(0, 1.0), (END/30,"fit")]
O = [dict(t0=END/30, t1=DUR+1, y=.14, lines=[
    dict(s=txt,size=size,col=c,d=0.0) for txt,size,c in zip(P["summary"], (56,44,33), (WHITE,YEL,LGRAY))])]
