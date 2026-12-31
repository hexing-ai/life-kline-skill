<h1 align="center">纳指与人生 · 人生 K 线</h1>

<p align="center"><strong>一张半身照，一段人物故事，做成一条 41 秒的人生 K 线。</strong></p>

<p align="center">中文 Agent Skill · macOS 本地渲染 · 1080p 横屏短片 + 4∶5 抖音封面</p>

<p align="center">
  <a href="https://github.com/hexing-ai/life-kline-skill/releases/latest/download/life-kline-demo.mp4"><img src="./assets/preview.gif" width="67%" alt="短片节选，林青禾接单后曲线上升，开窑失败时急跌，最后镜头拉远，看见六次转折" /></a>
  <a href="https://github.com/hexing-ai/life-kline-skill/releases/latest/download/cover.png"><img src="./assets/cover.jpg" width="30%" alt="林青禾的独立竖版封面，接了 100 只碗的单，却烧了 101 只" /></a>
</p>

<p align="center">
  <a href="https://github.com/hexing-ai/life-kline-skill/releases/latest/download/life-kline.zip"><strong>下载 Skill</strong></a> ·
  <a href="https://github.com/hexing-ai/life-kline-skill/releases/latest/download/life-kline-demo.mp4">完整有声样片</a> ·
  <a href="./assets/storyboard.jpg">六幕总览</a> ·
  <a href="#快速开始">快速开始</a>
</p>

## 第 101 只碗，给了谁？

小饭馆订了 100 只碗。林青禾头一次独立接单，开窑时，碗裂了大半。她退回定金，开始给每块试片编号。六年后，老店又下了一单。这次她交齐了 100 只，架上还多出一只。

**最后那只，她带回家给妈妈盛饭。**

这段虚构故事在片中只有六幕。接单时，镜头追着亮线上升。开窑失败，碎片飞散，折线急跌。到第 34 秒，镜头拉远，「学徒、接单、退单、试烧、交货、回家」落在同一条曲线上。

[查看这六幕是怎么写的](./skills/life-kline/examples/story.json) · [下载高清封面](https://github.com/hexing-ai/life-kline-skill/releases/latest/download/cover.png) · [示例素材与提示词](./assets/示例来源.md)

## 快速开始

在 **macOS 12 或更高版本**上使用。视频和镜头预览需要 Python 3.9+、FFmpeg、宋体和 Times New Roman。封面需要 Xcode 命令行工具中的 Swift 编译器。渲染器在本地运行，无需视频生成 API。

### 1. 安装 Skill

在项目目录运行 [Skills CLI](https://github.com/vercel-labs/skills)，按提示选择 Codex 或 Claude Code。

```sh
npx skills add hexing-ai/life-kline-skill --skill life-kline
```

也可以[下载 ZIP](https://github.com/hexing-ai/life-kline-skill/releases/latest/download/life-kline.zip)，解压后把整个 `life-kline` 文件夹放进项目的 `.agents/skills/`（Codex）或 `.claude/skills/`（Claude Code）。请保留脚本、引擎、示例和封面目录。

### 2. 用内置故事试拍

新开对话，把这句话发给 Agent。用 Claude Code 时把开头换成 `/life-kline`。

```text
$life-kline 请先检查本机依赖，需要时在工作区新建 Python 虚拟环境。
用自带的林青禾示例生成镜头总览和抖音封面，先不导出视频。
```

打开镜头总览，检查每一幕的画面和两行字幕。确认后说「沿用这份分镜，在新目录导出完整视频」。每次制作都会另建工程，保留原素材。

<details>
<summary><strong>不用 Agent，直接在终端试跑</strong></summary>

从仓库根目录运行。使用独立 ZIP 时，进入解压后的 `life-kline` 目录，把第一行改成 `T="$PWD"`。请先用 `ffmpeg -version` 和 `xcrun --find swiftc` 检查环境。FFmpeg 需支持 libx264、AAC 和 hqdn3d。使用 Homebrew 时可用 `brew install ffmpeg` 安装。

```sh
T="$PWD/skills/life-kline"
W="$(mktemp -d)"
python3 -m venv "$W/venv"
"$W/venv/bin/python" -m pip install -r "$T/engine/requirements.txt"
"$W/venv/bin/python" -B "$T/制作.py" \
  --分镜 "$T/examples/story.json" --素材 "$T/examples" \
  --输出 "$W/预览" --仅预览
printf '校样目录  %s\n' "$W/预览"
```

沿用上面的变量，导出视频和封面。将需要保留的结果从临时目录复制到自己的项目中。

```sh
"$W/venv/bin/python" -B "$T/制作.py" \
  --分镜 "$T/examples/story.json" --素材 "$T/examples" \
  --输出 "$W/成片工程"
```

可选参数包括 `--不做封面`、`--仅封面` 和 `-j 2`（减少渲染进程）。使用自己的音乐时加 `--配乐 "/路径/音乐.mp3" --配乐起点 0`，从指定秒数起至少保留 41.44 秒。替换配乐不会改变分镜节奏。

</details>

### 3. 换成你的故事

准备一张清晰的单人半身照和一段能整理出 **6–12 幕**的经历。尽量留下完整的头发、双肩和手势，再放入作品、现场、老照片或相关城市的夜景。你可以直接给文字和图片，Agent 会整理分镜、配图和字幕，计算曲线起伏。

```text
$life-kline 请把资料文件夹里的采访稿和照片做成一条人物短片，另出一张抖音封面。
重点讲她关店后重新开张的那一年。先核对照片和时间线，缺依据的数字就删掉。
保留原资料，把成片、镜头总览和可编辑工程另存。
```

还没整理素材，可以先用[人物资料搜集提示词](./skills/life-kline/references/01-人物资料搜集提示词.txt)。缺少某一幕的图片时，程序会复用肖像并在取材表中标明。没有夜景时会绘制一幅城市示意图。

## 拿到成片后怎么改

| 你想做的事 | 打开哪里 | 可以这样说 |
| --- | --- | --- |
| 检查每个转折 | `校样/镜头总览.jpg`、`取材.csv` | 「第三幕换成开窑当天的照片，先给我校样。」 |
| 修改视频 | `人物.json`、`校样/分镜.csv` | 「第二幕改短副标题，再导出视频。」 |
| 只改封面 | `封面/封面.json`、`封面/手机预览.png` | 「只改封面第二行，沿用底图，视频保留原样。」 |
| 核对音画 | `校样/声音.csv`、`校样/成片检查.json` | 「检查光环音效是否对齐，确认片尾没有截断。」 |

完整导出为 **1920 × 1080、30 fps、1,243 帧**的 H.264 / AAC MP4，带配乐和音效，无旁白。封面为 **1640 × 2050 PNG**，单独导出。原图与可编辑配置留在本地工程中。

## 制作细节与使用范围

- [Skill 入口](./skills/life-kline/SKILL.md) · [分镜字段与制作流程](./skills/life-kline/references/制作流程.md) · [封面排版和改稿](./skills/life-kline/封面/使用说明.md)
- 想了解如何写逐秒脚本、选择转折和安排音乐，可以读配套的[人生曲线视频制作 SOP](https://github.com/hexing-ai/life-curve-video-sop)。
- 「人生指数」和涨跌幅只表达剧情。示例人物与经历均为虚构，图片由 AI 生成。制作真实传记时请核对事实、图片、肖像和音乐授权。
- 工程可能包含原图、照片元数据和配乐。公开分享前请检查文件。制作脚本不会自动上传或发布成片。
