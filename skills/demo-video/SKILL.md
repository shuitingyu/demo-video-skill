---
name: demo-video
description: Record and produce high-definition product walkthrough demo videos on macOS using Playwright CDP Retina screenshots, highlight/zoom/cursor animations, concept cards, local offline Qwen3-TTS Serena narration with F0 timbre-consistency locking, 1.25x lossless acceleration, self-contained HTML feature reports, Miaoda chapter-navigation apps, and Feishu Wiki jump widgets.
---

# 产品功能讲解视频录屏与发布（Demo Video）

本 Skill 用于将 Web 产品（含需登录态的生产或测试环境）的真实界面，高质量自动化制作为 **1920×1080 H.264 + 24kHz AAC（默认 1.25x 倍速）讲解视频**，并同步产出：

1. 讲解视频（`.mp4`）、同步字幕（`.srt`）与时间轴（`timeline.json`）；
2. 自包含图文验收报告（`.html`，内嵌压缩截图，支持灯箱放大）；
3. 妙搭（Spark）交互式章节导航页（支持 `#t=<秒数>` 精确跳转）；
4. 飞书文档内嵌目录跳转卡片（`<html5-block>`）与预览视频替换。

所有项目规范与配置文件见 `references/`：
- 音色预设：[voice-presets.json](references/voice-presets.json)
- 中英混读与多音字读音表：[pronunciation.json](references/pronunciation.json)
- 声明式工程文件规范：[project-spec.md](references/project-spec.md)
- 质量门禁与避坑清单：[quality-checklist.md](references/quality-checklist.md)

---

## 运行环境要求

本 Skill 面向团队成员在 **macOS（Apple Silicon）本机** 运行：

- 持久化运行时根目录：`~/.cache/demo-video-runtime/`（**禁止**放在 `/tmp`，避免重启或系统清理丢失模型与登录态）
  - Python 3.11 虚拟环境：`~/.cache/demo-video-runtime/venv/bin/python`（含 `mlx-audio`、`av`、`pillow`、`numpy`、`playwright`）
  - 本地离线 TTS 模型：`~/.cache/demo-video-runtime/qwen3-tts-custom`（`mlx-community/Qwen3-TTS-12Hz-1.7B-CustomVoice-4bit`）
  - 持久化 Chrome CDP 用户目录：`~/.cache/demo-video-runtime/chrome-profile`（默认端口 `127.0.0.1:9229`）
- 连接本地 Chrome CDP 时**必须**设置 `NO_PROXY=127.0.0.1,localhost`，防止本机 HTTP 代理拦截回环请求。
- 非业务代码产物（脚手架、截图、视频、报告、`lark-cli` 拉取资源）优先存放在独立文档或归档目录（如 `docs/` 或用户指定目录），**不得污染业务代码仓库**。

先执行环境自检：

```bash
python3 scripts/env_check.py
```

---

## 标准执行流程（6 步闭环）

### 第 1 步：环境与业务盘点（严守生产只读红线）

1. 明确目标环境（如 `app.example.com` 生产环境或 `staging.example.com` 测试环境）与最新上线能力，**不得照搬历史旧文案或已下线功能**。
2. 录制生产环境时严守只读边界：
   - 仅做只读查询、查看详情、展开面板、草稿起草预览与表单回填演示；
   - **严禁**点击「保存草稿」「发布」「提交需求」「删除」等会污染生产数据的写操作按钮。
3. 规划 4～6 个章节、每章 4～6 个镜头，控制 1.25x 成片时长在 **5～8 分钟** 内。

### 第 2 步：Retina 2x 实拍采集（Playwright CDP）

使用 `scripts/capture_helper.py` 连接本地已登录 Chrome（`127.0.0.1:9229`）：

- 视口固定 `1920×958`、`device_scale_factor=2`（输出 3840×1916 高清图，保证缩放放大 1.75x 仍清晰锐利）；
- 为每张截图同步保存同名 `.json` 元数据（含页面宽高 `m: {iw, ih, off: 0}` 与所有需高亮/点击元素的坐标 `r: {key: [x, y, w, h]}`）；
- **强制防空态校验**：截图前必须等待页面与抽屉内所有加载占位文案（如「正在加载」「Loading」「思考中」「生成中」）完全消失并稳定渲染；若某真实功能在采集时报错，先记录并请用户确认是否绕开或等待修复后再录。

### 第 3 步：编写声明式 `project.json` 并试听校准

初始化工程目录：

```bash
python3 scripts/render_project.py init /path/to/my-demo-project
```

按 [project-spec.md](references/project-spec.md) 填写 `project.json`（标题、概念卡、章节、分镜、高亮/点击键、口播文案、图文报告分组与速查问题）。

**配音与读音关键规则**：
- 默认使用 `serena-sweet-default` 音色预设（`Qwen3-TTS Serena` 甜美温柔自然讲解风格）；
- 必须启用**按章合批连续合成（`continuous`）+ `F0` 音高一致性锁（偏差 ≤ 10%）+ 静音谷切分**，彻底杜绝跨镜头音色跳变；
- 必须显式传入 `max_tokens = int(max_dur * 13) + 60`（12Hz 模型防无限循环兜底）；
- 英文术语与多音字自动走 [pronunciation.json](references/pronunciation.json) 映射（如 `Schema→schema`、`JSON→jason`、`AI→A I`、`API→A P I`、`Policy→policy`、`Common→common`）；
- 编号与连读短语可在单镜 `tts` 字段微调（与字幕 `say` 解耦）：例如字幕写 `编号 001584`，`tts` 写 `编号零零一五八四`；遇多音字（如「助手」偶发读偏）可改写口播用词或在 `tts` 中加自然标点控气口。

先用 `audition` 快速试听关键句或单批，无需等待整片渲染：

```bash
~/.cache/demo-video-runtime/venv/bin/python scripts/render_project.py audition \
  --project /path/to/my-demo-project/project.json \
  --scenes 1,12,15
```

### 第 4 步：全片渲染与 1.25x 无损倍速封装

```bash
~/.cache/demo-video-runtime/venv/bin/python scripts/render_project.py render \
  --project /path/to/my-demo-project/project.json
```

流水线自动执行：
1. 按章合批合成音频并锁定参考 `F0`（缓存按内容哈希命中，修改单句仅重算受影响批次）；
2. 渲染 1920×1080 1.0x MP4（底栏进度条、章节胶囊、平滑字幕、红框发光高亮、平滑缩放、光标点击波纹）；
3. 无损倍速封装（默认 `1.25x`，保留编码视频帧并通过 `atempo` 保持人声音调不变）；
4. 同步输出 `.srt` 字幕、`timeline.json` 与自包含图文报告 `.html`。

### 第 5 步：成片自检与用户确认

按 [quality-checklist.md](references/quality-checklist.md) 逐项抽帧核对（尤其是出处抽屉、统计表格、弹窗按钮与字幕边界），确认无误后交由用户审阅。若用户提出某秒读音或画面微调，仅改对应 `tts`/截图后重跑 `render`（未改动批次秒级复用缓存）。

### 第 6 步：发布妙搭章节导航与更新飞书文档

用户确认成片后，生成并发布分发产物：

```bash
python3 scripts/render_project.py deliverables \
  --project /path/to/my-demo-project/project.json \
  --video-src "/spark/app/<app_id>/runtime/api/v1/storage/object/<bucket>/<object>.mp4" \
  --runtime-url "https://<tenant>-<app_id>-<ver>.aiforce.run/app/<app_id>/"
```

- **妙搭深链注意**：飞书 `/page/<meta_token>` 分享页在 OAuth 跳转后会剥离 query/hash 参数，**所有按秒跳转锚点（`#t=<sec>`）必须指向妙搭运行时域名（`*.aiforce.run/app/<app_id>/#t=<sec>`）**。
- 使用 `lark-apps` 上传新 MP4 至妙搭对象存储、更新 `index.html`/`app.js`/`style.css` 并推送发布，确认发布单状态为 `finished`；
- 使用 `lark-doc` 替换飞书文档中的 `<figure view-type="Preview">` 视频与 `<html5-block>` 导航卡片（操作 `lark-cli docs +fetch` 时先切到 `/tmp` 或文档归档目录，避免污染代码仓库）；
- 最后在真实浏览器打开 `runtime_url#t=<章节秒数>` 验证自动定位与播放正常。
