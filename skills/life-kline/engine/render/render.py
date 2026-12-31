# build.py 合成全片，review.py 预览分镜。
# 单一连续场景：K 线从头长到尾，镜头平滑跟随
import sys, os, math, subprocess, functools
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageOps

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from line import *
import chart, atmosphere
import scene_color
import composition

W, H, FPS = 1920, 1080, 30
NF = round(PLAY_SECONDS * FPS)
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "素材", "raw")
SONG = "/System/Library/Fonts/Supplemental/Songti.ttc"  # 6=Regular 1=Bold 0=Black
TIMESB = "/System/Library/Fonts/Supplemental/Times New Roman Bold.ttf"


def ease(x):
    x = min(max(x, 0), 1)
    return 1 - (1 - x) ** 3


def back(x):
    x = min(max(x, 0), 1)
    c = 1.7
    return 1 + (c + 1) * (x - 1) ** 3 + c * (x - 1) ** 2


# ---------- 文字：纯色 + 柔和阴影 ----------
@functools.lru_cache(None)
def font(size, idx=6):
    return ImageFont.truetype(SONG, size, index=idx)


TIMES = "/System/Library/Fonts/Supplemental/Times New Roman.ttf"
LATIN = set("0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ.,%+-–:/?!'()$£ ")


@functools.lru_cache(None)
def tfont(size, bold=False):
    return ImageFont.truetype(TIMESB if bold else TIMES, int(size * 1.12))


def text_mask(s, size, track=0, idx=6, bold=False):
    """中文宋体 + 数字英文 Times New Roman，支持字间距；返回 L 图、pad、文字宽"""
    pad = size // 2
    items = []
    for k, txt in runs(s):
        f = tfont(size, bold) if k else font(size, idx)
        if track:
            for ch in txt:
                items.append((f, ch, f.getlength(ch) + track))
        else:
            items.append((f, txt, f.getlength(txt)))
    tw = int(sum(a[2] for a in items) - (track if track else 0)) + 2
    w, h = tw + pad * 2, int(size * 1.4) + pad * 2
    m = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(m)
    x, base = pad, pad + size * 1.0
    for f, txt, adv in items:
        d.text((x, base), txt, font=f, fill=255, anchor="ls")
        x += adv
    return m, pad, tw


def runs(s):
    out = []
    for ch in s:
        k = ch in LATIN and not (ch == " " and out and not out[-1][0])
        if out and out[-1][0] == k:
            out[-1][1] += ch
        else:
            out.append([k, ch])
    return out


@functools.lru_cache(512)
def text_img(s, size, col, track=0, idx=6):
    """数字/英文 Times New Roman，中文宋体；纯色 + 柔和阴影"""
    white = tuple(col) == tuple(WHITE)  # 白色字用宋体 Bold + Times Bold
    m, pad, tw = text_mask(s, size, track, 1 if white else idx, white or idx == 1)
    w, h = m.size
    off = max(2, size // 18)
    sh = Image.new("L", (w, h), 0)
    sh.paste(m, (off, off))
    sh = (
        np.asarray(sh.filter(ImageFilter.GaussianBlur(max(2, size / 12)))).astype(np.float32) / 255 * 0.85
    )
    a = np.asarray(m).astype(np.float32) / 255
    out = np.zeros((h, w, 4), np.float32)
    out[..., :3] = a[..., None] * np.array(col, np.float32) / 255
    out[..., 3] = np.maximum(a, sh)
    return out, pad, tw


@functools.lru_cache(64)
def art_img(s, size, top, bot):
    """艺术大字：宋体 Black + 立体厚度 + 渐变填充 + 红青色差 + 辉光"""
    m, pad, tw = text_mask(s, size, 0, 0, True)
    w, h = m.size
    a = np.asarray(m).astype(np.float32) / 255

    def sh(arr, dx, dy):
        return np.roll(np.roll(arr, dy, 0), dx, 1)

    top, bot = np.array(top, np.float32) / 255, np.array(bot, np.float32) / 255
    rgb = np.zeros((h, w, 3), np.float32)
    al = np.zeros((h, w), np.float32)
    # 辉光
    g = np.asarray(m.filter(ImageFilter.GaussianBlur(size / 5))).astype(np.float32) / 255
    rgb += g[..., None] * bot * 0.55
    al = np.maximum(al, g * 0.55)
    # 立体厚度
    dep = max(3, size // 22)
    for k in range(dep, 0, -1):
        e = sh(a, k // 2, k)
        rgb = rgb * (1 - e[..., None]) + e[..., None] * bot * 0.28
        al = np.maximum(al, e)
    # 色差
    ca = max(2, size // 40)
    r_, c_ = sh(a, -ca, 0), sh(a, ca, 0)
    rgb = rgb * (1 - r_[..., None] * 0.8) + r_[..., None] * np.array([1, 0.2, 0.25]) * 0.8
    rgb = rgb * (1 - c_[..., None] * 0.8) + c_[..., None] * np.array([0.2, 0.85, 1]) * 0.8
    al = np.maximum(al, np.maximum(r_, c_) * 0.8)
    # 渐变填充
    ys = np.where(a.max(1) > 0.5)[0]
    y0, y1 = (ys.min(), ys.max()) if len(ys) else (0, h)
    gy = np.clip((np.arange(h) - y0) / max(1, y1 - y0), 0, 1)[:, None, None]
    fill = top * (1 - gy) + bot * gy
    rgb = rgb * (1 - a[..., None]) + fill * a[..., None]
    al = np.maximum(al, a)
    out = np.zeros((h, w, 4), np.float32)
    out[..., :3] = rgb
    out[..., 3] = al
    return out, pad, tw


def paste_rgba(cv, im, x0, y0, alpha=1.0, scale=1.0):
    if scale != 1.0:
        h, w = im.shape[:2]
        p = Image.fromarray((np.clip(im, 0, 1) * 255).astype(np.uint8)).resize(
            (max(1, int(w * scale)), max(1, int(h * scale))), Image.BILINEAR
        )
        im = np.asarray(p).astype(np.float32) / 255
    h, w = im.shape[:2]
    x0, y0 = int(x0), int(y0)
    xa, ya, xb, yb = max(x0, 0), max(y0, 0), min(x0 + w, W), min(y0 + h, H)
    if xa >= xb or ya >= yb:
        return
    sub = im[ya - y0 : yb - y0, xa - x0 : xb - x0]
    al = sub[..., 3:] * alpha
    cv[ya:yb, xa:xb] = cv[ya:yb, xa:xb] * (1 - al) + sub[..., :3] * al


def paste_left(cv, s, size, col, x, y, alpha=1.0, track=0, idx=6, align="left", reveal=None):
    im, px, tw = text_img(s, size, col, track, idx)
    if align == "right":
        x -= tw
    elif align == "center":
        x -= tw / 2
    h, w = im.shape[:2]
    x0, y0 = int(x - px), int(y - px - size * 0.15)
    xa, ya, xb, yb = max(x0, 0), max(y0, 0), min(x0 + w, W), min(y0 + h, H)
    if xa >= xb or ya >= yb:
        return
    sub = im[ya - y0 : yb - y0, xa - x0 : xb - x0]
    al = sub[..., 3:] * alpha
    k = alpha
    if reveal is not None:  # 从左到右显现，前沿 60px 柔边
        fe = 60.0
        xs = np.arange(xa - x0, xb - x0, dtype=np.float32) - px
        r = np.clip((reveal * (tw + fe) - xs) / fe, 0, 1)[None, :, None]
        al = al * r
        k = alpha * r
    cv[ya:yb, xa:xb] = cv[ya:yb, xa:xb] * (1 - al) + sub[..., :3] * k


# ---------- 背景 ----------
BG_COLOR = globals().get("BG_COLOR", 0.9)
BG_ALPHA = globals().get("BG_ALPHA", 0.32)
BG_SAT = globals().get("BG_SAT", 1.6)


@functools.lru_cache(6)
def bg_img(index):
    name = BG[index][1]
    c = composition.compose(index, name).astype(np.float32) / 255
    lum = np.einsum("...i,i->...", c, np.array([0.3, 0.59, 0.11], np.float32))[..., None]
    g = lum * TINT
    c = np.clip(lum + (c - lum) * BG_SAT, 0, 1)
    out = g * (1 - BG_COLOR) + c * BG_COLOR
    out[::4] *= 0.8
    return scene_color.photo((out * 255).astype(np.uint8), index, BG_ALPHA)


def zoom_crop(a, z):
    h, w = a.shape[:2]
    cw, ch = min(int(w / z / 1.12), w), min(int(h / z / 1.12), h)
    x0, y0 = (w - cw) // 2, (h - ch) // 2
    im = Image.fromarray(a[y0 : y0 + ch, x0 : x0 + cw]).resize((W, H), Image.BILINEAR)
    return np.asarray(im).astype(np.float32) / 255


XX = np.linspace(0, 1, W)[None, :]
YY = np.linspace(0, 1, H)[:, None]
BGMASK = (
    np.clip(1 - np.abs(YY - 0.5) / 0.65, 0, 1) ** 0.6 * (0.45 + 0.55 * np.clip((XX - 0.25) / 0.35, 0, 1))
).astype(np.float32)
TINT = np.array([1.0, 0.93, 0.82], np.float32)


def bg_at(t):
    f = round(t * 30)
    # t 和时间戳以导出帧为准。停顿阶段不加载、不混合任何照片。
    a = exposure(f) if f >= 82 else 0.0
    if a == 0.0:
        return np.zeros((H, W, 3), "f")
    idx = section(f) if f < chart.FIT_START else len(EV)
    tb, nm = BG[idx]
    nxt = BG[idx + 1][0] if idx + 1 < len(BG) else DUR
    p = max(0.0, (t - tb) / max(0.1, nxt - tb))
    if idx == len(EV):
        # 维持确认稿的夜景推近速度，进入全景后逐渐放缓，避免二次切镜。
        p = max(0.0, (t - tb) / (b(88) - tb))
        if p > 0.82:
            p = 0.82 + 0.38 * (1 - math.exp(-(p - 0.82) / 0.38))
    g = zoom_crop(bg_img(idx), 1.0 + 0.06 * p)
    if idx == len(EV):
        k = scene_color.blend((t - tb) / 0.4)
        if k < 1:
            g = g * k + zoom_crop(bg_img(idx - 1), 1.06) * (1 - k)
    return g * a


def draw_grid(cv, camx, z):
    lay = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(lay)
    hy = int(H * 0.74)
    for k in range(1, 16):
        y = hy + k**1.7 * 5
        if y < H:
            d.line([(0, y), (W, y)], fill=90)
    off = (camx * z * 0.6) % 120
    for k in range(-30, 31):
        d.line([(W * 0.6 + (k * 120 - off) * 0.25, hy), (W * 0.6 + (k * 120 - off) * 4.5, H)], fill=90)
    m = np.asarray(lay).astype(np.float32) / 255 * np.clip((YY - 0.74) / 0.08, 0, 1)
    cv += m[..., None] * np.array([0.5, 0.45, 0.42], np.float32) * 0.3


# ---------- 人像 ----------
PMASK = (np.clip((XX - 0.29) / 0.22, 0, 1) ** 1.2 * np.ones((H, 1))).astype(np.float32)


def portrait(name, z):
    return composition.portrait(name, z) * PMASK[..., None]


# ---------- 静态层 ----------
R = np.sqrt(np.linspace(-1, 1, W)[None, :] ** 2 + np.linspace(-1, 1, H)[:, None] ** 2 * 0.8)
VIG = np.clip(1.13 - R * 0.52, 0.28, 1).astype(np.float32)
EDGE = np.clip((R - 0.75) / 0.6, 0, 1).astype(np.float32)
GRAIN = [
    np.random.RandomState(k)
    .normal(0, 0.012, (H // 2, W // 2))
    .astype(np.float32)
    .repeat(2, 0)
    .repeat(2, 1)
    for k in range(6)
]
DUST = np.random.RandomState(3).rand(45, 3)

WIPE = 0.5  # 片中主句从左到右显现时长（秒）


@functools.lru_cache(512)
def fitted(text, size, width, idx=1, track=0):
    def measure(sz):
        return sum((tfont(sz,idx in (0,1)) if k else font(sz,idx)).getlength(part)
                   for k,part in runs(text))+max(0,len(text)-1)*track+4
    while measure(size)>width and size>12:
        size=max(12,min(size-1,int(size*width/measure(size))))
    return size

def opening(cv, t):
    # 沿用最初的标题字模、渐变、红青边与暗角。文案共用一次入场。
    fade = step((PORTRAIT[2] - t) / 0.23)
    x = 70
    y = H * 0.26
    paste_left(cv, "人生K线", 26, GRAY, x, y, fade, track=12)
    namey = y + 26 * 1.45
    title_size = fitted(NAME,104,822,0)
    im, px, _ = art_img(NAME,title_size,*GOLD_ART)
    paste_rgba(cv, im, x - px, namey - px - title_size * 0.15, fade)


def opening_lines(cv, t):
    f = round(t * 30) - IN_FRAME
    fade = step((PORTRAIT[2] - t) / 0.23)
    x = 70
    s = step((f - 1) / 7)
    if s > 0:
        size = min(fitted(line,OPEN_SIZE,805) for line in OPEN_LINES)
        for j, line in enumerate(OPEN_LINES):
            paste_left(cv, line, size, WHITE, x, 478 + j * 82 + 14 * (1 - s), s * fade * 0.91)


def overlay_text(cv, t):
    if t < PORTRAIT[2]:
        return
    for o in O:
        if not (o["t0"] <= t < o["t1"]):
            continue
        lt = t - o["t0"]
        out = min(1, (o["t1"] - t) / 0.15)
        y = H * o.get("y", 0.155)
        for ln in o["lines"]:
            a = lt - ln["d"]
            if a < 0:
                continue
            s = ln["s"]
            yy = y + (1 - ease(a / 0.2)) * 12
            al = min(1, a / 0.15) * out
            if ln.get("art"):
                im, px, _ = art_img(s, ln["size"], *ln["art"])
                paste_rgba(cv, im, 70 - px, yy - px - ln["size"] * 0.15, al)
            else:
                paste_left(cv, s, fitted(s,ln["size"],1280), ln["col"], 70, yy, al, ln.get("track", 0))
            y += ln["size"] * 1.45


def idx_val(v):
    return int(round(800 + v * 85))


def tri(cv, x, y, s, col, up):
    lay = Image.new("L", (int(s) + 2, int(s) + 2), 0)
    d = ImageDraw.Draw(lay)
    d.polygon([(0, s), (s / 2, 0), (s, s)] if up else [(0, 0), (s / 2, s), (s, 0)], fill=255)
    m = np.asarray(lay).astype(np.float32)[..., None] / 255
    h, w = m.shape[:2]
    x, y = int(x), int(y)
    cv[y : y + h, x : x + w] = cv[y : y + h, x : x + w] * (1 - m) + m * np.array(col, np.float32) / 255


def hud(cv, t, i):
    """左上人名；右上 年份 / 年龄 / 人生指数 / 指数值 / 涨跌"""
    paste_left(cv, NAME, fitted(NAME,38,680,1,6), WHITE, 70, 78, 0.92, 6, 1)
    f = round(t * 30)
    v = value(f)
    o = value(CUTS[i] - 1)
    event_year = EV[i][0]
    yr = str(event_year)
    R_ = W - 60
    paste_left(cv, yr, 92, (225, 225, 220), R_, 40, 0.92, 2, align="right")
    info = []
    if EVENTS[i].get("date"):
        info.append(EVENTS[i]["date"])
    if BIRTH is not None:
        info.append(f"约 {event_year-BIRTH} 岁")
    if info:
        detail = "   ·   ".join(info)
        paste_left(cv,detail,fitted(detail,24,385,6,4),LGRAY,R_,150,.9,4,align="right")
    paste_left(cv, "人生指数", 18, GRAY, R_, 184, 0.8, 6, align="right")
    paste_left(cv, f"{idx_val(v):,}", 40, (230, 230, 225), R_, 212, 0.95, align="right")
    pct = (idx_val(v) - idx_val(o)) / idx_val(o) * 100
    up = pct >= 0
    col = UP if up else DN
    s = f"{abs(pct):.1f}%"
    tw = text_img(s, 22, col, 0, 6)[2]
    paste_left(cv, s, 22, col, R_, 262, 1, align="right")
    tri(cv, R_ - tw - 22, 266, 14, col, up)


@functools.lru_cache(8)
def hollow(s):
    m, pad, tw = text_mask(s, 300, 0, 0, True)
    a = np.asarray(m.filter(ImageFilter.MaxFilter(5))).astype(np.float32) - np.asarray(m).astype(
        np.float32
    )
    return np.clip(a / 255, 0, 1)


def bignum(cv, t):
    for t0, t1, s in BIGNUM:
        if t0 <= t < t1:
            al = min(1, (t - t0) / 0.4, (t1 - t) / 0.4) * 0.22 * exposure(round(t * 30))
            m = hollow(s)
            h, w = m.shape
            x0 = int(W * 0.40 - (t - t0) * 22)
            y0 = int(-h * 0.22)
            xa, xb = max(x0, 0), min(x0 + w, W)
            ya, yb = max(y0, 0), min(y0 + h, H)
            if xa < xb:
                sub = m[ya - y0 : yb - y0, xa - x0 : xb - x0][..., None] * al
                cv[ya:yb, xa:xb] += sub * np.array([1, 0.9, 0.8], np.float32)


def extras(cv, t, project):
    f = round(t * 30)
    if f < chart.LABEL_START:
        return
    a0, a1 = FADEOUT
    a = step((f - chart.LABEL_START) / 12) * (1 - ease((t - a0) / (a1 - a0)))
    for n, word in SHORT.items():
        x, y = project(pos(n))[:2]
        size = fitted(word,30,112)
        tw = text_img(word,size,WHITE)[2]
        cx = min(W-35-tw/2,max(35+tw/2,float(x)))
        # 算出文字宽度覆盖区域内折线的上、下极值，给标签避让。
        wx = np.linspace(max(0,pos(n)-(tw/2+18)*ENDX/1816),
                         min(ENDX,pos(n)+(tw/2+18)*ENDX/1816),48)
        local = project(wx)[1]
        above, below = float(local.min())-size-44, float(local.max())+46
        yy = below if below <= 949 and (above<352 or below-y < y-above+48) else above
        yy = min(950,max(350,yy))
        paste_left(cv,word,size,WHITE,cx,yy,a*.89,align="center")


def slam(a):
    """拍上去：1.6 倍砸下 → 略压扁 0.95 → 回到 1"""
    if a < 0.11:
        return 1.6 - 0.65 * ease(a / 0.11)
    if a < 0.24:
        return 0.95 + 0.05 * ease((a - 0.11) / 0.13)
    return 1.0


TXT_Y = 0.20  # 文字固定位置：画面中上方


def labels(cv, t):
    """关键节点文字：固定在中上方居中，拍上去出现，停留到看完"""
    for n, (yr, k0, k1, main, sub, _) in enumerate(EV):
        t0, t1 = k0, k1
        if n and HOLDS[n-1][1]-HOLDS[n-1][0]>=18:
            t0 += .08
        if n < len(HOLDS):
            ha,hb = HOLDS[n]
            t1 = min(t1,(ha+2)/30)
        if not (t0 <= t < t1):
            continue
        a = t - t0
        out = min(1, (t1 - t) / 0.25)
        # 文字背后压暗一块，保证看清
        cv *= 1 - (0.70 if SCENE_LOOKS[EV[n][5]][0]=="crisis" else 0.50) * out * TXT_SHADE[..., None]
        # 锁住文字附近的峰值，避免后方折线与金色关键字过曝重叠。
        box = cv[166:409, 395:1525]
        cap = 1.0 - 0.78 * TXT_SHADE[166:409, 395:1525, None] * out
        high = np.maximum(0.0, box - cap)
        box[:] -= (high - high / (1 + 11 * high)) * SOFT_MASK * out
        # 两行同时渲染，共用同一缩放中心、时间与透明度。
        sc = 1.0 + 0.27 * (slam(a) - 1.0)
        alpha = out * step(a / 0.11)
        cx, cy = W / 2, H * TXT_Y + 73

        def addrun(x, y, s, size, col, idx=6):
            im, px, tw = text_img(s, size, col, 0, idx)
            paste_rgba(cv, im, cx + (x - px - cx) * sc, cy + (y - px - size * 0.15 - cy) * sc, alpha, sc)
            return tw

        main_size = fitted(main,84,1110)
        w = text_img(main,main_size,WHITE)[2]
        addrun(W / 2 - w / 2, H * TXT_Y + (84-main_size)*.6, main, main_size, WHITE)
        pieces = [
            (p, YEL if k % 2 else LGRAY, 1 if k % 2 else 6) for k, p in enumerate(sub.split("|")) if p
        ]
        subsize=fitted(sub.replace("|",""),54,1090)
        xx = W / 2 - sum(text_img(p, subsize, c, 0, i)[2] for p, c, i in pieces) / 2
        for p, c, i in pieces:
            xx += addrun(xx, H * TXT_Y + 96, p, subsize, c, i)


_yy, _xx = np.mgrid[0:H, 0:W]
TXT_SHADE = np.exp(
    -(((_xx - W / 2) / (W * 0.33)) ** 2 + ((_yy - H * (TXT_Y + 0.05)) / (H * 0.12)) ** 2)
).astype(np.float32)

SOFT_MASK = (
    np.clip(np.minimum(_yy - 166, 408 - _yy) / 52, 0, 1)
    * np.clip(np.minimum(_xx - 395, 1524 - _xx) / 99, 0, 1)
)[166:409, 395:1525, None].astype("f")


def render(f):
    f += IN_FRAME
    t = f / FPS
    cam = camera(f)
    cv = bg_at(t)
    cv *= 0.48 + 0.52 * BGMASK[..., None]
    if t < PORTRAIT[2]:
        cv *= 1 - 0.90 * min(1.0, (PORTRAIT[2] - t) / 0.42)

    cv += 0.014
    scene_color.ambient(cv, t)
    atmosphere.mist(cv, f, cam)
    draw_grid(cv, pos(f), cam[2])
    bignum(cv, t)
    project = chart.paint(cv, t)
    # 开场人像叠化
    pn, p0, p1 = PORTRAIT
    if t < p1:
        k = 1.0 - step((t - (p1 - 0.26)) / 0.26)
        pa = portrait(pn, 1.0 + 0.06 * t / p1)
        cv = cv * (1 - k * PMASK[..., None]) + pa * k
    for k, (a, bb, s) in enumerate(DUST):
        s *= step((f - 68) / 14.0)
        x = int((a * W + t * 25 * (0.5 + s)) % W)
        y = int((bb * H - t * 30 * (0.3 + s)) % H)
        r = 1 + int(s * 3)
        cv[max(0, y - r) : y + r, max(0, x - r) : x + r] += 0.25 * s
    labels(cv, t)
    overlay_text(cv, t)
    if t < PORTRAIT[2]:
        opening(cv, t)
    if t < PORTRAIT[2]:
        source = OPEN_CREDIT
        opacity = min(1, t / 0.24, (PORTRAIT[2] - t) / 0.24)
    else:
        idx = section(f) if f < chart.FIT_START else len(EV)
        tb, nm = BG[idx]
        source = CREDITS.get(nm, "")
        tnext = BG[idx + 1][0] if idx + 1 < len(BG) else DUR
        opacity = min(1.0, (t - tb) / 0.38, (tnext - t) / 0.24, (t - PORTRAIT[2]) / 0.24)

    # HUD + 进度条
    i = section(f)
    if t >= PORTRAIT[2] and t < DUR:
        hud(cv, t, i)
        y0 = H - 22
        x0, x1 = 40, W - 40
        cv[y0 : y0 + 2, x0:x1] = cv[y0 : y0 + 2, x0:x1] * 0.4 + 0.2
        xe = int(x0 + (x1 - x0) * (f - IN_FRAME) / NF)
        cv[y0 : y0 + 2, x0:xe] = np.array(YEL, np.float32) / 255
    # 轻微震动只施加在强拍，锁点时不震动。
    for hit,_,_ in RINGS:
        if 0 <= f-hit < 5 and not at_hold(f):
            gain = .5
            dy, dx = [(-6, 3), (5, -2), (-3, 1), (1, 0), (0, 0)][f - hit]
            cv = np.roll(cv, (round(dy * gain), round(dx * gain)), axis=(0, 1))
    a0, a1 = FADEOUT
    if t > a0:
        cv *= 1 - ease((t - a0) / (a1 - a0))
    cv = np.clip(cv, 0, None)
    cv = np.where(cv < 0.8, cv, 0.8 + 0.2 * (1 - np.exp(-(cv - 0.8) * 5)))
    cv = cv * VIG[..., None] + GRAIN[f % 6][..., None]
    if t < PORTRAIT[2]:
        opening_lines(cv, t)
    if f >= chart.LABEL_START:
        extras(cv, t, project)
    start,_,hue = shot(f)
    if hue=="gold" and at_hold(start) and at_hold(f)==at_hold(start) and 0<=f-start<16:
        chart.ring.calibrate(cv,*cam[:2],f-start)
    if t >= PORTRAIT[2]:
        opacity *= exposure(f)
    if source and opacity > 0:
        paste_left(
            cv, source, fitted(source,22,1600,6), (220, 222, 225), 68, 997, opacity * 0.66 * (1 - ease((t - a0) / (a1 - a0)))
        )
    return (np.clip(cv, 0, 1) * 255).astype(np.uint8)
