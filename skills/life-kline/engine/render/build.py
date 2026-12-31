#!/usr/bin/env python3
"""将多个进程生成的 RGB 帧顺序送入同一个 H.264 编码器。"""
import argparse
import concurrent.futures as cf
import math
import multiprocessing as mp
import os
import re
import shutil
import signal
import subprocess as sp
import sys
import tempfile
import wave
from collections import deque
from fractions import Fraction
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for var in (
    "OMP_NUM_THREADS",
    "OPENBLAS_NUM_THREADS",
    "VECLIB_MAXIMUM_THREADS",
    "MKL_NUM_THREADS",
    "NUMEXPR_NUM_THREADS",
    "OPENCV_FOR_THREADS_NUM",
):
    os.environ[var] = "1"
os.environ["PYTHONHASHSEED"] = "0"
sys.dont_write_bytecode = True


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def check_track(path, seconds):
    # 读取音频包的时间基与最后一个包的有效时长，排除 AAC 补齐的尾部样本。
    log = sp.check_output(
        FF + ["-copyts", "-i", str(path), "-map", "0:a:0", "-c:a", "copy", "-f", "framehash", "-"],
        text=True,
    )
    tb = re.search(r"#tb 0:\s*(\d+/\d+)", log)
    packets = [line.split(",") for line in log.splitlines() if line.startswith("0,")]
    require(tb and packets and re.search(r"#codec_id 0:\s*aac\b", log), "音轨需为 AAC")
    base = Fraction(tb[1])
    end = (int(packets[-1][2]) + int(packets[-1][3])) * base
    require(int(packets[0][2]) <= 0 and any(int(p[2]) == 0 for p in packets[:3]), "音轨需从零秒开始")
    require(abs(float(end) - seconds) <= 1e-7, f"音轨时长 {float(end):.6f} 秒，项目时长 {seconds:.6f} 秒")



def mix(person, temp, seconds):
    song = Path(person.BGM_FILE).expanduser()
    if not song.is_absolute():
        song = HERE / song
    require(song.is_file(), f"找不到音乐 {song}")
    cut, wav = temp / "cut.wav", temp / "mix.wav"
    fade = min(1.4, seconds)
    sp.run(
        FF
        + [
            "-protocol_whitelist", "file", "-f", "mp3",
            "-ss",
            str(person.BGM_START),
            "-t",
            str(seconds),
            "-i",
            str(song),
            "-map",
            "0:a:0",
            "-af",
            f"afade=t=in:d=0.04,afade=t=out:st={seconds-fade}:d={fade}",
            "-ac",
            "2",
            "-ar",
            "44100",
            "-c:a",
            "pcm_s16le",
            str(cut),
        ],
        check=True,
    )
    with wave.open(str(cut), "rb") as w:
        require(w.getnframes() == round(seconds * 44100), "音乐长度不足，请从配乐起点起至少保留 41.44 秒")
    import sfx

    sfx.mix(cut, wav)
    return wav


def init_worker():
    global scene
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    import cv2

    cv2.setNumThreads(1)
    import render as scene


def frame(index):
    rgb = scene.render(index)
    require(rgb.shape == (scene.H, scene.W, 3) and rgb.dtype.name == "uint8", f"第 {index} 帧不是 RGB24")
    return rgb.tobytes()


def frames(n, jobs):
    # 限制预取数量，内存用量与片长无关。
    pending = deque()
    pool = cf.ProcessPoolExecutor(
        max_workers=jobs, mp_context=mp.get_context("spawn"), initializer=init_worker
    )
    try:
        for i in range(n):
            pending.append(pool.submit(frame, i))
            if len(pending) >= jobs * 2:
                yield pending.popleft().result()
        while pending:
            yield pending.popleft().result()
    finally:
        pool.shutdown(wait=True, cancel_futures=True)


def encode(scene, audio, target, options):
    codec = ["-c:a", "aac", "-b:a", "320k", "-ar", "44100"]
    cmd = FF + [
        "-filter_threads",
        "1",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        f"{scene.W}x{scene.H}",
        "-r",
        str(scene.FPS),
        "-i",
        "pipe:0",
        "-i",
        str(audio),
        "-map",
        "0:v:0",
        "-map",
        "1:a:0",
        "-vf",
        "hqdn3d=2:2:4:4",
        "-c:v",
        "libx264",
        "-threads:v",
        "4",
        "-preset",
        "medium",
        "-crf",
        str(options.crf),
        "-pix_fmt",
        "yuv420p",
        *codec,
        "-movie_timescale",
        "44100",
        "-movflags",
        "+faststart",
        str(target),
    ]
    n = scene.NF
    print(f"{scene.W}×{scene.H} · {scene.FPS} fps · {n} 帧 · {options.jobs} 个渲染进程", flush=True)
    with sp.Popen(cmd, stdin=sp.PIPE) as proc:
        try:
            for i, data in enumerate(frames(n, options.jobs), 1):
                proc.stdin.write(data)
                if i == 1 or i % 30 == 0 or i == n:
                    print(f"已渲染 {i}/{n} 帧   {i/n:.1%}", flush=True)
            proc.stdin.close()
            require(proc.wait() == 0, "FFmpeg 输出失败")
        finally:
            if proc.poll() is None:
                proc.terminate()
                proc.wait()


def ffmpeg():
    exe = os.environ.get("FFMPEG") or "ffmpeg"
    path = shutil.which(exe)
    require(path, "找不到 ffmpeg，请安装 FFmpeg 或将 FFMPEG 设为可执行文件的完整路径")
    return path


def main():
    global FF
    parser = argparse.ArgumentParser(description="人生 K 线高清渲染。按发环与全景收束时点混音。")
    parser.add_argument("--out", type=Path, help="输出 MP4，传入相对路径时基于当前工作目录")
    parser.add_argument("--jobs", "-j", type=int, default=4, choices=range(1, 17), help="渲染进程数，默认 4")
    parser.add_argument("--crf", type=int, default=16, choices=range(0, 31), help="画质参数，默认 16，越低文件越大")
    opts = parser.parse_args()
    exe = ffmpeg()
    FF = [exe, "-nostdin", "-hide_banner", "-loglevel", "error", "-xerror"]
    import person, render

    dest = (opts.out or ROOT / person.OUT_NAME).expanduser().absolute()
    require(dest.suffix.lower() == ".mp4", "请指定 .mp4 输出路径")
    require(not dest.exists() and not dest.is_symlink(), f"{dest} 已存在，请用 --out 另取文件名")
    seconds = float(person.PLAY_SECONDS)
    require(seconds > 0 and math.isclose(render.NF / render.FPS, seconds), "片长须与整数帧数匹配")
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent, prefix=".kline-") as folder:
        temp = Path(folder)
        print("按光环与全景收束时点合成音轨", flush=True)
        audio = mix(person, temp, seconds)
        target = temp / "output.mp4"
        encode(render, audio, target, opts)
        check_track(target, seconds)
        # 临时目录与成片在同一文件系统。若导出途中出现同名文件则安全退出。
        os.link(target, dest)
    print(f"已生成 {dest}", flush=True)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit("已停止，保留原有成片")
    except (OSError, ValueError, sp.CalledProcessError, ImportError) as error:
        sys.exit(f"生成失败 · {error}")
