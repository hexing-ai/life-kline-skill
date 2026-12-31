"""横屏构图。原图只做等比缩放与平移，边缘空间由同画面的虚焦色彩补齐。"""
from functools import lru_cache
import cv2 as cv
import numpy as np
from PIL import Image, ImageOps
import person as p
import scene_color

W, H = 1920, 1080
w, h = int(W * 1.12), int(H * 1.12)
# 与 render.zoom_crop 共享中心坐标系。单位为最终可见画幅的像素。
X = np.arange(w, dtype="f")[None, :] - (w - W) / 2
Y = np.arange(h, dtype="f")[:, None] - (h - H) / 2


def ramp(v):
    v = np.clip(v, 0, 1)
    return v * v * (3 - 2 * v)


@lru_cache(2)
def original(stem):
    with Image.open(p.RAW / (stem + ".jpg")) as src:
        im = ImageOps.exif_transpose(src)
        im.thumbnail((4096, 4096), Image.Resampling.LANCZOS)
        return np.asarray(im.convert("RGB"))


def framing(stem, i, iw, ih, opening):
    """返回缩放值、原图左上角和推镜焦点。所有焦点都是转正后的图片归一化坐标。"""
    focus = getattr(p, "FOCUS", {}).get(stem)
    face = getattr(p, "FACE_HEIGHT", {}).get(stem, 0.0)
    fx, fy = focus if focus is not None else (0.5, 0.30 if opening else 0.5)
    wide = iw / ih
    # 全景保留视野。超宽/竖画幅的档案照片限制裁切量，避免重要内容飞出画面。
    cover = max(W / iw, H / ih)
    if stem == "night" or (not opening and not face and focus is None and 1.29 <= wide <= 2.35):
        left = np.clip(W * 0.5 - iw * cover * fx, W - iw * cover, 0)
        top = np.clip(H * 0.5 - ih * cover * fy, H - ih * cover, 0)
        return cover, left, top, W * 0.5, H * 0.5

    if opening:
        tx = 0.68
        scale = min(max(H / ih, 0.58 * W / iw), 1.35 * H / ih)
        if face:
            scale = min(2.25, max(1.02 if face < 0.54 else 0.88, 0.35 / face)) * H / ih
    else:
        # 远离居中字幕。主体在照片哪一侧就留在哪一侧，居中时按主光位置排布。
        key = p.SCENE_LOOKS[stem][3]
        right = fx > 0.54 or (fx >= 0.46 and key >= 0.5)
        tx = 0.785 if right else 0.205
        scale = min(cover, 1.17 * H / ih, 1.20 * W / iw)
        if face:
            scale = min(1.78, max(1.04 if face < 0.49 else 0.88, 0.25 / face)) * H / ih
        elif focus is None and wide > 2.35:
            tx = 0.5

    sw, sh = iw * scale, ih * scale
    # 人脸上方预留头发和推近余量。未识别到人脸时保留整个竖向视野。
    ty = min(0.51, max(0.32, 0.065 + face * sh / H * 0.87)) if face or opening else 0.5
    if opening and face:
        # 人脸框一般只含五官，额外留出额头、头发和推近空间。
        ty = min(.54,max(.405,.105 + 1.24 * face * sh / H))
    left, top = tx * W - fx * sw, ty * H - fy * sh
    if not face and not opening:
        top = np.clip(top, min(0, H - sh), max(0, H - sh))
    elif sh >= H:
        # 优先用原图填满顶部，只有焦点靠近原图上沿时才允许虚化填充。
        top = max(H - sh, min(top, max(0.0, 0.22 * H - fy * sh)))
        top = min(top, H * 0.53 - fy * sh)
    return scale, left, top, left + fx * sw, top + fy * sh


def framed(stem, i=0, opening=False):
    raw = original(stem)
    ih, iw = raw.shape[:2]
    scale, left, top, cx, cy = framing(stem, i, iw, ih, opening)
    sw, sh = iw * scale, ih * scale
    mat = np.array([[scale, 0, left + (w - W) / 2], [0, scale, top + (h - H) / 2]], "f")
    pic = cv.warpAffine(raw, mat, (w, h), flags=cv.INTER_LINEAR, borderMode=cv.BORDER_REPLICATE)
    if left > 1 or top > 1 or left + sw < W - 1 or top + sh < H - 1:
        # 从同一张图提取大尺度虚焦色块，保持边缘变化，不复制出第二个清晰人物。
        size = max(72 / iw, 40 / ih)
        small = cv.resize(raw, (round(iw * size), round(ih * size)), interpolation=cv.INTER_AREA)
        y0, x0 = (small.shape[0] - 40) // 2, (small.shape[1] - 72) // 2
        small = small[y0:y0 + 40, x0:x0 + 72]
        fill = cv.resize(cv.GaussianBlur(small, (0, 0), 6.8), (w, h), interpolation=cv.INTER_CUBIC)
        dx = min(0.14 * sw, 160, max(8, min(cx - left, left + sw - cx) * 0.64))
        dy = min(0.10 * sh, 96, max(8, min(cy - top, top + sh - cy) * 0.64))
        mx = ramp((X - left) / dx) if left > 1 else 1.0
        my = ramp((Y - top) / dy) if top > 1 else 1.0
        if left + sw < W - 1:
            mx = mx * ramp((left + sw - X) / dx)
        if top + sh < H - 1:
            my = my * ramp((top + sh - Y) / dy)
        alpha = np.asarray(mx * my, dtype="f")[..., None]
        pic = (pic * alpha + fill * (0.56 * (1 - alpha))).astype("uint8")
    return pic, cx, cy


def compose(i, stem):
    return framed(stem, i)[0]


@lru_cache(1)
def opening_frame(stem):
    rgb, cx, cy = framed(stem, opening=True)
    return scene_color.portrait_tone(rgb), cx, cy


def portrait(name, z):
    """开场人像围绕主体微推，文字侧的渐变由 render.PMASK 统一施加。"""
    rgb, cx, cy = opening_frame(name)
    mat = np.array([[z, 0, cx * (1 - z) - z * (w - W) / 2],
                    [0, z, cy * (1 - z) - z * (h - H) / 2]], "f")
    return cv.warpAffine(rgb, mat, (W, H), flags=cv.INTER_LINEAR).astype("f") / 255
