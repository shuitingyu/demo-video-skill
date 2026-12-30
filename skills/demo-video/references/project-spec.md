# 声明式工程规范（`project.json`）

每个录屏项目目录只需包含 `project.json` 与 `shots/` 目录（每张截图由 `<name>.png` 和 `<name>.json` 组成）。

## 目录约定

```text
my-demo-project/
├── project.json
├── shots/
│   ├── 01_entry.png
│   ├── 01_entry.json
│   └── ...
└── out/                      # 渲染与缓存自动生成（含 audio_batches/、1x 中间片）
```

## `shots/<name>.json` 格式

```json
{
  "m": { "iw": 1920, "ih": 958, "off": 0 },
  "r": {
    "trigger_btn": [1820, 880, 64, 64],
    "drawer_panel": [1440, 56, 460, 880]
  }
}
```

- `m.iw`、`m.ih`：截图逻辑视口宽高（CSS 像素）；
- `m.off`：顶部裁切偏移（Playwright 整视口截图为 `0`）；
- `r.<key>`：页面关键区域 `[x, y, width, height]`（CSS 像素），供镜头 `view`、`hl`（红框高亮）和 `click`（鼠标点击波纹）引用。

## `project.json` 顶层字段

| 字段 | 必填 | 说明 |
| --- | --- | --- |
| `title` | 是 | 视频与交付页主标题 |
| `subtitle` | 是 | 副标题（用于片头卡与导航页） |
| `output_basename` | 是 | 输出文件名前缀（生成 `<name>.mp4`、`<name>.srt`、`<name>-时间轴.json`、`<name>-功能展示报告.html`） |
| `environment` | 否 | 录制环境标识（如 `app.example.com`） |
| `brand_color` | 否 | 品牌主色 hex（默认 `#6864FF`） |
| `voice_preset` | 否 | 音色预设名（默认 `serena-sweet-default`） |
| `speed` | 否 | 最终倍速（默认 `1.25`） |
| `pronunciation_overrides` | 否 | 项目级额外读音替换列表 `[["old", "new"], ...]` |
| `cards` | 是 | 声明式概念卡配置（`title`、`overview`、`chapter`、`closing`） |
| `chapters` | 是 | 章节与分镜数组 |
| `report_sections` | 否 | 自包含图文报告的分组配置 |
| `role_paths` | 否 | 妙搭导航页「按角色快速看」推荐路径 |
| `lookup_questions` | 否 | 妙搭与飞书卡片「按问题速查」列表（可按 `scene_index` 或 `shot` 自动计算秒数） |

## 分镜（`scene`）字段

| 字段 | 必填 | 说明 |
| --- | --- | --- |
| `kind` | 是 | `"card"` 或 `"shot"` |
| `src` | 是 | 卡片键名（`cards` 中定义）或截图名（不含 `.png`） |
| `say` | 是 | 字幕展示文案（也作为默认口播文案） |
| `tts` | 否 | 独立口播文案（用于多音字、数字连读、气口微调，不影响字幕） |
| `cap` | 否 | 覆盖字幕文本（可选） |
| `step` | 否 | 概念卡高亮步骤（`0` 全亮，`1..N` 高亮第 `i` 项） |
| `view` | 否 | `"full"`、单个 rect 键名、rect 键名数组、或 `[x,y,w,h]` |
| `hl` | 否 | 红框高亮的 rect 键名数组或坐标数组 |
| `click` | 否 | 触发鼠标移入与点击波纹的 rect 键名或坐标 |
| `zoom` | 否 | 最大缩放倍数（默认 `1.75`） |
| `hold` | 否 | 镜头尾部额外停留秒数（默认 `0.0`） |
| `op` | 否 | 镜头操作摘要（写入 `timeline.json`） |
