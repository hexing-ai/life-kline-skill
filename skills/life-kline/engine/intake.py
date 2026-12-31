"""校验人物分镜并复制实际使用的图像。不遍历其他项目，也不执行素材内的文本。"""
import csv
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unicodedata
from PIL import Image, ImageOps, UnidentifiedImageError

# Vision 使用左下原点，返回给合成器前转为左上原点。只读标准化之后的本地 JPEG。
_VISION = """
import Foundation
import Vision
for (i, name) in CommandLine.arguments.dropFirst().enumerated() {
    let task = VNDetectFaceRectanglesRequest()
    let req = VNImageRequestHandler(url: URL(fileURLWithPath: name), options: [:])
    do { try req.perform([task]) } catch { continue }
    for face in task.results ?? [] {
        let r = face.boundingBox
        if face.confidence >= 0.55 && r.height >= 0.10 && r.midX >= 0.04 && r.midX <= 0.96 {
            print(i, r.midX, 1-r.midY, r.height, r.width*r.height)
        }
    }
}
"""


def _faces(paths):
    """按面积挑可信的最大人脸。没有系统 Vision 或没有检测到时，交由构图模块降级。"""
    faces = {}
    if sys.platform != "darwin" or not shutil.which("swift") or not paths:
        return faces
    try:
        job = subprocess.run(["swift", "-", *map(str, paths)], input=_VISION, text=True,
                             capture_output=True, timeout=90, check=True)
        for row in job.stdout.splitlines():
            i, x, y, h, area = row.split()
            key = paths[int(i)].stem
            if float(area) > faces.get(key, (0, 0, 0, 0))[-1]:
                faces[key] = tuple(round(float(v), 6) for v in (x, y, h, area))
    except (OSError, subprocess.SubprocessError, ValueError, IndexError):
        print("系统人脸识别不可用，沿用指定焦点或自动构图。", file=sys.stderr)
    return faces


def _text(value, key, optional=False):
    if optional and value is None:
        return ""
    if not isinstance(value, str) or (not optional and not value.strip()) or len(value.splitlines()) > 1:
        raise ValueError(f"{key} 需要一行{'非空' if not optional else ''}文字")
    return value.strip()


def _year(v, key):
    if type(v) != int or not 1 <= v <= 9999:
        raise ValueError(f"{key} 须为公历年份整数")
    return v


def _validate(data):
    if not isinstance(data, dict):
        raise ValueError("人物文件须为 JSON 对象")
    name = data["name"] = _text(data.get("name"), "name")
    if name in (".", "..") or any(c in name for c in "/\\:\0"):
        raise ValueError("姓名不能包含路径分隔符")
    for key, count in (("opening", 2), ("summary", 3)):
        if not isinstance(data.get(key), list) or len(data[key]) != count:
            raise ValueError(f"{key} 需要 {count} 行文字")
        data[key] = [_text(s, key) for s in data[key]]
    events = data.get("events")
    if not isinstance(events, list) or not 6 <= len(events) <= 12:
        raise ValueError("events 须含 6–12 幕")
    previous = _year(data["birth"], "birth") if data.get("birth") is not None else 0
    for i, event in enumerate(events, 1):
        key = f"第 {i} 幕"
        if not isinstance(event, dict):
            raise ValueError(f"{key} 应为 JSON 对象")
        year = _year(event.get("year"), key + " year")
        if year < previous:
            raise ValueError(f"{key} 年份早于出生年或上一幕")
        previous = year
        for field in ("main", "sub", "tag"):
            event[field] = _text(event.get(field), key + " " + field)
        if sum(2 if unicodedata.east_asian_width(c) in "WFA" else 1 for c in event["tag"]) > 8:
            raise ValueError(f"{key} tag 最多容纳 4 个汉字或 8 个半角字符")
        if type(event.get("score")) not in (int, float) or not 14 <= event["score"] <= 189:
            raise ValueError(f"{key} score 须为 14 到 189 之间的数字")
    for key in ("focus_map", "face_height"):
        if not isinstance(data.get(key, {}), dict):
            raise ValueError(f"{key} 须为 JSON 对象")


def _source(root, name):
    if name in (None, ""):
        return None
    if not isinstance(name, str):
        raise ValueError("图片路径应为字符串")
    src = (root / name).resolve()
    if not src.is_relative_to(root):
        raise ValueError(f"图片超出本人物的素材目录：{name}")
    if not src.exists():
        return None
    if not src.is_file():
        raise ValueError(f"图片路径不是文件：{name}")
    return src


def _jpeg(src, dest):
    """已转正的 RGB JPEG 验证后直接复制。其他栅格图先转正再高质量导出。"""
    try:
        try:
            formats = ("JPEG", "PNG", "WEBP", "TIFF", "GIF", "BMP", "AVIF", "JPEG2000")
            available = set(Image.registered_extensions().values())
            im = Image.open(src, formats=[fmt for fmt in formats if fmt in available])
        except UnidentifiedImageError:
            if src.suffix.lower() not in (".heic", ".heif", ".avif") or not shutil.which("sips"):
                raise
            decoded = dest.with_suffix(".png")
            subprocess.run(["sips", "-s", "format", "png", str(src), "--out", str(decoded)],
                           capture_output=True, check=True, timeout=60)
            im = Image.open(decoded)
        with im:
            im.load()
            if im.format == "JPEG" and im.mode == "RGB" and im.getexif().get(274, 1) == 1:
                shutil.copyfile(src, dest)
                return im.size
            oriented = ImageOps.exif_transpose(im)
            if "A" in oriented.getbands() or "transparency" in oriented.info:
                rgba = oriented.convert("RGBA")
                out = Image.new("RGB", rgba.size, (21, 24, 32))
                out.paste(rgba, mask=rgba.getchannel("A"))
            else:
                out = oriented.convert("RGB")
            out.save(dest, quality=97, subsampling=0)
            return out.size
    except (OSError, SyntaxError, ValueError, KeyError, Image.DecompressionBombError, subprocess.SubprocessError) as err:
        raise ValueError(f"无法读取图片 {src.name}，请检查文件内容和格式") from err


def _point(point, stem):
    if point is not None and not (
        isinstance(point, list) and len(point) == 2 and
        all(type(v) in (int, float) and 0 <= v <= 1 for v in point)
    ):
        raise ValueError(f"{stem} 焦点须为转正后从左上角量取的 [x,y]，各值在 0–1 之间")
    return point


def _cell(v):
    # 表格应用打开 CSV 时按文本处理可能以运算符开头的文件名、署名。
    return "'" + v if isinstance(v, str) and v.lstrip().startswith(("=", "+", "-", "@")) else v


def prepare(profile_path, srcdir, project):
    """返回标准人物字典。所有原始图均限制在 srcdir 内，project 必须是单独的工程副本。"""
    root, out = Path(srcdir).resolve(strict=True), Path(project).resolve()
    if not root.is_dir() or root == out:
        raise ValueError("素材根目录须存在，工程须写入独立目录")
    data = json.loads(Path(profile_path).read_text(encoding="utf-8-sig"))
    _validate(data)
    events = data["events"]
    out.mkdir(parents=True, exist_ok=True)
    raw = out / "素材" / "raw"
    if not raw.resolve().is_relative_to(out):
        raise ValueError("输出素材目录不能指向工程外部")
    slots = [("portrait", data, "portrait", "portrait_credit", "portrait_focus")]
    slots += [(f"s{i:02d}", e, "image", "credit", "focus") for i, e in enumerate(events, 1)]
    slots.append(("night", data, "night", "night_credit", "night_focus"))
    focus_map, heights, rows, cache = {}, {}, [], {}
    with TemporaryDirectory(dir=out, prefix=".intake-") as temp:
        temp = Path(temp)
        for stem, obj, image, credit, focus in slots:
            original = obj.get(image)
            src = _source(root, original)
            if stem == "portrait" and not src:
                raise ValueError("缺少肖像 portrait，请在本人物的素材目录下提供一张可读照片")
            note = "指定图片"
            dest = temp / (stem + ".jpg")
            if not src and stem == "night":
                from render.skyline import draw
                image_out=Image.fromarray(draw())
                w,h=image_out.size
                image_out.save(dest,quality=97,subsampling=0)
                note = "缺少夜景，使用程序绘制的城市灯光"
                origin = "内置城市示意"
                obj[credit] = "城市夜景  ·  示意画面"
            else:
                if not src:
                    old = rows[0]
                    src = root / old["来源文件"]
                    obj[credit] = old["署名"]
                    note = "缺图，复用" + old["位置"]
                origin = src.relative_to(root).as_posix()
                obj[credit] = _text(obj.get(credit), credit, optional=True)
                if src in cache:
                    copy, (w, h) = cache[src]
                    shutil.copyfile(copy, dest)
                else:
                    w, h = _jpeg(src, dest)
                    cache[src] = dest, (w, h)
            obj[image] = (raw / dest.name).relative_to(out).as_posix()
            point = _point(obj.get(focus, data.get("focus_map", {}).get(stem)), stem)
            if not point and note != "指定图片" and stem != "night":
                point = focus_map.get("portrait")
            if point:
                focus_map[stem] = point
            old_height = data.get("face_height", {}).get(stem)
            if old_height is not None and stem != "night":
                if type(old_height) not in (int, float) or not 0 < old_height <= 1:
                    raise ValueError(f"{stem} 的 face_height 须在 (0,1] 内")
                heights[stem] = old_height
            rows.append({"位置": stem, "原填路径": original or "", "来源文件": origin,
                         "工程图片": obj[image], "宽": w, "高": h, "用图说明": note, "署名": obj[credit]})
        faces = _faces([temp / (r["位置"] + ".jpg") for r in rows[:-1] if r["位置"] not in heights])
        for r in rows:
            stem = r["位置"]
            face = faces.get(stem)
            method = "指定或沿用焦点" if stem in focus_map else "自动构图"
            if face:
                x, y, h, _ = face
                if stem not in focus_map:
                    focus_map[stem] = [x, y]
                    method = "系统人脸检测"
                # 用户在多人画面选了其他主体时，不套用最大人脸的尺寸。
                if math.dist(focus_map[stem], [x, y]) < max(.1, h * .6):
                    heights[stem] = h
            r.update({"构图": method, "焦点": str(focus_map.get(stem, "")), "脸高占比": heights.get(stem, "")})
        data.update(focus_map=focus_map, face_height=heights)
        (temp / "人物.json").write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
                                        encoding="utf-8")
        with (temp / "取材.csv").open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows({k: _cell(v) for k, v in row.items()} for row in rows)
        raw.mkdir(parents=True, exist_ok=True)
        for p in temp.glob("*.jpg"):
            p.replace(raw / p.name)
        for filename in ("人物.json", "取材.csv"):
            (temp / filename).replace(out / filename)
    return data
