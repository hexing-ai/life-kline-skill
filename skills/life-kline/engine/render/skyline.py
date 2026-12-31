"""缺少片尾照片时，在内存中生成一幅不指代真实地点的临江城市夜景。"""
import cv2 as cv
import numpy as np


def draw():
    """返回 RGB uint8 原始画面，后续仍走全片的夜景色彩与曝光。"""
    W, H, shore = 2560, 1440, 1024
    rng = np.random.default_rng(71239)
    x = np.linspace(0, 1, W, dtype='f')[None, :]
    y = np.linspace(0, 1, shore, dtype='f')[:, None]
    f = lambda *a: np.array(a, dtype='f')
    def mist(w, h, ny=shore, nx=W):
        return cv.resize(rng.standard_normal((h, w), dtype='f'), (nx, ny), interpolation=cv.INTER_CUBIC)

    # 大气透视。地平线上暖光只来自城市，天空保持深蓝。
    air = .16 * mist(8, 13) + .063 * mist(28, 43) + .019 * mist(81, 131)
    centers = sum(a * np.exp(-((x - b) / c) ** 2) for a, b, c in
                  [(.54, .18, .11), (.76, .525, .15), (1., .792, .092), (.32, .93, .065)])
    sky = (f(7, 15, 36) + (y ** 1.15 * (1 + air * .45))[..., None] * f(37, 74, 116)
           + (centers * np.exp(-((y - .82) / .22) ** 2) * (1 + .33 * air))[..., None] * f(120, 69, 33))
    for j in range(3):
        ridge = (0.46 + j * .108 + .141 * centers + .046 * mist(13, 1, 1)
                 + .017 * mist(42, 1, 1) + .006 * mist(193, 1, 1) + .002 * mist(737, 1, 1))
        k = np.clip((y - ridge) * 380, 0, 1)[..., None]
        rock = (f(33, 57, 92) - j * f(7, 12, 17) + (centers * .63 + y - .63 + air * .1)[..., None] * f(48, 39, 34))
        sky += (rock - sky) * k
    sky += (centers * np.exp(-((y - .9) / .21) ** 2))[..., None] * f(54, 33, 22)

    palette = np.array([[255, 158, 69], [255, 197, 119], [255, 225, 179],
                        [218, 235, 255], [122, 200, 255], [77, 165, 255]], 'f')
    # 每栋建筑的两侧分别采光。窗光按楼层、列和单元三种尺度变化。
    def tower(left, bottom, width, height, depth):
        top = bottom - height
        base = f(10, 20, 35) + (3 - depth) * f(8, 10, 13) + rng.uniform(-6, 7)
        pitch = [3, 4, 6, 7][depth]
        tint = palette[rng.integers(6)]
        ceiling = int(rng.integers(0, max(1, width // 4)))
        if ceiling:
            cv.rectangle(sky, (left + width // 5, top - ceiling),
                         (left + 4 * width // 5, top), base.tolist(), -1)
        if height > 210 and rng.random() < .6:
            tx = left + width // 2
            apex = top - ceiling - int(rng.integers(12, 60))
            cv.line(sky, (tx, top), (tx, apex), base.tolist(), 2)
            cv.circle(sky, (tx, apex), 1, (440, 68, 47), -1)
        split = int(width * rng.uniform(.24, .72))
        side = rng.choice([.45, .68, 1.22])
        lit = rng.uniform(.17, .71)
        for offset, ww, gain in [(0, split, 1.), (split, width - split, side)]:
            start = left + offset
            if start >= W or start + ww <= 0:
                continue
            rows, cols = max(1, height // pitch), max(1, ww // max(2, pitch - 1))
            windows = np.clip(lit + rng.normal(0, .29, (rows, 1)) + rng.normal(0, .15, (1, cols)), .04, .98)
            on = rng.random((rows, cols)) < windows
            intensity = on * rng.uniform(.19, 1.36, (rows, cols)) * (.5 + .23 * depth)
            color = (tint * .72 + palette[rng.integers(6, size=(rows, cols))] * .28)
            pane = cv.resize((color * intensity[..., None]).astype('f'), (ww, height), interpolation=cv.INTER_NEAREST)
            pane[::pitch] *= .07
            if pitch > 4:
                pane[1::pitch] *= .15
            pane[:, ::max(2, pitch - 1)] *= rng.uniform(.05, .42)
            pane += base
            a, b = max(0, start), min(W, start + ww)
            sky[top:bottom, a:b] = pane[:, a - start:b - start] * gain
        if height > 120 and rng.random() < .60:
            bright = (tint * rng.uniform(.81, 1.92)).tolist()
            for j in range(1 if rng.random() < .7 else 3):
                yy = top + j * 4
                cv.line(sky, (left, yy), (left + width - 1, yy), bright, 2)
            if rng.random() < .52:
                xx = left + split
                cv.line(sky, (xx, top), (xx, bottom), bright, 2)
    for d, (bottom, low, high, rise) in enumerate([(888, 6, 23, 105), (944, 14, 46, 184),
                                                   (993, 27, 69, 314), (1021, 19, 67, 85)]):
        left = -10
        while left < W:
            width = int(rng.integers(low, high))
            hub = float(centers[0, max(0, left)])
            height = int((.36 + 1.08 * hub) * rise * rng.uniform(.31, 1.13)) + 12
            tower(left, bottom, width, height, d)
            left += max(2, int(width * rng.uniform(.72, 1.18)))
        if d == 1:
            for xx, ww, hh in [(385, 54, 322), (1216, 61, 412), (1361, 71, 498),
                               (1480, 55, 356), (1898, 58, 463), (2024, 81, 585), (2129, 56, 402)]:
                tower(xx, 978, ww, hh, 2)
    # 江堤路灯与车流，向水面投下连续又有间隙的光。
    for _ in range(1400):
        xx = int(rng.integers(W))
        yy = int(rng.integers(999, 1023))
        size = int(rng.integers(1, 4))
        col = palette[rng.integers(5)] * rng.uniform(.40, 2.55)
        cv.line(sky, (xx, yy), (xx + size * 2, yy), col.tolist(), size)
    def glow(a, radius):
        h, w = a.shape[:2]
        reduced = cv.resize(a, (w // 4, h // 4), interpolation=cv.INTER_AREA)
        return cv.resize(cv.GaussianBlur(reduced, (0, 0), radius / 4), (w, h))
    lights = np.maximum(sky - 87, 0)
    sky += .48 * glow(lights, 5) + .56 * glow(lights, 29) + .41 * glow(lights, 86)

    # 反光由真实楼面采样。近处波纹拉长、反射破碎，远处较细密。
    n = H - shore
    v = np.linspace(0, 1, n, dtype='f')[:, None]
    waves = .46 * mist(96, 105, n) + .31 * mist(179, 219, n) + .23 * mist(425, 389, n)
    u = x * (W - 1) + (4 + 23 * v) * mist(82, 185, n)
    r = shore - 5 - v * 412 + waves * (17 + 162 * v)
    ref = cv.remap(cv.GaussianBlur(sky, (7, 21), 1.8, sigmaY=5),
                   u, r, cv.INTER_LINEAR, borderMode=cv.BORDER_REFLECT)
    strength = np.clip(.57 - v * .40 + waves * .47, .04, 1.1)
    river = f(5, 14, 26) + ref * strength[..., None] + (1 - v[..., None]) * f(4, 8, 11)
    frame = np.vstack((sky, river))
    frame = cv.GaussianBlur(frame, (5, 5), .65)
    frame += rng.normal(0, 1.45, (H, W, 1)).astype('f')
    return np.clip(frame, 0, 255).astype('uint8')
