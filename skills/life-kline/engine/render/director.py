"""按人物事件生成 30fps 分镜，独立于图片、字体和音频库。所有时间均为母版帧。"""
from math import isfinite, sin, cos
from itertools import combinations
from random import Random

START, END, RUN_LENGTH = 82, 1036, 16084


def cuts_for(n):
    """12 幕沿用审定的音乐切点。较少的幕均分第 6 至 80 拍，切在整拍上。"""
    if not 6 <= n <= 12:
        raise ValueError("人生曲线需要按时间排列的 6–12 幕")
    if n == 12:
        return [82, 156, 234, 311, 389, 467, 544, 622, 700, 777, 855, 939]
    return [START] + [round(30 * (0.016 + 0.43153 * (6 + round(74 * i / n)))) for i in range(1, n)]


def _accents(delta):
    # 方向改变的峰谷、单次大幅变化都可进入候选。相近的候选要足够突出才能连用。
    strengths = []
    for d, after in zip(delta, delta[1:]):
        reverse = min(abs(d), abs(after)) if d * after < 0 else 0
        strengths.append(abs(d) + .55 * reverse + .28 * abs(after))
    count = 3 if len(delta) >= 10 else 2
    unit = max(10, max(strengths))

    def merit(seq):
        value = sum(strengths[i] / unit for i in seq)
        value -= sum(.34 if b - a == 1 else .06 if b - a == 2 else 0 for a, b in zip(seq, seq[1:]))
        # 同分时让停顿分散，避免连续数幕停留过长。
        return value - .06 * sum(abs((i + .5) / len(strengths) - (j + .5) / count)
                                 for j, i in enumerate(seq))

    return set(max(combinations(range(len(strengths)), count), key=merit)), strengths


def _knots(i, start, stop, width, prev, target, final):
    """每幕在短标处落到目标值，经过一个小回折，在停点重新落准。"""
    d = target - prev
    sign = 1 if d >= 0 else -1
    amp = min(9.8, 3.85 + .094 * abs(d))
    rng = Random(9741 + i * 137 + round(abs(d) * 7))
    steps = max(7, round((stop - start) / 7.2))
    # 同一条线里长笔推进，短笔回撤。折笔力度带有延续性，避免形成整齐齿列。
    weights = [rng.uniform(.42, 1.71) for _ in range(steps)]
    durations = [rng.uniform(.72, 1.26) for _ in range(steps)]
    reach = .85 if final else .80
    moment = round(start + (stop - start) * reach)
    mark = round(width * (.89 if final else rng.uniform(.66,.82)))
    punch = (.30, .58, .72, .46)[i % 4] if d > -40 else .19
    power = min(.68 if d < 0 else .52, abs(d)/149)
    # 动作幅度足够大时，在一笔内急升或下挫，随后反弹。端点始终由故事决定。
    decisive = max(2, min(steps-2, round(steps*punch)))
    if abs(d) > 45:
        weights[decisive-1] = .35 if d<0 else .53
    knots = [(start, 0, prev)] if i == 0 else []
    drift = 0.
    last_kick = 0.
    for j in range(1, steps):
        u = sum(weights[:j]) / sum(weights)
        t = sum(durations[:j]) / sum(durations)
        progress = (1 - power) * u + power * int(j>=decisive)
        drift = max(-1.4,min(1.4,drift*.71 + rng.uniform(-.92,.92)))
        kick = rng.uniform(-.86,.86)
        if abs(kick-last_kick)<.34:
            kick = (.42 if last_kick<0 else -.42)*rng.uniform(.55,1.15)
        if j==decisive and abs(d)>45:
            kick = sign*.85
        elif j==decisive+1 and abs(d)>45:
            kick = -sign*.95
        last_kick=kick
        v = prev + d * progress + amp*(kick+.87*drift)
        v = min(189, max(14, round(v)))
        knots.append((round(start + t * (moment - start)), round(mark * u), v))
    knots.append((moment, mark, target))
    for u, factor in ((rng.uniform(.23,.37), -rng.uniform(.48,1.14)), (rng.uniform(.61,.74), rng.uniform(-.3,.61))):
        v = target + sign * round(amp * factor)
        v = min(max(prev, target, 189), max(min(prev, target, 14), v))
        knots.append((round(moment + (stop - moment) * u), round(mark + (width - mark) * u), v))
    knots.append((stop, width, target))
    return knots, moment


def direct(events):
    """返回 SHOTS、RINGS、POSES、SHORT。光圈第一列即实际发环帧，也是声音的唯一触发帧。"""
    n = len(events)
    cuts = cuts_for(n)
    scores = [float(e["score"]) for e in events]
    if not all(isfinite(v) for v in scores):
        raise ValueError("剧情分值必须是有限数值")
    prev = max(min(14, scores[0]), scores[0] - 38)
    delta = [v - a for v, a in zip(scores, [prev] + scores)]
    accents, strengths = _accents(delta)
    shots, rings, tags = [], [], {}
    poses = {START: (790, 836, .86, -.12, .08), END: (1258, 612, .91, -.02, .18)}
    for i, (start, target, d) in enumerate(zip(cuts, scores, delta)):
        final = i == n - 1
        long = i in accents
        if final:
            stop = END
        else:
            hold = (19 + min(8, round(strengths[i] / 18)) if long
                    else 6 + min(5, round(strengths[i] / 9)))
            stop = cuts[i + 1] - hold
        # 均匀分配世界坐标，片尾全景的相邻标签至少相隔约 142 像素。
        width = round((i + 1) * RUN_LENGTH / n) - round(i * RUN_LENGTH / n)
        knots, mark = _knots(i, start, stop, width, prev, target, final)
        shots.append((start, knots))
        tags[mark] = events[i]["tag"]
        speed = min(1, abs(d) / 82)
        direction = d / max(28, abs(d))
        phase = i * 2.39996
        # 长停在刹车帧发环。平稳段允许只走线；最后一幕让光圈在拉远前消散。
        if long or abs(d) >= 12 or (not final and (not rings or stop - rings[-1][0] > 130)):
            onset = stop if long else mark
            if final:
                # 片尾 B 的前导从拉远前 26 帧开始。留 16 帧给最后的短音和呼吸，
                # 在已有的折点中选一处显著变化，绝不把触发点移到两笔之间。
                earliest = rings[-1][0] + 66 if rings else start
                eligible = [(a, b) for a, b in zip(knots, knots[1:]) if earliest <= b[0] <= END - 42]
                onset = max(eligible, key=lambda pair: abs(pair[1][2] - pair[0][2])
                            + .55 * (pair[1][0] - start))[1][0] if eligible else None
            if d < 0:
                color = "ice" if long else "ruby"
            else:
                color = "gold" if long else ("sky", "mint", "lilac", "gold")[i % 4]
            if onset is not None:
                rings.append((onset, onset, color))
        # 线头在近景内自由起伏，大变化时拉开镜头保留上一段斜线。
        lens = 1.13 - .46 * speed
        if i:
            poses[start + 2] = (1240, round(654 + direction * 104),
                                lens * .92, -.065 * direction, .14)
        interior = [k for k in knots if start < k[0] < mark]
        for j in (len(interior) // 3, 2 * len(interior) // 3):
            f, _, v = interior[j]
            drift = v - (prev + d * (f - start) / (mark - start))
            y = 651 - 52 * direction - max(-128, min(128, drift * 10))
            a = phase + j * 1.4
            poses[f] = (round(1240 + 72 * sin(a)), round(y), lens * (1 + .1 * cos(a)),
                        .078 * sin(a + 1), .14 + .13 * cos(a))
        tip_y = round(645 - direction * (98 + 35 * speed))
        poses[mark] = (round(1250 + 61 * sin(phase)), tip_y, lens * 1.08,
                       -.073 * direction, .21 + .08 * cos(phase))
        if not final:
            poses[stop] = (1244, tip_y + 13, lens * (1.29 if long else 1.06),
                           -.06 * direction, .30 if long else .19)
            poses[cuts[i+1] - 2] = (1205, round(.62 * tip_y + .38 * 651),
                                    lens * (1.62 if long else 1.21), -.095 * direction,
                                    .395 if long else .26)
        prev = target
    return shots, rings, [(f, *poses[f]) for f in sorted(poses)], tags
