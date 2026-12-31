"""在光环触发时播放 02，按停顿长度处理余震，片尾 B 跟随全景收束。"""

from pathlib import Path

import numpy as np
from scipy.io import wavfile

import person
import staging

SR = 44100
FPS = 30
SPF = SR // FPS
BGM_GAIN = 0.78
# B 文件的前导和余音均保留。其重击位于文件内 2.174 秒，早于全景落稳约 0.26 秒。
B_LEAD_FRAMES = 73
B_STRIKE = 2.174
SOUNDS = Path(__file__).resolve().parents[1] / "音效"
FILES = {"02": SOUNDS / "02-带余震.wav", "B": SOUNDS / "B-片尾.wav"}


def _read(path):
    rate, audio = wavfile.read(path)
    if rate != SR or audio.dtype != np.int16 or audio.ndim != 2 or audio.shape[1] != 2:
        raise ValueError(f"{path} 应为 44.1 kHz、16 位、双声道 PCM WAV")
    return audio.astype("f") / 32768


def cues():
    """按成片时间列出音效。起帧从 0 计，秒数含文件前置留白，增益以 dB 计。"""
    result = []

    def cue(kind, frame, mode, db, duration):
        result.append(
            dict(
                kind=kind,
                frame=frame,
                seconds=frame / FPS,
                mode=mode,
                db=db,
                duration=round(duration * SR) / SR,
                hit_seconds=frame / FPS + (B_STRIKE if kind == "B" else 0),
            )
        )

    for f, _, _ in staging.RINGS:
        a, b = staging.at_hold(f) or (f, f)
        frame = int(f) - person.IN_FRAME
        if b - a >= 18 and b - f >= 15:
            cue("02", frame, "full", 0.0, 2.2)
        else:
            hold = min(1.0, (b - f) / 15)
            cue("02", frame, "short", -5.0 + hold, 0.35 + 0.15 * hold)
    fit = next((time for time, zoom in person.ZOOM if zoom == "fit"), None)
    if fit is None:
        raise ValueError("缺少片尾全景的起始时间，请检查 ZOOM")
    end = round(fit * FPS) + person.PULLBACK_FRAMES - person.IN_FRAME
    cue("B", end - B_LEAD_FRAMES, "full", 0.0, 5.2)
    return sorted(result, key=lambda c: c["frame"])


def mix(cut, wav):
    bed = _read(cut)
    expected = round(person.PLAY_SECONDS * FPS) * SPF
    if len(bed) != expected:
        raise ValueError(f"音乐样本数 {len(bed)} 与成片所需的 {expected} 不一致")
    bed *= BGM_GAIN
    fx = np.zeros_like(bed)
    sounds = {kind: _read(path) for kind, path in FILES.items()}
    for c in cues():
        start = c["frame"] * SPF
        length = round(c["duration"] * SR)
        end = start + length
        if start < 0 or end > expected:
            raise ValueError(f"音效超出片长，请检查第 {c['frame']} 帧的 {c['kind']} 与片尾留白")
        y = sounds[c["kind"]][:length].copy()
        if len(y) != length:
            raise ValueError(f"音效素材长度不足，请检查 {FILES[c['kind']]}")
        if c["mode"] == "short":
            # 留下起音与前 95 毫秒，再用半个余弦周期消退。
            k = round(0.095 * SR)
            y[k:] *= (0.5 + 0.5 * np.cos(np.linspace(0, np.pi, length - k)))[:, None]
            y *= 10 ** (c["db"] / 20)
        if np.any(fx[start:end]):
            raise ValueError(f"第 {c['frame']} 帧的音效与上一处重叠，请检查发环和收束时间")
        fx[start:end] += y
    out = bed + fx
    peak = float(np.max(np.abs(out)))
    if peak >= 0.89:
        out *= 0.88 / peak
    wavfile.write(wav, SR, np.rint(out * 32767).astype("<i2"))
