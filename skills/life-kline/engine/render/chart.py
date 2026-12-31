"""同一个镜头投影折线、可选单双层的 K 柱和触发光圈的历史锚点。"""
import math, cv2 as cv, numpy as np
from scipy.ndimage import gaussian_filter1d
from line import *
from scene_color import pen_at, INK
import ring, shards
from light_match import light_match

W, H = 1920, 1080
A = cv.LINE_AA
cv.setNumThreads(1)
HH, WW = np.mgrid[0:270, 0:480].astype("f")
RNG = np.random.default_rng(1314)
# 按固定的世界坐标布置 K 柱。特写要经过的区段需要更密的采样。
# 双层柱按每个新故事的长停分布加密。
MAJOR = [(a,b) for a,b in HOLDS if b-a>=18]
FALLS = [(a,b) for i,(a,b) in enumerate(HOLDS)
         if EVENTS[i]["score"] - EVENTS[i+1]["score"] >= 40]
BAR_X = np.unique(np.concatenate([np.arange(0.,ENDX,16.), [ENDX]]+
    [np.arange(pos(a-18)+8.,pos(a),16.) for a,b in MAJOR]))
FINAL_SCALE = min(5.5, 510.0/max(1.,float(np.ptp(WV))))
FINAL_Y = 625 + (0.5*(WV.max()+WV.min())-WV[-1])*FINAL_SCALE
def swing_at(f):
    return max([0.] + [fade(f,a-23,a+7)*fade(f,b+11,b-2) for a,b in MAJOR])
STEPS = len(BAR_X) - 1
# 每层使用独立的随机序列及横坐标，纵深与密度沿用原双层版。
FAR_X = np.interp(np.linspace(0, STEPS, round(STEPS * 0.79) + 1), np.arange(STEPS + 1), BAR_X)
chaff = RNG.uniform(size=(STEPS * 2 + 512, 6))
dust = RNG.uniform(size=(350, 6))
FIT = next((t for t, z in ZOOM if z == "fit"), T_END)
FIT_TIME = FIT * 30.0
FIT_START = round(FIT_TIME)
FIT_END = FIT_START + PULLBACK_FRAMES
LABEL_START = FIT_END - round(PULLBACK_FRAMES * 6 / 55)


def lens_clock(f):
    """拉远时加快镜头和景深效果，其他段落沿用原有时钟。"""
    if f <= FIT_START:
        return f
    return FIT_START + (f - FIT_START) * 55 / PULLBACK_FRAMES


def yaw(f):
    return (0.37 * math.sin(f * 0.0202 - 0.7) + 0.12 * math.sin(f * 0.047)) * (
        1 - fade(lens_clock(f), FIT_TIME - 8, FIT_TIME + 55)
    )


def softness(v):
    return v * v * (3 - 2 * v)


def fade(f, a, b):
    return softness(min(1, max(0, (f - a) / (b - a))))


def region(x, lo, hi):
    return softness(np.clip((x - lo) / (hi - lo), 0, 1))


def pt(x, y):
    return int(round(float(x))), int(round(float(y)))


def cval(v):
    return tuple(map(float, v))


def blur(img, s):
    return cv.GaussianBlur(img, (0, 0), s)


def resize(img, w, h):
    return cv.resize(img, (w, h), interpolation=cv.INTER_LINEAR)


def frame_geometry(t):
    f = int(round(t * 30))
    u, v, z, slope, depth = camera(f)
    h = pos(f)
    vh = line_val(h)
    wide = fade(f, FIT_START, FIT_END)
    # 推近时按透视投影，收尾用对数焦距拉远，整个镜头只曝出已走过的折线。
    z = z * ((1816 / ENDX) / z) ** wide
    u = u * (1 - wide) + 1868 * wide
    # 按实际峰谷把折线放进夜景构图，保留字幕与图源空间。
    v = v * (1 - wide) + FINAL_Y * wide
    k = depth * (1 - wide)
    sy = STEP * z * (1 - wide) + FINAL_SCALE * wide
    slope = slope * (1 - wide)
    span = (u + 190) / (z * (1.0 - k * (u + 190) / 1550))
    left = max(0, h - span)

    def project(wx, plane=0, noise=0.0):
        wx = np.asarray(wx)
        dx = (wx - h) * z
        dz = 1.0 - dx * k / 1550
        dep = 1.0 / np.maximum(dz, 0.28)
        x = u + dx * dep
        y = v + ((vh - line_val(wx)) * sy + dx * slope) * dep
        if plane:
            # 同一投影下向纵深退一层，近处柱子更明显。保持间隙见 draw_candles。
            d = 1.0 / (np.maximum(dz, 0.28) + plane / 2050)
            x = x + (dx * (d - dep) + plane * depth * 0.77 * d) * (0.59 - 0.35 * wide)
            y = y + (noise - plane * 0.464) * (1 - 0.53 * wide) * d
            # 越靠近峰顶，K 柱从右侧的纵深平面进入，近、远层共用主线坐标。
            swing = swing_at(f)
            x = x + swing * (218 + 59 * depth) * d
            y = y + swing * 27
            dep = d
        return x, y, red(wx), dep

    return project, left, h, span, wide


def samples(left, h):
    pts = WX[(WX > left) & (WX < h)]
    return np.unique(np.r_[np.linspace(left, h, 445), pts])


def effect(scene, t, project, h, wide, pen):
    f = int(round(t * 30))
    a, key, c = shot(f)
    tip = project(h)[:2]
    anchor = project(pos(key))[:2] if f - a < 72 else tip
    hold = max(fade(f, start - 4, start) * fade(f, end + 4, end - 1) for start, end in HOLDS)
    ink = pen[::-1]
    stop = at_hold(a)
    major = bool(stop and stop[1]-stop[0]>=18)
    scale = 1.0 if major else 0.79
    if major and c=="gold" and f < stop[1]:
        light_match(scene,*map(float,tip),f-a,.79)
    ring.draw(
        scene,
        *map(float, tip),
        t,
        (f - a) / 30.0,
        ink,
        amp=fade(f, 81, 86) * (1 - 0.78 * wide),
        anchor=anchor,
        hold=hold,
        scale=scale,
        ring_color=INK[c][::-1]
    )
    for pivot,release in FALLS:
        if release <= f < release+50:
            ax,ay = project(pos(pivot))[:2]
            shards.draw(scene,ax,ay,(f-release)/30.0,strength=1.08)


def points(x, y, scale=1):
    return np.rint(np.column_stack((x, y)) * scale).astype(np.int32)


def poly(im, x, y, clr, t=1, scale=1):
    cv.polylines(im, [points(x, y, scale * 8)], False, cval(clr), t, A, shift=3)


# 先画远景，再画前景。共用保护折线的距离遮罩和一次柔光。
def draw_candles(f, project, h, left, span, core, pen, wide, x, y):
    if h - left < 1:
        return
    back = np.zeros_like(core)
    # 沿用原近景的密度、间距、亮度和随机序列。
    fade0 = (1 - 0.335 * wide) * (0.97 + 0.03 * math.sin(f * 0.08))
    planes = [(1, 342, FAR_X), (0, 174, BAR_X)] if FAR_CANDLES else [(0, 174, BAR_X)]
    swing = swing_at(f)
    for far, depth, axis in planes:
        inds = np.arange(np.searchsorted(axis, left), np.searchsorted(axis, h, side="right"))
        if len(inds) < 4:
            continue
        q = axis[inds]
        a, b, c, d, e, k = chaff[inds + far * (STEPS + 1)].T
        noise = gaussian_filter1d((a - 0.5) * 73, 1.15)
        u, v, r, t = project(q, depth, noise + 13 * math.sin(f * 0.012 + 2 * far))
        v += swing * (83 * (e - 0.5) + 17 * np.sin(q * 0.14))
        v -= (29 + 11 * far) * (1 - 0.45 * wide)
        alpha = region(v, 208, 294) * fade0
        alpha *= region((h - q) / span, 0, 0.058 - 0.048 * swing) * region(q - left, 0, 0.043 * span)
        # Resolve narrow gaps when the lens pulls out to the full timeline.
        alpha *= 1 - region(inds % (5 if far else 6), 0, 1) * wide
        if far:
            alpha *= 1 - 0.47 * wide
        size = (1.67 - 1.10 * wide) * t * (0.66 + 0.67 * d)
        light = 0.79 * pen + 0.21 * np.array([212, 225, 239])
        down = np.array([99, 97, 214])
        # Centre the real body on the local move to avoid jumps at direction changes.
        delta = np.diff(v)
        raw = np.clip(0.59 * delta + (d[:-1] - 0.5) * 22, -51, 51)
        bodies = np.maximum(7 + c[:-1] * 7, np.abs(raw)) * (1 + 0.29 * swing)
        blend = region(delta + swing * (a[:-1] - 0.5) * 72, -1.25, 1.25)[:, None]
        inks = light * (1.0 - blend) + down * blend
        for j in range(len(inds) - 1):
            if not (-20 < u[j] < 1940 and 201 < v[j] < 1034):
                continue
            op = (0.294 if far else 0.66) * alpha[j] * (0.68 + 0.46 * b[j])
            if op < 0.018:
                continue
            clr = inks[j] * op
            px = u[j]
            bar = bodies[j]
            py = v[j] + 0.5 * (raw[j] - bar)
            wick = (9 + e[j] * 19) * (1 + 0.46 * swing)
            sl = yaw(f) * 0.125
            vtop, vbottom = min(0.0, bar) - wick, max(0.0, bar) + wick
            cv.line(
                back,
                pt(px + sl * vtop, py + vtop),
                pt(px + sl * vbottom, py + vbottom),
                cval(clr * 0.78),
                1,
                A,
            )
            thick = max(
                1,
                round(
                    size[j]
                    * (3.15 if far else 4.20)
                    * (1.0 - 0.22 * swing)
                    * min(1.78, camera(f)[2] ** 0.77)
                ),
            )
            cv.line(back, pt(px, py), pt(px + sl * bar, py + bar), cval(clr), thick, A)
    # Physical clearance between the independent planes and filament.
    mask = np.full((270, 480), 255, "uint8")
    poly(mask, x, y, (0,), 2, 0.25)
    gap = cv.distanceTransform(mask, cv.DIST_L2, 5)
    alpha = region(gap, 7.8, 11.8) * region(HH, 52, 70)
    alpha *= region(WW, x[-1] * 0.25 + 10 + 95 * swing, x[-1] * 0.25 - 12 + 95 * swing)
    alpha *= region((WW - x[-1] * 0.25) ** 2 + (HH - y[-1] * 0.25) ** 2, 224, 612)
    # The candle bodies retain hard edges, surrounded by a narrow coloured halation.
    strip = back[184:940]
    glow = blur(resize(strip, 960, 378), 2.55)
    cv.addWeighted(blur(strip, 0.69), 1, resize(glow, W, 756), 0.27, 0, dst=strip)
    matte = cv.cvtColor(resize(alpha, W, H)[184:940], cv.COLOR_GRAY2BGR)
    cv.add(core[184:940], cv.multiply(strip, matte, dtype=cv.CV_8U), dst=core[184:940])


def draw_wall(f, lo, x, y, tint, pen):
    # Interpolate the projected top edge separately at the destination resolution.
    xx = np.arange(480) * 4
    edge = np.interp(xx, x, y)[None, :] / 4
    col = np.interp(xx, x, tint)[None, :]
    d = HH - edge
    u = WW - x[-1] * 0.25
    tilt = 0.20 * np.sin(f * 0.012) - 0.18 * yaw(f)
    stripe = HH + u * tilt - 0.00038 * (HH - 170) * u + (min(f / 30, T_END) - T_START) / DURATION * 537.0
    speed = 0.88 + 0.12 * np.sin(f * 0.012)
    band = 2.82 + 1.4 * (1 - fade(lens_clock(f), FIT_TIME - 12, FIT_TIME + 46))
    depth = np.clip(1 + 0.0013 * u, 0.52, 1.26)
    gloss = (
        0.27
        + 0.33 * np.clip(np.sin(stripe * (np.pi / band)) * 2, -0.73, 1)
        + 0.29 * (np.cos(u * 0.115 / depth + f * 0.035) ** 16)
    )
    mask = (d >= 0) & (u <= 0) & (WW >= x[0] * 0.25)
    eff = mask * np.exp(-0.014 * abs(d)) * region(d, 0, 3) * region(HH, 273, 218)
    eff *= region(WW, x[0] * 0.25, x[0] * 0.25 + 26)
    base = pen * (1 - col.T) + np.array([91, 57, 248]) * col.T
    wall = (gloss * eff * speed * (0.257 - 0.171 * fade(f, FIT_START, FIT_END)))[:, :, None] * base[None, :, :]
    cv.add(lo, resize(np.maximum(0, wall).astype("uint8"), 960, 540), dst=lo)


def V(light, z):
    return np.asarray(light, dtype="f") * z


def draw_line(f, hot, core, x, y, red, pen):
    # Render a subpixel core, near bloom emitter and secondary glow with a common path.
    pts = points(x, y, 8)
    pts2 = points(x, y, 4)
    isred = np.clip((red - 0.055) * 1.26, 0, 1)
    bins = (isred * 10 + 0.5).astype("i")
    start = 0
    for j in np.r_[np.flatnonzero(np.diff(bins)) + 1, len(x)]:
        v = bins[start] / 10.0
        # Lower the blue floor in gold, preserve a hot filament in a steep drop.
        col = np.array([71, 42, 255], "f") * v + (1 - v) * pen
        cv.polylines(
            hot,
            [pts2[start : j + 1]],
            False,
            cval(col * 0.85),
            4 if lens_clock(f) < FIT_TIME + 27 else 3,
            A,
            shift=3,
        )
        cv.polylines(
            core,
            [pts[start : j + 1]],
            False,
            cval(col * 0.36 + np.array([153, 172, 193]) * (1 - 0.36 * v)),
            4 if lens_clock(f) < FIT_TIME + 27 else 3,
            A,
            shift=3,
        )
        start = j


def paint(scene, t):
    project, left, h, span, wide = frame_geometry(t)
    if t <= T_START:
        return project
    f = round(t * 30)
    pen = pen_at(t)
    for start,_,hue in RINGS:
        halt=at_hold(start)
        if halt and halt[1]-halt[0]>=18 and start-13 <= f < halt[1]+6:
            a=fade(f,start-13,start+1)*fade(f,halt[1]+6,halt[1]-1)
            pen=pen+a*(np.asarray(INK[hue],"f")-pen)
    q = samples(left, h)
    x, y, drops, dep = project(q)
    core = np.zeros((H, W, 3), "uint8")
    fine = np.zeros_like(core)
    lo = np.zeros((540, 960, 3), "uint8")
    hot = np.zeros_like(lo)
    draw_candles(f, project, h, left, span, core, pen, wide, x, y)
    draw_wall(f, lo, x, y, drops, pen)
    draw_line(f, hot, fine, x, y, drops, pen)
    # HDR diffusion in four bands. Broadest band also provides light spill on the photo.
    if wide > 0:
        cv.convertScaleAbs(hot, dst=hot, alpha=1 - 0.35 * wide)
    near = blur(hot, 1.76)
    mid = blur(resize(hot, 480, 270), 3.9)
    broad = blur(resize(mid, 180, 102), 5.65)
    far = blur(resize(broad, 80, 45), 6.45)
    cv.addWeighted(lo, 1, near, 0.72, 0, dst=lo)
    cv.addWeighted(lo, 1, resize(mid, 960, 540), 1.36, 0, dst=lo)
    cv.addWeighted(lo, 1, resize(broad, 960, 540), 1.76, 0, dst=lo)
    cv.addWeighted(lo, 1, resize(far, 960, 540), 1.48, 0, dst=lo)
    cv.addWeighted(core, 1, fine, 0.85, 0, dst=core)
    cv.add(core, resize(lo, W, H), dst=core)
    # 还原四尺度辉光在母版浮点 RGB 管线中的亮度；保留原有背景、网格、暗角、颗粒与字幕。
    wt = (0.90 + 0.10 * region(WW, 0, 35)) * (0.72 + 0.28 * region(HH, 55, 84))
    wt *= 1 - 0.34 * region(HH, 242, 269)
    wt *= 1 - 0.21 * wide
    wt *= fade(t, T_START, T_START + 0.16)
    gain = cv.cvtColor(resize(wt, W, H), cv.COLOR_GRAY2BGR)
    rgb = cv.cvtColor(core, cv.COLOR_BGR2RGB)
    layer = cv.multiply(rgb, gain, scale=1.24 / 255, dtype=cv.CV_32F)
    # 第五版的随线压光。只在实际有线、柱和辉光的位置降低照片亮度。
    # 使用邻域覆盖率，柱间空白会平滑过渡，避免暗边和分区。
    patch = resize(core, 480, 270)
    energy = cv.max(cv.max(patch[:, :, 0], patch[:, :, 1]), patch[:, :, 2]).astype("f") / 255
    path = blur(energy, 6.0)
    local = blur(energy, 2.8)
    luminance = blur(cv.cvtColor(resize(scene, 480, 270), cv.COLOR_RGB2GRAY), 6.4)
    veil = region(path, 0.010, 0.181)
    presence = region(local, 0.012, 0.057)
    exposure = 1 - veil * (0.22 + 0.35 * region(luminance, 0.075, 0.43))
    exposure *= 1 - 0.22 * region(luminance, 0.09, 0.36) * presence
    exposure *= 1 - 0.12 * region(luminance, 0.27, 0.82)
    cv.multiply(scene, cv.cvtColor(resize(exposure, W, H), cv.COLOR_GRAY2BGR), dst=scene)
    if wide > 0:
        # 超宽景保留两端的线和柱子，抵消外围暗角。
        compensate = (1 + wide * (0.49 * region(WW, 165, 5) + 0.30 * region(WW, 338, 474)))[0]
        layer *= cv.resize(compensate[None, :], (W, 1), interpolation=cv.INTER_LINEAR)[..., None]
    cv.add(scene, layer, dst=scene)
    effect(scene, t, project, h, wide, pen)
    return project
