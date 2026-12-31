"""分镜时钟。帧从 0 起，停顿区间前闭后开；同一份分镜供画面和音效读取。"""
from bisect import bisect_right
from director import direct
from person import EVENTS

SHOTS, RINGS, POSES, SHORT = direct(EVENTS)
CUTS = [s[0] for s in SHOTS]
HOLDS = [(prev[-1][0], nxt) for (_, prev), (nxt, _) in zip(SHOTS, SHOTS[1:])]


def at_hold(f):
    return next(((a, b) for a, b in HOLDS if a <= f < b), None)


def section(f):
    return max(0, bisect_right(CUTS, f) - 1)


def step(u):
    u = max(0.0, min(1.0, u))
    return u * u * (3.0 - 2.0 * u)


def exposure(f):
    """停顿时图像完全退场，重新起笔才渐显下一幕。"""
    if f < CUTS[0]:
        return 1.0 - step((f - CUTS[0] + 15) / 11)
    i = section(f)
    alpha = step((f - CUTS[i] + 1) / (10 if i and HOLDS[i-1][1] - HOLDS[i-1][0] >= 19 else 7))
    return alpha * (1.0 - step((f - HOLDS[i][0] + 8) / 8)) if i < len(HOLDS) else alpha
