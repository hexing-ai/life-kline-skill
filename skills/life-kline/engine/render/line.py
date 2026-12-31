"""将折线放在三维场景的主平面上。相机和书写进度分开计算。"""
import numpy as np, math
from scipy.interpolate import PchipInterpolator
from scipy.ndimage import gaussian_filter1d
from person import *
from staging import *

T_START = 82 / 30
T_END = 1036 / 30
DURATION = T_END - T_START
STEP = 14.8


# 各场的x增量独立。停顿时只有时间变化，图上不追加水平线。
def path():
    k = []
    x = 0
    for i, (f, points) in enumerate(SHOTS):
        if i:
            k.append((f - 1, x, k[-1][-1]))
        k.extend((n, x + dx, v) for n, dx, v in points)
        x = k[-1][1]
    n, x, v = np.array(k, dtype=float).T
    assert np.all(np.diff(n) > 0) and np.all(np.diff(x) >= 0)
    return n, x, v


FRAME, RUN, VAL = path()
ENDX = RUN[-1]


def pos(f):
    return np.interp(f, FRAME, RUN)


def build():
    rng = np.random.default_rng(42)
    ax = []
    ay = []
    # 保留每个拐点，不向相邻段借切线。不在急坠、冲顶的一笔上额外抖动。
    for i, (l, r) in enumerate(zip(RUN, RUN[1:])):
        if r <= l:
            continue
        delta = VAL[i + 1] - VAL[i]
        n = 1 if abs(delta) >= 13 or r - l < 90 else rng.choice([1, 2, 3, 4], p=[0.23, 0.20, 0.35, 0.22])
        ratios = np.arange(n, dtype=float) / n
        if n > 1:
            ratios[1:] += rng.uniform(-0.14, 0.14, n - 1) / n
        z = rng.uniform(0.78, 2.03, n) * np.where(np.arange(n) % 2, -1, 1) * rng.choice([-1, 1])
        z[0] = 0.0
        for u, d in zip(ratios, z):
            ax.append(l + u * (r - l))
            ay.append(VAL[i] + u * delta + d)
    return np.r_[ax, ENDX], np.r_[ay, VAL[-1]]


WX, WV = build()


def line_val(x):
    return np.interp(x, WX, WV)


def value(f):
    return line_val(pos(f))


def red(x):
    d = line_val(np.maximum(x - 77, 0)) - line_val(x)
    return np.clip((d - 3.7) / 10, 0, 1)


# 位姿的目标点由分镜规定。保留部分线头相对相机的快速运动。
FS = np.arange(int(DUR * 30) + 1)
KF = np.array(POSES, float)
POSE = PchipInterpolator(KF[:, 0], KF[:, 1:])(np.clip(FS, 82, 1036))
V = value(FS)
J = gaussian_filter1d(V, 4.2) - V
for a, b_ in HOLDS:
    J *= np.clip(np.maximum(a - FS, FS - b_ + 1) / 5, 0, 1)
POSE[:, 1] += np.clip(J * STEP * POSE[:, 2] * 0.87, -91, 91)
# 横移随每幕起收变化，停点保持线头稳定。较长停顿的进退由 POSES 控制。
DOLLY = np.zeros(len(FS))
for i, (a, knots) in enumerate(SHOTS):
    stop = knots[-1][0]
    u = np.clip((FS - a) / (stop - a), 0, 1)
    DOLLY += (75 * np.sin(2 * np.pi * u + i * 2.3) - 66) * np.sin(np.pi * u) ** 2
POSE[:, 0] += DOLLY
POSE[:, 1] = np.clip(POSE[:, 1], 437, 867)


def camera(f):
    return tuple(POSE[int(round(f))])


def shot(f):
    a = next(((start, n, col) for start, n, col in reversed(RINGS) if f >= start), (-301, 82, "sky"))
    return a
