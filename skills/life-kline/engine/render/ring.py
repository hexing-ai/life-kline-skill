"""合成线头和撞点。图像为 RGB，原地叠加，支持 uint8 或 0–1 浮点数。

半径取自《纳指与人生》1080p 的径向采样，帧号从 0 开始。
F531–545 用蓝通道区分金色外圈和紫红背景，F750/285 对照红通道。
圈心应传入触发时的折点在当前镜头下的投影，不要随线头移动。
"""
import math
import cv2 as cv
import numpy as np

# 前 15 帧使用测得的半径；切镜后用同类脉冲的后段延展。
_F = np.r_[np.arange(15), 17, 21, 25, 31, 36, 46, 56, 72]
_R = np.array(
    [
        40,
        61,
        83,
        105,
        124,
        146,
        165,
        183,
        199,
        213,
        227,
        239,
        250,
        260,
        268,
        283,
        296,
        309,
        326,
        343,
        370,
        391,
        409,
    ]
)
_MOTES = np.random.default_rng(415).random((50, 6))
_D = np.arange(2400, dtype=np.float32) / 4.0


def _crop(im, x, y, rx, ry):
    x0 = max(0, math.floor(x - rx))
    y0 = max(0, math.floor(y - ry))
    x1 = min(im.shape[1], math.ceil(x + rx) + 1)
    y1 = min(im.shape[0], math.ceil(y + ry) + 1)
    if x1 <= x0 or y1 <= y0:
        return None
    return (
        im[y0:y1, x0:x1],
        np.arange(x0, x1, dtype="f")[None, :] - x,
        np.arange(y0, y1, dtype="f")[:, None] - y,
    )


def _add(im, light):
    if im.dtype == np.uint8:
        cv.add(im, cv.convertScaleAbs(light), dst=im)
    else:
        cv.addWeighted(
            im,
            1.0,
            light,
            1.0 / 255.0,
            0.0,
            dst=im,
            dtype=cv.CV_32F if im.dtype == np.float32 else cv.CV_64F,
        )


def _gaussian(x, sigma):
    return np.exp((-0.5 / (sigma * sigma)) * x * x)


def _pulse(frame, ax, ay, f, ink, amp, scale):
    if not 0.0 <= f < 72.0 or scale < 0.01:
        return
    r = float(np.interp(f, _F, _R))
    s = float(
        np.interp(f, (0, 3, 6, 10, 14, 25, 40, 54, 72), (1.12, 1.1, 1.0, 0.91, 0.81, 0.68, 0.42, 0.22, 0.0))
    )
    fade = amp * s
    # 按角度平均得到的厚度随扩散减小，内圈约为外圈的一半。
    sd = float(np.interp(f, (0, 4, 8, 14, 25, 40, 60), (15.3, 13.5, 11.9, 10.4, 10.0, 8.4, 7.8)))
    ir = r * float(np.interp(f, (0, 6, 10, 14, 24), (0.79, 0.806, 0.815, 0.82, 0.82)))
    # 初始几帧有暖色泛光，离开撞点后露出两根独立的发光边。
    fog = max(0.0, 1 - f / 13.5)
    rr = min(595.0, max(r + 89.0, (r + 126.0) if fog else 0.0))
    crop = _crop(frame, ax, ay, rr * scale, rr * scale)
    if crop is None:
        return
    tile, dx, dy = crop
    d = _D[: int(rr * 4) + 2]
    # 轻微色散，暖边靠内，冷边靠外。先生成一维径向剖面，再按子像素距离采样。
    outer = d[:, None] - r + np.array([1.15, 0.0, -1.15], "f")
    inner = d[:, None] - ir + np.array([0.9, 0.0, -0.9], "f")
    q = 0.91 * _gaussian(outer, sd) + 0.106 * _gaussian(outer, sd * 2.22)
    q += (0.535 + 0.027 * min(1.0, f / 14)) * _gaussian(inner, sd * 0.46)
    q += 0.053 * _gaussian(inner, sd * 1.23)
    glow = 0.29 * fog * _gaussian(outer, 46.0) + 0.27 * fog * _gaussian(d[:, None], max(74, r * 0.73))
    profile = (ink * q + (ink * 0.78 + 52.0) * glow) * fade
    profile *= np.clip((d[-1] - d) / 32.0, 0.0, 1.0)[:, None]
    ind = np.rint(np.sqrt(dx * dx + dy * dy) * (4.0 / scale)).astype(np.int32)
    ind = np.minimum(ind, len(profile) - 1)
    _add(tile, np.take(profile, ind, axis=0))


def _glints(frame, x, y, t, ink, amp):
    # 每颗微粒具有独立的周期。与帧历史无关，分段并行导出也能逐帧复现。
    crop = _crop(frame, x, y, 188, 207)
    if crop is None:
        return
    tile, dx, dy = crop
    plume = np.zeros(tile.shape[:2], np.uint8)
    ox, oy = -float(dx[0, 0]), -float(dy[0, 0])
    for phase, speed, side, rise, size, scatter in _MOTES:
        a = (phase + t * (0.55 + 0.61 * speed)) % 1.0
        strength = math.sin(math.pi * a) ** 0.65 * (1.0 - a) ** 1.03
        u = ox + (side - 0.54) * (42.0 + 221.0 * a) + math.sin(t * 3.5 + phase * 42.0) * 5.0
        v = oy - (26.0 + 173.0 * a) * (rise * 0.89 + 0.14) + 31.0 * a**2
        radius = (0.68 + 3.6 * size**1.6) * (1.0 - 0.41 * a)
        cv.circle(
            plume,
            (round(u * 8), round(v * 8)),
            round(radius * 8),
            min(255, round(strength * (241 + scatter * 335))),
            -1,
            cv.LINE_AA,
            3,
        )
    bright = cv.GaussianBlur(plume, (7, 7), 1.14)
    cloud = cv.resize(
        cv.GaussianBlur(
            cv.resize(plume, None, fx=0.25, fy=0.25, interpolation=cv.INTER_AREA), (0, 0), 1.83
        ),
        (plume.shape[1], plume.shape[0]),
    )
    a = cv.addWeighted(bright, 0.96, cloud, 3.9, 0, dtype=cv.CV_32F)
    light = a[:, :, None] * ((ink * 0.41 + 151.0) * (amp / 255.0))
    _add(tile, light)


def _tip(frame, x, y, t, power, ink, amp, hold):
    # 小光点、近晕、宽晕和沿镜头倾斜的横光。强度与撞点同步。
    span = 303.0 + 49.0 * math.cos(t * 1.41) + 112.0 * power + 31.0 * hold
    tilt = 0.058 * math.sin(t * 0.79 - 1.9)
    crop = _crop(frame, x, y, span, 63.0)
    if crop is not None:
        tile, dx, dy = crop
        u = np.clip(1.0 - np.abs(dx) / span, 0, 1)
        d = dy - dx * tilt
        v = u**0.93 * (_gaussian(d, 1.47) * 0.78 + _gaussian(d, 4.1) * 0.15)
        tint = (ink * 0.36 + 164.0) * (amp * (0.89 + 0.20 * power))
        _add(tile, v[:, :, None] * tint)
    crop = _crop(frame, x, y, 218, 218)
    if crop is None:
        return
    tile, dx, dy = crop
    k = 1.0 + 0.27 * power + 0.055 * math.sin(9.7 * t)
    d = _D
    low = 0.11 * _gaussian(d, 71.0 * k) + 0.315 * _gaussian(d, 34.0 * k)
    hot = 0.52 * _gaussian(d, 17.7 * k) + 0.77 * _gaussian(d, 6.4 * k)
    profile = (ink * 0.66 + 86.0) * low[:, None] + (ink * 0.28 + 183.0) * hot[:, None]
    profile *= amp * (1.0 + 0.16 * power) * np.clip((218.0 - d) / 40.0, 0.0, 1.0)[:, None]
    radial = np.sqrt(dx * dx + dy * dy)
    ind = np.rint(radial * 4.0).astype(np.int32)
    _add(tile, np.take(profile, ind, axis=0))
    if hold > 0.0:
        # 直径约 11 px 的白色事件锚点。外沿有色晕，压低局部高光后仍可辨认。
        warm = ink[0] >= ink[2]
        hue = np.array([255, 120, 116] if warm else [62, 183, 232], "f")
        col = _crop(frame, x, y, 50, 50)
        if col is None:
            return
        tip, u, v = col
        dist = np.sqrt(u * u + v * v)
        white = np.clip(6.35 - dist, 0.0, 1.0)
        ink_alpha = (0.83 * _gaussian(dist, 11.55)) * (1.0 - white)
        alpha = (ink_alpha + white)[:, :, None] * (amp * hold)
        point = (ink_alpha[:, :, None] * hue + white[:, :, None] * 255.0) * (amp * hold)
        # 在 HDR 压缩前为白点保留一圈低于白场的颜色，以免出现白色实心大圆。
        base = tip
        if tip.dtype != np.uint8:
            mx = _gaussian(dist, 15.0)[:, :, None] * (amp * hold)
            base = tip - mx * np.maximum(tip - 1.0, 0.0)
            point += white[:, :, None] * (amp * hold * 143.0)
        new = base * (1.0 - alpha) + point * (1.0 if tip.dtype == np.uint8 else 1.0 / 255.0)
        tip[:] = new.astype(tip.dtype)


def draw(frame, x, y, t, age, color, amp=1.0, anchor=None, hold=0.0, scale=1.0, ring_color=None):
    """x/y 为实时线头，t 和 age 为秒。没有触发时可传 age=10。
    color、ring_color 是 0–255 RGB。anchor=(u,v) 锁历史折点，hold 为停顿锚点显隐。
    scale 只作用于双环。amp 控制整个光效层。绘制后返回原数组。
    """
    amp = min(1.0, max(0.0, float(amp)))
    if amp <= 0.0:
        return frame
    hold = min(1.0, max(0.0, float(hold)))
    ink = np.asarray(color, dtype="f")
    f = float(age) * 30.0
    ax, ay = (x, y) if anchor is None else anchor
    if -0.00001 <= f < 72.0:
        pale = ink if ring_color is None else np.asarray(ring_color, dtype="f")
        if pale[0] > 200 and pale[1] < 125:
            pale = pale * np.array([1.0, 0.62, 0.72], "f")
        else:
            pale = pale * 0.84 + 40.0
        _pulse(frame, float(ax), float(ay), max(0.0, f), pale, amp, float(scale))
    power = math.exp(-0.032 * f * f) if 0.0 <= f < 17.0 else 0.0
    _glints(frame, float(x), float(y), t, ink, amp)
    _tip(frame, float(x), float(y), t, power, ink, amp, hold)
    return frame


from pathlib import Path
from functools import lru_cache


@lru_cache(1)
def _coeff():
    with np.load(Path(__file__).with_name("halo.npz")) as db:
        return db["coeff"]


def calibrate(im, x, y, i):
    """与原片的峰顶光圈在同一半径上的色阶对齐。只含一维颜色曲线。"""
    if i < 0 or i >= 16:
        return
    lut = _coeff()[i]
    tile, dx, dy = _crop(im, x, y, 428, 428)
    radius = np.minimum(np.sqrt(dx * dx + dy * dy), len(lut) - 1.001)
    ix = radius.astype("i")
    k = (radius - ix).astype("f")[..., None, None]
    m = lut[ix] * (1.0 - k) + lut[ix + 1] * k
    tile[:] = tile * m[:, :, 0, :] + m[:, :, 1, :]
