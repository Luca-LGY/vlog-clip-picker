# 剪辑准备 · Vlog Clip Picker

一个专门用于**正式剪辑前的素材整理、主线策划与人工视频选片**的 Agent Skill。

当你把几十到上百 GB 的原始旅拍、运动相机或手机素材（例如 DJI Osmo Action、GoPro、iPhone、Sony，常存放在外接移动硬盘中）丢给 AI 剪辑时，直接「盲剪并导出成片」很容易出现尴尬表情、半张脸、同机位连续重复、人声被 BGM 盖住或外接硬盘并发读取卡死等问题。

**Vlog Clip Picker** 把剪辑拆成「**先审片定稿，再一次性精剪导出**」的两段式协作：Agent 会先安全盘点全部素材、套还原 LUT 看图听声、排出完整故事主线与精选备选池，然后一键生成一个**带画面编号的本地离线 HTML 视频挑选器**（`打开审片挑选器.html`）和几条连播串烧视频。你直接看动态视频点选「选用 / 删掉 / 写备注」，复制一行选片结果发回给 Agent，确认满意后再进剪辑软件精调与出片。

---

## 什么时候用

| 你遇到的情况 | Vlog Clip Picker 会给你什么 |
| :--- | :--- |
| 拍完一趟旅行，外接硬盘里堆着 100GB+ 上百条零散视频，懒得一条条翻 | 自动跳过 macOS `._*` 隐藏垃圾文件，按顺序安全盘点时长、分辨率与拍摄时间，绝不并发拖死移动硬盘 |
| 拍的是 D-Log M / S-Log3 / Apple Log 灰片，直接看缩略图完全看不出色彩和表情 | 盘点、接触表和动态审片视频全程自动套入你的 `.cube` 还原 LUT，所见即所得 |
| 担心 AI 光听音频或盲剪，把撩头发、眨眼、半张脸、同角度重复镜头剪进成片 | 强制执行「人像逐秒抽帧检查」和「防同机位连播」规则，并把所有主线镜头和备选镜头做成动态视频让你自己拍板 |
| 想保留旅途中真实的笑声与对话，但又怕混进大风噪或景区大喇叭 | 自动按人声频段（`300–3000Hz`）对比低频风噪做打分筛查，并在主线预览里自动对人声段压低 BGM（Auto-Ducking） |
| 看静态截图太难判断动态效果，想要直接看视频选，选完一键告诉 AI 怎么改 | 生成 `打开审片挑选器.html` + 带左上角编号的连播串烧 MP4，支持逐镜点播、写单镜备注、浏览器防刷新保存与一键复制选片指令 |

---

## 四步工作流

1. **安全盘点与快筛（`scan` + `sheets` + `audio-scan`）**
   - 顺序读取所有视频元数据并按拍摄时间排序；
   - 使用 FFmpeg 关键帧快速定位（`-ss` 前置）批量生成套好 LUT 的接触表；
   - 可选对人像/互动素材跑人声频段扫描，导出短音频试听，提前避开风噪与景区广播。
2. **主线策划与人像质检**
   - 按行程或情绪起承转合排出一版主线成片（`#01–#NN`），同时从剩余好镜头里整理出 10–18 段高质量备选池（`P01–PMM` 或分组候选 `1A/2A/3A`）；
   - 对人像与说话片段执行 `1 帧/秒` 逐秒核验，剔除半张脸、挡镜头或表情不佳的区间。
3. **生成离线视频审片挑选器（`build`）并停下来等你选片**
   - 利用 macOS VideoToolbox 硬件编解码（其他平台自动回退 `libx264`）快速渲染所有带左上角编号的短片、`01_主线成片带编号预览.mp4`、各组备选串烧 MP4，以及本地交互网页 `打开审片挑选器.html`；
   - 浏览器中直接本地播放，无需联网或启动服务器：
     - 播放新卡片时**自动暂停其他正在播放的视频**，绝不串音；
     - 支持按「全部 / 只看主线 / 只看备选 / 只看已勾选」快速筛选；
     - 每段支持勾选「✓ 选用/加入」「✕ 删掉/换掉」及填写**单镜备注**（如「往后截 2 秒」「调平」），底部支持写**整体要求**（如「时长可以拉长」「别换 BGM」）；
     - 勾选状态自动存入 `localStorage`，手滑刷新页面也不丢进度；
     - 点右下角「**一键复制选片结果**」即可粘贴发回对话。
4. **按你拍板的选片结果进剪辑工具精剪出片**
   - 兼容任意后续剪辑流程（Editroom MCP、Premiere、Final Cut Pro、剪映、Remotion、HyperFrames 或 FFmpeg）；
   - 内置实战护栏：例如给外接硬盘大文件开 AI 人声分离前，先无损裁出 5–10 秒小片段放到本机 SSD，避免剪辑软件后台扫描几 GB 原片卡死。

---

## 运行依赖

- **Python 3**（零第三方依赖，仅使用标准库；可用 `uv run` 或 `python3` 运行）
- **FFmpeg & FFprobe**（需在 `PATH` 中可用；macOS 自动启用 VideoToolbox 硬件编解码加速）
- **任意现代浏览器**（Safari / Chrome / Edge 直接打开本地 `打开审片挑选器.html`）

---

## 安装

### 方式一：使用 `skills` CLI 一键安装（推荐）

```bash
npx skills add Luca-LGY/vlog-clip-picker
```

### 方式二：手动安装到 Antigravity / Codex / Claude Code

将本仓库中的 [`skills/vlog-clip-picker`](skills/vlog-clip-picker/) 目录复制到对应工具的技能目录（保留其中的 `SKILL.md`、`scripts/` 和 `references/`）：

- **Antigravity / Codex（全局）**：`~/.agents/skills/vlog-clip-picker/`
- **Antigravity（全局配置目录）**：`~/.gemini/config/skills/vlog-clip-picker/`
- **Claude Code（全局）**：`~/.claude/skills/vlog-clip-picker/`
- **单项目本地使用**：`<项目根目录>/.agents/skills/vlog-clip-picker/`

---

## 快速开始

安装后，把你的素材目录（以及可选的 `.cube` 还原 LUT、参考风格或 BGM 路径）直接发给 Agent：

> 用 `vlog-clip-picker` 帮我整理 `/Volumes/ExternalDrive/raw_footage` 里这 110G 素材，还原 LUT 在 `/path/to/D-Log_M_to_Rec709.cube`，背景音乐用 `/path/to/bgm.wav`。先给我规划一条完整主线并生成视频审片挑选器，等我选好素材后再正式剪辑导出。

打开生成的 `打开审片挑选器.html` 看完视频、点完勾选后，点右下角复制并直接发回：

> 选用/新增：3A、1A、2A、P01、P05；删掉/换掉：#06、#15、#26；单镜备注：#17(往后截2秒)；整体要求：时长可以拉长一点，保留原声，其余保留。

Agent 就会严格按你确认的镜头顺序和备注完成后续精剪与最终导出。

---

## 内置命令行脚本速查

核心工具位于 [`skills/vlog-clip-picker/scripts/vlog_picker.py`](skills/vlog-clip-picker/scripts/vlog_picker.py)，包含 4 个独立子命令：

| 子命令 | 作用 | 常用参数 |
| :--- | :--- | :--- |
| `scan` | 顺序扫描原始素材并输出元数据 JSON（自动过滤 `._*` 垃圾文件） | `--input <目录...> --output inventory.json [--min-duration 1.5]` |
| `sheets` | 生成套 LUT 的全盘接触表，或对单条视频做逐秒抽帧条带 | `--inventory ...` 或 `--clip <视频> --start S --end E --step 1`，`--lut`，`--output-dir` |
| `audio-scan` | 扫描 `300–3000Hz` 人声频段与低频风噪，按清晰度排序并可选导试听 MP3 | `--inventory ... --output audio.json [--indices ...] [--extract-mp3-dir ...]` |
| `build` | 根据分镜清单批量渲染单镜预览、主线配乐串烧、备选串烧与离线 HTML 挑选器 | `--manifest manifest.json --output-dir <输出目录> [--lut ...] [--bgm ...]` |

分镜清单 `manifest.json` 的完整字段说明与示例见 [`references/manifest_schema.md`](skills/vlog-clip-picker/references/manifest_schema.md)。

---

## 仓库文件结构

```text
vlog-clip-picker/
├── README.md                                  # 项目说明与使用指南
├── LICENSE                                    # MIT 开源许可
└── skills/
    └── vlog-clip-picker/
        ├── SKILL.md                           # Agent Skill 主规范（触发条件、4 步流程与避坑护栏）
        ├── scripts/
        │   └── vlog_picker.py                 # 零依赖 Python CLI（盘点、抽帧、听声、渲染与 HTML 生成）
        └── references/
            └── manifest_schema.md             # 主线与备选清单 JSON 格式规范
```

## 许可

本项目采用 [MIT License](LICENSE) 开源。
