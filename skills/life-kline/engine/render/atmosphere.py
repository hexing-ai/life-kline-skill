"""停顿时仅保留程序生成的环境光、透视网格和微尘，图片层的权重严格归零。"""
import numpy as np, cv2 as cv, math
from staging import *
import scene_color
from functools import lru_cache

Y, X = np.mgrid[0:270, 0:480].astype("f")
rng = np.random.default_rng(133)
noise = np.zeros((390, 720), np.float32)
for n, wt in [(5, 1), (10, 0.56), (22, 0.27), (50, 0.154), (134, 0.055)]:
    noise += wt * cv.resize(
        rng.normal(size=(n, 2 * n)).astype("f"), (720, 390), interpolation=cv.INTER_CUBIC
    )
noise = (noise - noise.mean()) / noise.std()
SEED = rng.random((212, 6))


def mist(scene, f, cam):
    a = exposure(f)
    empty = 1 - a
    if f < 82 or f >= 1036:
        return
    x, y, z, tilt, p = cam
    x /= 4
    y /= 4
    st = round(65 + 36 * math.cos(f * 0.01) + 11 * math.sin(f * 0.044))
    sl = round(103 + 83 * math.sin(f * 0.014))
    n = noise[st : st + 270, sl : sl + 480]
    strength = 0.15 + 0.85 * empty
    c = scene_color.pen_at(f / 30)[::-1] / 255
    for start,_,hue in RINGS:
        halt=at_hold(start)
        if halt and halt[1]-halt[0]>=18 and start-11 <= f < halt[1]:
            u = step((f-start+11)/11)
            c = c*(1-u)+np.asarray(scene_color.INK[hue][::-1],"f")/255*u
    c = 0.78 * c + 0.22 * np.array([0.17, 0.25, 0.35], "f")
    a1 = np.exp(-(((X - x + 31) / 212) ** 2) - ((Y - y + 38) / 142) ** 2)
    a2 = np.exp(-(((X - 120) / 163) ** 2) - ((Y - 62) / 125) ** 2)
    lum = np.maximum(0.09, 1.0 + n * 0.28) * (a1 * 0.219 + a2 * 0.083)
    haze = lum[:, :, None] * c + np.array([0.010, 0.015, 0.026], "f")
    # 空场的光锥与转场扫光都由当前故事的长停触发。
    for start,_,hue in RINGS:
        hold=at_hold(start)
        if not hold or hold[1]-hold[0]<18:
            continue
        end=hold[1]
        tint=np.asarray(scene_color.INK[hue][::-1],"f")/255
        if start <= f < end+6 and hue=="ice":
            flare=step((f-start)/10)*(1-step((f-end+3)/9))
            cone=np.exp(-(((X-x)/(20+.14*np.maximum(0,y-Y)))**2))*np.clip((y-Y+22)/31,0,1)
            haze+=((.77+.13*n)*cone*flare*.44)[:,:,None]*tint
        if start <= f < end+12:
            d2=(X-x)**2+(Y-y)**2
            g=.08*math.exp(-(((f-start-2)/5.3)**2))*np.exp(-d2/(57.0**2))
            u=math.exp(-(((f-end-2.5)/3.6)**2))*step((f-end+1)/1.2)
            g+=u*(1.35*np.exp(-d2/(90.0**2))+.28*np.exp(-(((Y-y-.17*(X-x))/76.0)**2)))
            haze+=(g*(.95+.085*n))[:,:,None]*tint/strength
    cv.addWeighted(scene, 1, cv.resize(haze, (1920, 1080)), strength, 0, dst=scene)
    for i, (u, v, k, r, b, p) in enumerate(SEED):
        dx = round((u * 2020 - f * (0.16 + k * 0.5) - 53 * k * (z - 1)) % 2020 - 50)
        dy = round((v * 1130 - f * (0.066 + b * 0.22) + 33 * k * (z - 1)) % 1130 - 25)
        g = (0.14 + 0.86 * r**3) * (0.66 + 0.3 * math.sin(7 * p + 0.096 * f)) * strength
        if g < 0.07 or dx < 10 or dy < 10 or dx > 1908 or dy > 1069:
            continue
        m = 1 if g < 0.31 else 2
        scene[dy - m : dy + m, dx - m : dx + m] += g * (0.41 + 0.59 * c)
        if g > 0.4:
            scene[dy - 1 : dy + 1, dx - 5 : dx + 5] += g * 0.32
            scene[dy - 5 : dy + 5, dx - 1 : dx + 1] += g * 0.25
