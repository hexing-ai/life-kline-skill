def light_match(scene, x, y, f, strength=1.0):
    """可选的局部光晕匹配。放在 ring.draw 前，scene 是 0–1 浮点 RGB。"""
    if not 0 <= f <= 22:
        return
    import cv2 as cv
    import numpy as np

    yy, xx = np.ogrid[:270, :480]
    d2 = (4 * xx + 1.5 - float(x)) ** 2 + (4 * yy + 1.5 - float(y)) ** 2

    def soft(sigma):
        return np.exp(-0.5 * d2 / sigma**2).astype("f")[:, :, None]

    if f < 16:
        a = f
        broad = np.interp(a, [0, 3, 6, 10, 13, 15], [1.0, 0.89, 0.64, 0.28, 0.02, 0.0])
        near = np.interp(a, [0, 3, 6, 10, 13, 15], [1.0, 0.96, 0.93, 0.56, 0.19, 0.0])
        glow = soft(398) * np.array([103.0, 59.0, 44.0], "f") * broad
        glow += soft(135) * np.array([67.0, 76.0, 57.0], "f") * near
    else:
        q = (1.0 - (f - 16) / 7.0) ** 2
        glow = soft(370) * np.array([92.0, 36.0, 26.0], "f") * q
        glow += soft(117) * np.array([168.0, 181.0, 171.0], "f") * q
    cv.addWeighted(scene, 1.0, cv.resize(glow, (1920, 1080)), strength / 255.0, 0.0, dst=scene)
