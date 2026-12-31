"""回撤瞬间的三角碎片。所有顶点均按绝对时间求值，可并行或单帧渲染。"""
import numpy as np
import cv2 as cv


def _field():
    rng = np.random.default_rng(547)
    n = 384
    rnd = rng.random
    direction = np.arange(n) * (np.pi * (3 - np.sqrt(5))) + rnd(n) * 0.19
    near = rnd(n) < 0.27
    speed = np.where(near, 270 + 620 * rnd(n), 120 + 505 * rnd(n))
    speed_z = np.where(near, 540 + 1540 * rnd(n), -380 + 785 * rnd(n))
    xy = np.column_stack([np.cos(direction) * 1.21, np.sin(direction) * 0.94])
    xy[:, 0] += 0.115
    velocity = np.c_[xy * speed[:, None], speed_z]
    start = np.c_[xy * rng.uniform(5, 95, (n, 1)), rng.uniform(-32, 12, n)]
    phase = rnd(n) * 2 * np.pi
    angle = phase[:, None] + np.array([0.0, 2.1, 4.2]) + rng.uniform(-0.39, 0.39, (n, 3))
    length = (0.4 + 0.8 * rnd((n, 3))) * (3.8 + 41 * rnd((n, 1)) ** 1.88)
    verts = np.stack((np.cos(angle) * length, np.sin(angle) * length, np.zeros_like(angle)), axis=2)
    verts -= np.mean(verts, axis=1, keepdims=True)
    axis = rng.normal(size=(n, 1, 3))
    axis /= np.linalg.norm(axis, axis=2, keepdims=True)
    parallel = np.sum(axis * verts, axis=2, keepdims=True) * axis
    spin = (rnd(n) * 8 + 2.2) * rng.choice([-1, 1], n)
    return (
        start,
        velocity,
        parallel,
        verts - parallel,
        np.cross(axis, verts),
        phase,
        spin,
        rnd(n),
        rnd(n),
        rnd(n),
    )


_START, _VEL, _PAR, _ROT, _ORTH, _ANGLE, _RATE, _LIGHT, _GLINT, _LIFE = _field()
_V, _U = np.mgrid[0:270, 0:480].astype(np.float32)
_V = _V * 4 + 1.5
_U = _U * 4 + 1.5
# 保护正文、年份和左上角姓名。其余地方允许强光扩散。
_SAFE = 1.0 - 0.83 * np.exp(-(((_U - 960) / 630) ** 4) - ((_V - 295) / 115) ** 2)
_SAFE *= 1.0 - 0.85 * np.exp(-(((_U - 1800) / 197) ** 2) - ((_V - 148) / 157) ** 2)
_SAFE *= 1.0 - 0.70 * np.exp(-(((_U - 116) / 196) ** 2) - ((_V - 104) / 102) ** 2)


def _ease(a):
    k = np.clip(a, 0.0, 1.0)
    return k * k * (3 - 2 * k)


def draw(scene, x, y, age, strength=1.0):
    """在 1080p 浮点 RGB 画面上叠加冲击光及碎片。x、y 跟随爆点，age 单位为秒。"""
    if not 0 <= age < 1.8 or strength <= 0 or not np.isfinite([x, y]).all():
        return
    f = age * 30.0
    time = age + 0.055
    # 先炸开，随后受空气阻力和重力影响。Z 方向前冲时视角自然放大。
    t = (1.0 - np.exp(-1.04 * time)) / 1.04
    center = _START + _VEL * [t, t, time]
    center[:, 1] += 194 * age * age
    angle = (_ANGLE + _RATE * time)[:, None, None]
    verts = _PAR + np.cos(angle) * _ROT + np.sin(angle) * _ORTH
    verts *= 0.65 + 0.35 * _ease(f / 6.0)
    verts += center[:, None, :]
    focal = 785.0
    scale = focal / np.maximum(focal - center[:, 2], 1.0)
    points = np.array([x, y]) + verts[:, :, :2] * (focal / np.maximum(focal - verts[:, :, 2:], 1.0))
    px, py = np.mean(points, axis=1).T
    # 粒子掠过线头后逐渐偏红。靠近镜头的几片折射高光更强。
    warm = _ease((f - 16) / 27)
    tint = np.array([1.0, 0.835 - 0.64 * warm, 0.682 - 0.42 * warm])
    life = 1 - _ease((f - 20 - 19 * _LIFE) / 15.0)
    opacity = life * (1 - _ease((scale - 3.4) / 2.9)) * _ease((f + 0.8) / 3.7)
    a = points[:, 1] - points[:, 0]
    b = points[:, 2] - points[:, 0]
    area = np.abs(a[:, 0] * b[:, 1] - b[:, 0] * a[:, 1])
    visible = (
        (opacity > 0.008)
        & (px > -210)
        & (px < 2130)
        & (py > -210)
        & (py < 1290)
        & (area > 1)
        & (area < 53000)
    )
    glint = np.clip(0.5 + 0.5 * np.cos(_ANGLE + 2.4 * _RATE * time), 0, 1) ** 6
    light = (0.29 + 0.43 * _LIGHT + 0.45 * glint) * np.exp(-f / 66.0)
    opacity *= np.clip(1 - (area - 15000) / 35000, 0, 1)
    light *= 1.2 * opacity
    # 只在玻璃的窄边引入色散。远处小碎片仍用亚像素抗锯齿。
    planes = np.zeros((3, 1080, 1920), np.uint8)
    uv = np.stack([px - 960, py - 540], axis=1)
    shift = np.clip(uv * (0.0025 + 0.0018 * np.minimum(scale, 3))[:, None], -7, 7)[:, None, :]
    signs = np.array([-1.0, 0.0, 1.0])[:, None, None, None]
    triangles = np.rint((points[None, :, :, :] + signs * shift[None, :, :, :]) * 16).astype(np.int32)
    intensity = (np.minimum(1.0, light) * 255).astype(int)
    hot = np.zeros((270, 480), np.float32)
    for j in np.flatnonzero(visible)[np.argsort(center[visible, 2])]:
        for k in range(3):
            cv.fillConvexPoly(planes[k], triangles[k, j], int(intensity[j]), cv.LINE_AA, shift=4)
        if _GLINT[j] > 0.49 and area[j] > 70:
            power = (0.17 + glint[j] * 1.55) * opacity[j] * (1 - warm) * np.exp(-f / 20)
            cv.fillConvexPoly(hot, triangles[1, j], float(power), cv.LINE_8, shift=6)
    # 初始白光集中在爆破中心，随后短促地照亮周围碎片。
    r2 = (_U - x) ** 2 + (_V - y) ** 2
    flare = (0.48 + 0.52 * _ease(f / 2.0)) * np.exp(-max(0.0, f - 2.0) / 4.05)
    impact = flare * (1.36 * np.exp(-r2 / (158 + 10 * min(f, 10)) ** 2) + 0.35 * np.exp(-r2 / 450**2))
    edge = cv.GaussianBlur(hot, (0, 0), 4.2) * 1.57 + cv.GaussianBlur(hot, (0, 0), 11.0) * 1.73
    glow = (edge + impact)[:, :, None] * np.array([1.0, 0.755, 0.625], np.float32)
    energy = cv.cvtColor(cv.resize(scene, (480, 270), interpolation=cv.INTER_AREA), cv.COLOR_RGB2GRAY)
    # 给已画好的发光折线和双环留出空间。
    keep = _SAFE * (1 - 0.58 * _ease((cv.GaussianBlur(energy, (0, 0), 1.5) - 0.13) / 0.56))
    keep *= np.float32(strength)
    rgb = cv.merge(planes)
    gain = cv.resize(keep[:, :, None] * np.asarray(tint / 255.0, "f"), (1920, 1080))
    cv.add(scene, cv.multiply(rgb, gain, dtype=cv.CV_32F), dst=scene)
    cv.add(scene, cv.resize(glow * keep[:, :, None], (1920, 1080)), dst=scene)
