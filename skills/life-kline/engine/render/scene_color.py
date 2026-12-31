"""移植第五版的镜头调色、分拍变色与彩色光晕。照片和光色共用动作分镜。"""
import math
import cv2 as cv
import numpy as np
from scipy.interpolate import PchipInterpolator
import person as p
import staging

# 内部沿用第五版的 BGR 数值，进入母版浮点合成前再转 RGB。
LOOKS = {  # BGR shadow, midtone bias, key colour, local saturation, exposure
    "dawn": ([22, 14, 7], [1.22, 0.98, 0.83], [1.0, 1.027, 1.065], 0.55, 1.08),
    "ice": ([27, 16, 4], [1.25, 1.10, 0.85], [1.035, 1.039, 1.06], 0.48, 1.04),
    "rust": ([19, 9, 18], [0.95, 0.81, 1.10], [0.887, 0.965, 1.12], 0.32, 1.02),
    "night": ([23, 13, 6], [1.24, 1.04, 0.86], [1.03, 1.02, 1.04], 0.33, 1.07),
    "amber": ([19, 14, 10], [0.83, 1.0, 1.15], [0.91, 1.0, 1.1], 0.51, 1.08),
    "honey": ([13, 12, 15], [0.81, 0.97, 1.17], [0.9, 1.0, 1.08], 0.52, 1.07),
    "crisis": ([23, 7, 19], [0.9, 0.70, 1.23], [0.88, 0.91, 1.15], 0.37, 1.02),
    "violet": ([28, 11, 14], [1.17, 0.9, 1.1], [1.0, 1.0, 1.10], 0.48, 1.08),
}
LIGHTS = {
    "dawn": ([34, 17, 5], [13, 8, 7]),
    "night": ([35, 13, 2], [18, 14, 4]),
    "ice": ([31, 17, 4], [16, 7, 4]),
    "crisis": ([35, 7, 53], [22, 3, 27]),
    "violet": ([36, 8, 36], [28, 7, 23]),
    "rust": ([23, 12, 44], [18, 8, 18]),
    "honey": ([14, 25, 42], [15, 10, 11]),
    "amber": ([16, 29, 49], [19, 14, 9]),
}


def region(x, lo, hi):
    u = np.clip((x - lo) / (hi - lo), 0, 1)
    return u * u * (3 - 2 * u)


def lensfield(x, y, cx, cy, sx, sy):
    return np.exp(-(((x - cx) / sx) ** 2 + ((y - cy) / sy) ** 2))


def look(img, preset):
    shadow, mid, key, sat, gain = LOOKS[preset]
    mono = cv.cvtColor(img, cv.COLOR_BGR2GRAY)
    desat = cv.addWeighted(img, sat, cv.cvtColor(mono, cv.COLOR_GRAY2BGR), 1 - sat, 0)
    v = np.arange(256)[:, None] / 255
    w = region(v, 0.18, 0.90)
    ramp = (
        v**1.08 * (np.array(mid) * (1 - w) + np.array(key) * w) * 242 * gain
        + np.array(shadow) * (1 - v) ** 1.2
    ).clip(0, 255)
    return cv.LUT(desat, ramp.astype("uint8")[None, :, :])


# 第五版光色的样条关键色。切换时刻由本片节拍重新确定。
INK = {
    "gold": tuple(p.CURVE_RGB[::-1]),
    "ice": (255, 219, 117),
    "sky": (249, 221, 156),
    "rose": (163, 167, 235),
    "ruby": (112, 74, 255),
    "amber": (112, 189, 255),
    "mint": (143, 255, 154),
    "lilac": (235, 191, 255),
}


FPS = 30
SCENES = [p.SCENE_LOOKS[stem] for _, stem in p.BG]
if len(SCENES) != len(staging.CUTS) + 1:
    raise ValueError("背景需要每幕一张照片和一张结尾夜景")
CUTS = [f / FPS for f in staging.CUTS] + [p.BG[-1][0]]


def long_pause(i):
    if 0 < i <= len(staging.HOLDS):
        a, b = staging.HOLDS[i - 1]
        return b - a >= 19
    return False


def colour_track():
    # 两侧保色，中间保形插值。瞬间变色既不会抢拍，也不会引入色阶跳变。
    knots = {0.0: INK["gold"]}
    prev = INK["gold"]
    for i, (t, (_, name, *_)) in enumerate(zip(CUTS, SCENES)):
        last = CUTS[i - 1] if i > 0 else 0
        nxt = CUTS[i + 1] if i + 1 < len(CUTS) else p.DUR
        half = min(p.b(1) - p.b(0), (t - last) * 0.31, (nxt - t) * 0.31)
        if half <= 0:
            raise ValueError("请核对 BG、EV 的场景顺序与片长")
        knots[t if long_pause(i) else t - min(0.11, half)] = prev
        prev = INK[name]
        knots[t + half * 0.59] = prev
    for k, colour in getattr(p, "COLOR_ACCENTS", {}).items():
        when = p.b(k)
        if 0 < when < p.DUR:
            knots[when] = INK[colour]
    knots[p.DUR] = prev
    times = sorted(knots)
    return PchipInterpolator(times, np.asarray([knots[t] for t in times]), axis=0)


PENS = colour_track()


def pen_at(t):
    return np.asarray(PENS(t), dtype="f")


YY, XX = np.mgrid[0:270, 0:480].astype("f")
XX /= 480
YY /= 270


def photo(rgb, index, alpha):
    """每张照片独立调色。将分钟级渲染中的静态处理放在照片缓存之前。"""
    preset, ink, _, cx, ev = SCENES[index]
    image = look(cv.cvtColor(rgb, cv.COLOR_RGB2BGR), preset)
    h, w = image.shape[:2]
    key, bounce = LIGHTS[preset]
    k = lensfield(XX, YY, cx, 0.353, 0.407, 0.514)
    b = lensfield(XX, YY, 1 - cx, 0.726, 0.397, 0.55)
    lift = k[..., None] * np.array(key, "f") + b[..., None] * np.array(bounce, "f")
    if ink == "mint":
        lift[:, :, 1] += 10 * k
    strength = alpha * ev * (1.21 + 0.24 * k)
    l = cv.resize(lift * (0.91 * alpha / 0.32), (w, h))
    gain = cv.cvtColor(cv.resize(strength, (w, h)), cv.COLOR_GRAY2BGR)
    cv.add(l, cv.multiply(image, gain, dtype=cv.CV_32F), dst=l)
    return cv.cvtColor(np.clip(l, 0, 255).astype("uint8"), cv.COLOR_BGR2RGB)


def portrait_tone(rgb):
    # 轻调开场人像，保留肤色。
    shade = look(cv.cvtColor(rgb, cv.COLOR_RGB2BGR), "dawn")
    return cv.addWeighted(rgb, 0.59, cv.cvtColor(shade, cv.COLOR_BGR2RGB), 0.41, 0)


def blend(a):
    a = min(max(a, 0.0), 1.0)
    return a * a * (3.0 - 2.0 * a)


def ambient(scene, t):
    """转场光落在照片上。图表、字幕、年份随后合成，不受转场模糊影响。"""
    f = t * FPS
    first = staging.CUTS[0]
    # 第五版横向掠过的短暂动感，只在从开场进入第一幕时出现。
    if abs(f - first) < 6:
        u = math.cos((f - first) / 6 * math.pi / 2) ** 2
        slow = cv.GaussianBlur(scene, (53, 5), 14, 2)
        cv.addWeighted(scene, 1 - 0.89 * u, slow, 0.89 * u, 0, dst=scene)
    for i, (when, (preset, ink, amp, x, exposure)) in enumerate(zip(CUTS, SCENES)):
        d = (5.5 if amp >= 0.3 else 4.65) * (1.18 if long_pause(i) else 1.0)
        df = f - when * FPS
        if abs(df) > 3 * d:
            continue
        if df < 0 and (long_pause(i) or preset == "crisis"):
            continue
        power = math.exp(-((df / d) ** 2)) * amp
        if power < 0.002:
            continue
        # 转场扫光兼取当前和下一场的色相，保护中上方文字和右上角年份。
        loc = x + (0.087 if i % 2 else -0.087) * (df / d)
        field = lensfield(XX, YY, loc, 0.46 + 0.09 * math.sin(1.37 * i), 0.32, 0.49)
        field *= 1 - 0.61 * lensfield(XX, YY, 0.5, 0.245, 0.36, 0.139)
        field *= 1 - 0.8 * lensfield(XX, YY, 0.947, 0.085, 0.14, 0.25)
        tint = (pen_at(t) * 0.41 + np.array(INK[ink], "f") * 0.59)[::-1]
        light = field[..., None] * tint * (power * 1.13 / 255)
        cv.add(scene, cv.resize(light, (scene.shape[1], scene.shape[0])), dst=scene)
