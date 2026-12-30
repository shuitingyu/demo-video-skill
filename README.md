# Demo Video Skill

独立维护并可打包分发的 `demo-video` Agent Skill，将「Retina 实拍截图 → 概念卡与动效合成 → 本地 Qwen3-TTS 连续配音（F0 音高一致性锁）→ 1.25x 无损倍速封装 → 自包含图文报告 / 妙搭章节导航 / 飞书目录卡片」沉淀为可复用的标准流水线。

## 目录结构

```text
demo-video-skill/
├── README.md
├── dist/demo-video.zip               # 构建产物（ZIP 根目录为 SKILL.md，可直接分发或导入 Skill 平台）
├── tests/                            # 仓库级打包与契约测试
└── skills/demo-video/                # 可独立运行的 Skill 包
    ├── SKILL.md                      # Agent 执行 SOP 与质量门禁
    ├── references/                   # 音色预设、中英读音表、项目声明规范、验收清单
    ├── templates/                    # 最小示例 project.json 与妙搭导航样式
    ├── scripts/                      # 环境检查、截图辅助、配音/渲染/倍速/交付与打包脚本
    └── tests/                        # 核心逻辑单元测试
```

## 快速开始（本机 macOS Apple Silicon）

### 1. 检查或初始化本地运行时

本地运行时统一存放在 `~/.cache/demo-video-runtime/`（避免被系统 `/tmp` 定时清理），包含 Python 3.11 虚拟环境（`mlx-audio`、`av`、`pillow`、`numpy`、`playwright`）、`Qwen3-TTS-12Hz-1.7B-CustomVoice-4bit` 模型与持久化 Chrome CDP 配置目录：

```bash
python3 skills/demo-video/scripts/env_check.py
```

### 2. 安装到本机 Agent Skill 目录

```bash
ln -sfn "$(pwd)/skills/demo-video" "$HOME/.agents/skills/demo-video"
```

安装后，在 Antigravity / Codex / Claude Code 等 Agent 中直接说明「使用 `demo-video` skill 给 XX 模块录制讲解视频并发布到飞书」即可自动触发。

### 3. 本地测试与构建分发 ZIP

测试仅依赖 Python 3.10+ 标准库（渲染与配音运行时再使用 `~/.cache/demo-video-runtime/venv/bin/python`）：

```bash
python3 -m unittest discover -s skills/demo-video/tests -p 'test_*.py'
python3 -m unittest discover -s tests -p 'test_*.py'
python3 skills/demo-video/scripts/build_zip.py --output dist/demo-video.zip
```

ZIP 根目录为 `SKILL.md`，仅包含运行时脚本、参考配置与模板，不含测试、模型权重、浏览器 Cookie 或临时产物。
