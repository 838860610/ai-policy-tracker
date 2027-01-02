# AI 用户政策追踪器

> 主流 AI 产品是否使用用户数据进行模型训练 — 一个纯前端的 AI 产品隐私政策对比追踪工具。

[![数据校验](https://github.com/838860610/ai-policy-tracker/actions/workflows/ci.yml/badge.svg)](https://github.com/838860610/ai-policy-tracker/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/downloads/)

[English](README.en.md) | 简体中文

## 功能特性

- **对比表格**：一目了然地查看 79 款主流 AI 产品（国内 50 + 海外 29）的数据使用政策
- **ToC/ToB 对比**：首页同时展示个人版和企业版，详情页可在两个版本间切换
- **风险等级标注**：绿色（低风险）、黄色（中风险）、红色（高风险）直观标注，支持按风险筛选
- **搜索**：支持按产品名称或公司搜索
- **详情页面**：每个产品提供详细的政策分析、关键条款摘录；有历史记录时展示政策时间线
- **更新监控**：Python 脚本自动检测政策页面变化（正文归一化哈希 + 条件请求，避免动态内容误报），检测结果直接展示在首页
- **抓取健康可见**：把"政策是否变化"和"这一轮抓取是否可信"分开记录，抓取降级的目标会在首页列出原因、连续轮次和建议动作，不会伪装成"未变化"
- **本地核实流程**：检测到政策变更后，由本地 `policy-change-verify` skill 提取新旧快照 diff、判断变更是实质性条款变化还是噪声，并起草对 `site/data/policies/{id}.json` 的修改供人工确认（CI 不再自动分析或建 Issue）
- **可访问性**：表格行支持键盘导航（Tab + Enter）
- **纯前端**：无需后端、无需构建工具，开箱即用

## 快速开始

### 本地运行

```bash
# 克隆项目
git clone https://github.com/838860610/ai-policy-tracker.git
cd ai-policy-tracker

# 一键启动：自动创建 .venv 虚拟环境、安装依赖、打开浏览器
./start.sh

# 或指定端口
./start.sh 9000
```

> 手动方式：`python3 -m http.server 8080 --directory site` 后访问 `http://localhost:8080`（静态页面本身不依赖 Python 包；`--directory site` 是因为站点文件都在 `site/` 下）。
> 注意：直接双击 index.html 无法使用——浏览器禁止 file:// 协议下的 fetch 请求，数据加载不出来，必须通过 HTTP 服务访问。

### 部署站点

站点文件统一集中在 `site/`，目前有两个线上入口：

| 平台 | 地址 | 部署方式 |
| --- | --- | --- |
| GitHub Pages | <https://838860610.github.io/ai-policy-tracker/> | GitHub Actions 部署 `site/` |
| 阿里云 ESA Pages | <https://aipolicy.solocraft.top/> | 导入同一 GitHub 仓库，直接静态托管 `site/` |

#### GitHub Pages

1. **一次性设置**：仓库 **Settings → Pages → Build and deployment → Source 选 "GitHub Actions"**
2. `.github/workflows/deploy.yml` 在「数据校验」或「政策更新监控」工作流跑完后自动重新部署（也可在 Actions 页手动触发）

> **为什么不用 "Deploy from a branch"**：Pages 的分支发布只认 `/(root)` 和 `/docs` 两个目录，指定不了 `site/`。要用自定义目录就必须走 Actions 部署，代价是多一个部署工作流 + 一次性切换设置。
>
> **为什么用 `workflow_run` 而不是 `push` 触发**：CI/监控用 `GITHUB_TOKEN` 提交的 commit 不会再触发 `push` 事件，那样自动生成的 `bundle.json`、`update_status.json` 就发布不出去；`workflow_run` 在上游工作流结束后触发，人和 bot 的提交都能覆盖到。

#### 阿里云 ESA Pages

ESA Pages 直接导入本仓库，生产分支选择 `main`，无需 Node 依赖或构建步骤：

| 配置项 | 值 |
| --- | --- |
| 根目录 | `/` |
| 静态资源目录 | `site`（或 `./site`，不要写成 `.site`） |
| 安装命令 | 留空 |
| 构建命令 | 留空 |
| 函数文件路径 | 留空 |

ESA Pages 会直接发布仓库中已提交的 `site/` 目录，因此推送 main 后会自动更新。OG 图片不会在 ESA 构建时重新生成；如需更新，先本地运行 `.venv/bin/python scripts/gen_og_image.py` 并提交 `site/generated/og-card.png`。

> **隐私边界**：静态资源目录必须指向 `site/`，不要使用仓库根目录 `/`，否则会把 `docs/`、`scripts/`、`tests/`、`.github/` 等内部工程文件一起公开。

页面内资源与数据全部为相对路径引用，项目页子路径下可正常工作。

### 目录结构

```
ai-policy-tracker/
├── site/                   # 站点根目录——部署时发布的正是这个目录
│   │                       #   （site/index.html → /，site/robots.txt → /robots.txt）
│   ├── index.html          # 首页 - 对比表格
│   ├── detail.html         # 产品详情页
│   ├── 404.html            # 静态站点 404 页面
│   ├── robots.txt
│   ├── sitemap.xml
│   ├── .nojekyll           # 禁止 Jekyll 处理，原样发布
│   ├── css/
│   │   └── style.css       # 样式文件
│   ├── js/
│   │   ├── common.js       # 首页/详情页共享工具
│   │   ├── app.js          # 首页逻辑
│   │   └── detail.js       # 详情页逻辑
│   ├── data/               # 人工维护的源数据（改数据只动这里）
│   │   ├── products.json   # 产品 ID 索引（定义列表顺序）
│   │   └── policies/       # 各产品全部数据（唯一数据源）
│   │       ├── chatgpt.json
│   │       ├── claude.json
│   │       └── ...
│   ├── generated/          # 全部自动生成物，一律不手工编辑
│   │   ├── bundle.json     # 合并数据包（gen_data_bundle.py，首页加速，CI 提交）
│   │   ├── update_status.json # 监控状态（check_updates.py，首页读取展示）
│   │   ├── pending_verification.json # 待核实队列（changed 目标的跨轮交接物；详情页读取）
│   │   ├── monitor_health.json # 抓取健康队列（degraded/no_baseline/blocked 目标）
│   │   ├── snapshots/      # 政策正文快照（入库，作为跨环境核实的持久历史）
│   │   ├── api/v1/         # 只读政策数据 API（gen_api.py）
│   │   └── og-card.png     # Open Graph 分享卡片（gen_og_image.py）
│   ├── feed.xml            # Atom 订阅源（gen_feed.py，timeline + 待核实队列）
│   └── docs/               # 对外发布文档（methodology / update-monitoring / data-pipeline）
│       │                   #   注意：站点与 sitemap 直接引用这些页面，必须入库
│       └── internal/       # 内部工作底稿（核实报告、优化清单，.gitignore 忽略）
├── scripts/
│   ├── check_updates.py    # 政策更新监控脚本（检测 + 快照入库 + 写待核实队列）
│   ├── validate_data.py    # 数据校验脚本
│   ├── gen_readme_table.py # README 汇总表生成脚本
│   ├── gen_data_bundle.py  # 数据合并包生成脚本（首页加速）
│   ├── gen_docs.py         # Markdown 文档页生成脚本
│   ├── gen_product_pages.py # 产品详情页与 sitemap 生成脚本
│   ├── gen_feed.py         # Atom 订阅源生成脚本
│   ├── gen_api.py          # 只读数据 API 生成脚本
│   ├── notify_webhook.py   # 监控变更通知脚本
│   ├── gen_og_image.py     # 社交分享卡片生成脚本
│   ├── extract_clauses.py  # 条款提取工具
│   ├── requirements.txt    # Python 基础依赖（放 scripts/ 避免 ESA 误判为 Python 应用）
│   └── requirements-browser.txt  # 可选浏览器抓取依赖
├── skills/                 # 本地政策变更核实 skill
├── tests/                  # 回归测试（unittest，无第三方依赖）
├── .github/
│   ├── workflows/          # CI/CD 工作流
│   └── ISSUE_TEMPLATE/     # Issue 模板
├── start.sh                # 一键启动（venv + 依赖 + 本地服务）
├── README.md
├── CONTRIBUTING.md         # 贡献指南
├── CODE_OF_CONDUCT.md      # 行为准则
├── SECURITY.md             # 安全政策
├── CHANGELOG.md            # 变更日志
└── LICENSE
```

> **数据模型**：`site/data/policies/{id}.json` 是每个产品唯一的数据源（含名称、公司、版本政策、`training_status`、补充 `sources[]`、时间线等全部字段），`site/data/products.json` 只维护产品 ID 的排列顺序。修改产品数据只需要改一个文件。
>
> **源数据 vs 生成物**：`site/data/` 下只有人工维护的源数据；`site/generated/` 下全部由脚本产出（`bundle.json`、`update_status.json`、`pending_verification.json`、`monitor_health.json`、`snapshots/`、`og-card.png`），**不要手工编辑**，改了也会被下次 CI 覆盖（其中 `snapshots/` 为监控历史、`pending_verification.json` 为待核实队列、`monitor_health.json` 为抓取健康队列）。

## 对比汇总表

<!-- TABLE:START -->
**风险分布**（按个人版条款，共 79 款）：🔴 高风险 23 款 · 🟡 中风险 33 款 · 🟢 低风险 0 款 · 未评定 23 款

国内平台（50 款产品，按厂商拼音排序）：

| 产品 | 厂商 | 个人版训练 | 退出机制 | 企业版训练 | 风险等级 |
|------|------|-----------|---------|-----------|---------|
| 纳米 AI（360） | 360 | ⚠️ 疑似是 | 未明示退出机制 | — | 🔴 高 |
| 360 智脑 | 360 | ⚠️ 疑似是 | 未明示退出机制 | ✅ 是（可退出） | 🔴 高 |
| 阿里云百炼（Model Studio） | 阿里云 | — | — | ❌ 否 | — |
| Qoder CN（AI 编程智能体，原通义灵码） | 阿里巴巴（通义云启运营） | ⚠️ 疑似是 | 撤回同意 | ⚠️ 疑似是 | 🟡 中 |
| 千问办公（QwenWork） | 阿里巴巴 | — | — | — | — |
| 千问 App（原通义千问） | 阿里云 | ✅ 是（可退出） | ⚠️ 需邮件申请 | — | 🟡 中 |
| 百川智能（Baichuan AI） | 百川智能 | ✅ 是（可退出） | 未明示退出机制 | — | 🔴 高 |
| 文心快码（Baidu Comate） | 百度 | ❌ 否 | 撤回同意 / 企业管理关闭 | ❌ 否 | 🟡 中 |
| 百度智能云千帆 | 百度 | — | — | ❌ 否 | — |
| 文心（原文心一言/文小言） | 百度 | ❓ 未明确 | 未明示退出机制 | — | 🟡 中 |
| 华为云码道 CodeArts 代码智能体 | 华为云（华为技术有限公司） | ✅ 是（可退出） | ✅ 支持 | ❌ 否 | 🟡 中 |
| 小艺（华为 HarmonyOS） | 华为 | ✅ 是（可退出） | 未明示退出机制 | — | 🔴 高 |
| Step Code（阶跃星辰） | 阶跃星辰 | ✅ 是（可退出） | ✅ 支持 | ⚠️ 疑似是 | 🟡 中 |
| 阶跃开放平台 | 阶跃星辰 | — | — | ⚠️ 疑似是 | — |
| 阶跃 AI（原跃问） | 阶跃星辰 | ✅ 是（可退出） | ✅ 支持 | — | 🟡 中 |
| 讯飞开放平台（星火大模型 API） | 科大讯飞 | — | — | ✅ 是 | — |
| 讯飞星火 | 科大讯飞 | ✅ 是（可退出） | ⚠️ 需邮件申请 | — | 🟡 中 |
| 讯飞智作 | 科大讯飞 | ✅ 是（可退出） | 未明示退出机制 | — | 🔴 高 |
| 可灵AI | 快手 | ✅ 是（可退出） | ⚠️ 需邮件申请 | — | 🟡 中 |
| 可灵 AI 开放平台 | 快手 | — | — | ❌ 否 | — |
| Mureka（昆仑万维音乐） | 昆仑万维 | ❓ 未明确 | ⚠️ 需邮件申请 | — | 🟡 中 |
| SkyProduction（昆仑万维） | 昆仑万维 | ✅ 是（可退出） | ⚠️ 需邮件申请 | — | 🔴 高 |
| 天工（昆仑万维） | 昆仑万维 | ✅ 是（可退出） | 未明示独立退出开关 | — | 🟡 中 |
| 零一万物（01.AI） | 零一万物 | — | — | — | — |
| MiniMax（海螺 AI / 开放平台） | MiniMax（上海稀宇极智科技） | ✅ 是（可退出） | 联系撤回 | ✅ 是（可退出） | 🔴 高 |
| 商汤日日新（SenseNova） | 商汤科技 | ❓ 未明确 | 未明示 | — | 🟡 中 |
| DeepSeek | 深度求索 | ✅ 是（可退出） | ✅ 支持 | ✅ 是（可退出） | 🟡 中 |
| CodeBuddy（AI 编程助手） | 腾讯（腾讯云） | ✅ 是（可退出） | ✅ 支持 | ✅ 是（可退出） | 🔴 高 |
| ima（腾讯 AI 知识管家） | 腾讯 | ❌ 否 | 无需退出（知识库数据不用于训练） | — | 🟡 中 |
| 腾讯元宝 | 腾讯 | ✅ 是（可退出） | ✅ 支持 | — | 🟡 中 |
| WorkBuddy（AI 办公智能体） | 腾讯（腾讯云运营） | ✅ 是（可退出） | ✅ 支持 | ✅ 是（可退出） | 🟡 中 |
| 腾讯元器 | 腾讯 | ❓ 未明确 | 未明示 | ❓ 未明确 | 🟡 中 |
| Kimi | 月之暗面 | ✅ 是（可退出） | ⚠️ 需邮件申请 | ✅ 是 | 🔴 高 |
| AMiner（科研 AI 助手） | 智谱AI | ✅ 是（可退出） | 未明示退出机制 | — | 🔴 高 |
| AutoClaw（智谱本地智能体，澳龙） | 智谱AI | ❓ 未明确 | 未明示（不能将团队服务专章视为个人版无需退出承诺） | — | 🟡 中 |
| AutoGLM（智谱） | 智谱AI | ❌ 默认否 | 设置开关（初始化时选择）+ 联系撤回 | — | 🟡 中 |
| 智谱开放平台（bigmodel.cn） | 智谱AI | — | — | ✅ 是 | — |
| GLM Coding Plan（智谱） | 智谱AI | ✅ 是 | 无（匿名化使用不依赖授权同意） | ❌ 否 | 🔴 高 |
| ZCode（智谱 AI 编程） | 智谱AI | ❌ 默认否 | ✅ 支持 | — | 🟡 中 |
| 智谱清言 | 智谱AI | ✅ 是（可退出） | ✅ 支持 | — | 🟡 中 |
| TRAE 轻量版（原扣子 / Coze） | 字节跳动 | ✅ 是（可退出） | ✅ 支持 | ✅ 是（可退出） | 🟡 中 |
| 豆包 | 字节跳动 | ✅ 是（可退出） | ✅ 支持 | ❓ 未明确 | 🟡 中 |
| 豆包大模型 API（火山方舟） | 火山引擎（字节跳动） | — | — | ❌ 否 | — |
| 即梦 AI（Dreamina） | 字节跳动（脸萌科技） | ✅ 是（可退出） | 联系关闭（仅限模型优化用途） | ✅ 是（可退出） | 🔴 高 |
| Trae（AI IDE） | 字节跳动 | ✅ 是 | 指引路径 | ❌ 否 | 🟡 中 |
| 商汤小浣熊 RaccoonWork（代码小浣熊 / 办公小浣熊） | 上海禹幻科技有限公司（商汤科技关联） | ❌ 默认否 | — | — | 🟡 中 |
| MiniMax Code 企业版 | 上海稀宇科技有限公司（MiniMax） | — | — | ⚠️ 疑似是 | — |
| 百度词元所（Cysuo / Token Exchange） | 北京百度网讯科技有限公司（百度智能云） | — | — | ⚠️ 疑似是 | — |
| 硅基流动 SiliconFlow | 北京硅基流动科技股份有限公司 | — | — | ❌ 否 | — |
| 网易 CodeWave（SDD） | 杭州网易智企科技有限公司 | — | — | ❓ 未明确 | — |

海外平台（29 款产品，按厂商排序）：

| 产品 | 厂商 | 个人版训练 | 退出机制 | 企业版训练 | 风险等级 |
|------|------|-----------|---------|-----------|---------|
| Amazon Bedrock / Nova / Ergo（AWS） | Amazon Web Services, Inc. | — | — | ❓ 未明确 | — |
| Kiro（AWS） | Amazon Web Services, Inc. | — | — | ❓ 未明确 | — |
| OpenCode | Anomaly（OpenCode） | ❌ 否 | — | — | 🟡 中 |
| Claude | Anthropic | ✅ 是（可退出） | ✅ 支持 | ❌ 否 | 🔴 高 |
| Cursor | Anysphere, Inc. | ❌ 否 | — | — | 🟡 中 |
| Devin（Cognition） | Cognition AI, Inc. | ✅ 是（可退出） | ✅ 支持 | ❌ 否 | 🔴 高 |
| Windsurf（Cognition） | Cognition AI, Inc. | ✅ 是（可退出） | ✅ 支持 | — | 🔴 高 |
| Cohere（Command / North） | Cohere Inc. | — | — | ⚠️ 疑似是 | — |
| Cohere North Code | Cohere Inc.（加拿大） | — | — | ⚠️ 疑似是 | — |
| Fireworks AI | Fireworks.ai, Inc. | — | — | ❌ 否 | — |
| Gate.AI | Gate（巴拿马） | — | — | ❌ 否 | — |
| GitHub Copilot | GitHub, Inc.（Microsoft） | ✅ 是（可退出） | ✅ 支持 | ❌ 否 | 🔴 高 |
| Google Antigravity | Google LLC | ✅ 是（可退出） | ✅ 支持 | ❌ 否 | 🔴 高 |
| Gemini | Google | ✅ 是（可退出） | 设置开关（对话训练、音频/Live 改进分设） | ❌ 否 | 🟡 中 |
| JetBrains Junie | JetBrains s.r.o. | ❌ 默认否 | 无需退出（明确同意才可开启） | — | 🟡 中 |
| Meta AI / Meta Model API（Muse） | Meta Platforms, Inc. | ✅ 是（可退出） | 未明示退出机制 | ✅ 是 | 🔴 高 |
| Microsoft Copilot（个人版 / Microsoft 365 Copilot） | Microsoft Corporation | ✅ 是（可退出） | ✅ 支持 | ❌ 否 | 🟡 中 |
| Mistral AI（Le Chat / Vibe / La Plateforme） | Mistral AI | ✅ 是（可退出） | ✅ 支持 | ❌ 否 | 🟡 中 |
| ChatGPT | OpenAI | ✅ 是（可退出） | ✅ 支持 | ❌ 否 | 🔴 高 |
| OpenRouter | OpenRouter, Inc. | — | — | ✅ 是（可退出） | — |
| Perplexity（含 Perplexity for Engineering） | Perplexity AI, Inc. | ✅ 是（可退出） | 未明示退出机制 | — | 🔴 高 |
| Perplexity for Engineering | Perplexity AI, Inc. | ✅ 是（可退出） | 未明示退出机制 | — | 🔴 高 |
| Replicate | Replicate, LLC | — | — | ⚠️ 疑似是 | — |
| Replit（Agent / App Builder） | Replit, Inc. | ⚠️ 疑似是 | 未明示退出机制 | — | 🔴 高 |
| Sakana Code（Sakana AI） | Sakana AI K.K. | ✅ 是（可退出） | ✅ 支持 | — | 🔴 高 |
| Grok 5 Beta API | SpaceX Super Intelligence LLC（原 xAI） | — | — | ❓ 未明确 | — |
| Grok（xAI / SpaceX Super Intelligence） | SpaceX Super Intelligence LLC（原 xAI） | ✅ 是（可退出） | ✅ 支持 | — | 🟡 中 |
| Together AI | Together Computer, Inc. | — | — | ❌ 否 | — |
| Z.ai（智谱全球 AI 助手） | 智谱AI | ✅ 是（可退出） | ✅ 支持 | ❌ 否 | 🟡 中 |
<!-- TABLE:END -->

> 训练列语义：明确使用/明确不使用、默认退出式、默认加入式、未知和间接推断分别展示；“疑似”表示结论来自优化/服务条款推断，不是逐字训练条款。
>
> 上表及风险分布由 `scripts/gen_readme_table.py` 从数据自动生成，请勿手改。详细信息请访问[在线对比表格](https://838860610.github.io/ai-policy-tracker/)或各产品详情页。

## 数据来源

数据主要来源于各 AI 产品官方发布的隐私政策、服务条款和使用条件，逐条注明条款出处与核实日期；产品状态等非政策事实可能补充引用媒体来源，并会单独标注。

## 更新监控

项目内置自动化的政策更新监控，定时检测政策页面变化，但**只负责"发现变化 + 留档"**，不判断、不改数据；判断与改数据都在本地由 `policy-change-verify` skill 完成。监控目标来自各产品的 `policy_url`、版本 `policy_link` 以及可选的 `sources[]` 来源注册表。每个非跳过目标都必须有可验证的本地基线；没有基线、URL 变化或哈希方案变化时不会接受 304。所有 Python 脚本统一使用项目虚拟环境 `.venv` 运行：

```bash
# 方式一：用 start.sh 一键准备（创建 .venv 并安装依赖，已就绪则秒过）
./start.sh

# 方式二：手动创建虚拟环境
python3 -m venv .venv
.venv/bin/pip install -r scripts/requirements.txt

# 需要抓取 Cloudflare/反爬页面时安装浏览器依赖
.venv/bin/pip install -r scripts/requirements-browser.txt
.venv/bin/playwright install chromium

# 运行监控脚本（每周一由 CI 自动跑；也可本地手动）
.venv/bin/python scripts/check_updates.py
# 未安装浏览器依赖时可显式跳过 browser 目标（混合产品的 requests 目标仍检查）
.venv/bin/python scripts/check_updates.py --no-browser
# 只重试某几个产品/目标（其余沿用上次状态，不重跑全量）
.venv/bin/python scripts/check_updates.py --only gemini:main
.venv/bin/python scripts/check_updates.py --products minimax
# 本地专属监控（备用机制）：跑 monitor_scope=local 的目标，自动 commit 不 push
# 当前有 1 个 local 目标（codewave:main），其余目标在 CI 监控
./scripts/local_monitor.sh
```

脚本对 HTML、Markdown、纯文本和 PDF 政策正文进行结构化提取、归一化并计算哈希，同时使用 ETag/If-Modified-Since 条件请求。检测结果写入 `site/generated/update_status.json`，首页会分别展示已确认变更、检查失败、正文可疑和未监控产品；监控运行时间与人工核实日期分开显示。

正文快照留档到 `site/generated/snapshots/`（`latest.txt` 为当前内容，`prev.txt` 为首次变更前基线，日期文件为历史存档）并入库作为跨环境共享的持久历史。本轮检测为 `changed` 且 `health=ok` 的目标会写入 `site/generated/pending_verification.json`；在人工 `--resolve` 前，后续 304 不会清除页面告警。首页只读聚合状态，不读 pending 队列；详情页额外读取 `policies/{id}.json`、pending 队列与健康队列（缺失时从状态兜底），展示政策正文、待核实 diff 与抓取异常。

### 抓取健康与"政策变化"分开记录

监控结果里每个目标有两套正交状态：

- `status`：政策正文相对基线**变没变**（`ok` / `changed` / `failed` / `suspicious` / `skipped`）；
- `health`：这一轮**抓到的正文能不能信**（`ok` / `initialized` / `rebaselined` / `degraded` / `no_baseline` / `blocked`）。

正文过短（默认 < 500 字符）或抓取失败时脚本**不会覆盖已有基线**，只把 `health` 标成降级/无基线/被拦截。这类目标进入独立队列 `site/generated/monitor_health.json`（记录失败原因、连续不健康轮次与建议动作，恢复后自动消失），首页 banner 下方可展开"抓取降级明细"。单个目标的 `changed` 只与 `health=ok` 同现；`rebaselined` 只与 `ok`（哈希方案升级）或 `suspicious`（缺基线后完整抓取重建）同现，不存在 `changed + rebaselined`。同一产品的不同目标可同时需要内容核实与抓取修复。

站点若在 GitHub runner 上**根本连不上**（连接层失败，而非 JS 挑战），可用 `monitor_scope: "local"` 标记，改由 `./scripts/local_monitor.sh` 在本地跑并以本地结果为准；CI 用 `--scope ci` 跳过它们，但会**沿用上次目标状态**（含快照引用与 `last_checked`），仅加 `skipped_this_run`。本地 `--scope local` 反过来沿用所有非 local 目标，不把 CI 已检查目标重新标为本轮未检查；本地轮次只更新 `meta.last_local_run`，保留 `meta.last_run` 作为最近完整 CI 时间。两个方向都不会清空状态或 pending，健康连续轮次与 `last_seen` 不虚增，也不会把覆盖率写缩水或误删快照。页面把 local 目标的 CI 跳过显示为“由本地监控负责”，不再计作监控异常。

**当前在用 1 个 local 目标**：`codewave:main`（网易 CodeWave 隐私政策页在 GitHub runner 上 TLS/连接层被拒，改由本地 Playwright 渲染并跑 `./scripts/local_monitor.sh`）；其余 109 个目标在 CI 监控（75 款产品；另 4 款 `stepcode`、`grok-5-beta-api`、`cohere-north-code`、`perplexity-for-engineering` 为无独立政策的占位条目，标记 `monitor: false`）。原 `trae:main`（个人版隐私政策）曾因入口 `www.trae.cn/privacy-policy` 对美国 runner 出口 IP 返回 403 而标为 local；实测该 403 来自字节自有 CDN（无 `cf-ray`、非 Cloudflare 挑战页），但该 URL 会 302 重定向到 `https://docs.trae.cn/ide_privacy-policy`，后者在 runner 上 `requests` 即可正常抓取完整正文。2026-12-02 已换源至新 URL 并取消 local 标记，回归 CI——**遇连接层失败时，先排查能否换到静态可读的等价入口，再考虑 local**。`monitor_scope: local` 作为备用机制保留。

抓取方式支持按目标配置：`targets.main` / `versions.*` / `sources[]` 条目可单独设置 `fetch_method`（`requests` / `browser`）、`content_selector`、`wait_for_selector`、`min_body_chars`、`monitor_scope`，不需要为一个站点把整产品都切成浏览器抓取。默认使用 `requests`，仅配置为 `browser` 的目标启用 Playwright，不会自动兜底，也不承诺零漏报。`--no-browser` 混合产品只检查 requests 目标，被跳过的 browser 目标沿用旧状态；整产品全 browser 时也沿用旧目标状态，只有从未检查过时才产品级 `skipped`。`--products` / `--only` 局部重试合并旧状态、标记未检查目标且不清理孤儿快照，不等于完成全量监控。处置流程：

```bash
# 1. 确认是网络抖动还是抓取方式问题（长超时单目标重试）
.venv/bin/python scripts/check_updates.py --only <pid>:<key> --timeout 60
# 2. 在 policies/{id}.json 里给该目标配 content_selector / fetch_method=browser
# 3. 重试验证：health 回到 ok/initialized，健康队列对应条目消失
.venv/bin/python scripts/check_updates.py --only <pid>:<key>
```


### 本地核实流程（替代原"AI 自动分析 + 建 Issue"）

检测到变更后，**不在 CI 内自动分析**，而是由维护者在本地调用 `policy-change-verify` skill：

```bash
# 列出待核实队列 + 所有被标记目标（优先看队列）
.venv/bin/python skills/policy-change-verify/scripts/policy_verify.py --list
# 查看某产品某个目标的旧→新 diff 与当前政策数据
.venv/bin/python skills/policy-change-verify/scripts/policy_verify.py <product_id> [main|toc|tob|source_*]
```

skill 提取新旧快照 diff、判断是实质性条款变化还是噪声，并起草对 `site/data/policies/{id}.json` 的字段 + timeline 修改，必须等人工确认才写入。核实并更新数据后，用 `--resolve <product_id> [target]` 同时清除待核实队列项和页面告警。

其他校验与维护脚本：

```bash
.venv/bin/python scripts/validate_data.py    # 校验数据结构完整性（提交前运行）
.venv/bin/python scripts/gen_readme_table.py --check
.venv/bin/python scripts/gen_docs.py --check
.venv/bin/python scripts/gen_product_pages.py --check
.venv/bin/python scripts/gen_feed.py --check
.venv/bin/python scripts/gen_api.py --check
.venv/bin/python -m unittest discover -s tests -v  # 全量回归测试
```

仓库内置 GitHub Actions 工作流：

- `.github/workflows/monitor.yml`——每周一北京时间 09:00 自动运行 `check_updates.py`：检测变化 → 生成 `feed.xml` → 可选 webhook 通知（未配置静默跳过、失败不阻断）→ rebase 后提交 `update_status.json` + `monitor_health.json` + 快照 + 待核实队列 + feed。**不含** AI 分析 / 建 Issue 步骤；检查失败会以非零状态结束 job，但已提交结果仍会部署
- `.github/workflows/ci.yml`——PR、主分支推送或手动触发时运行全量回归测试、数据校验及 README / 文档 / 产品页 / feed / API 五项一致性检查；main 推送全绿后先同步最新 main，再生成 `bundle.json`、文档页、产品页 / sitemap、feed 与 API 并复验，按差异提交（OG 图片由部署阶段生成）
- `.github/workflows/deploy.yml`——在上述工作流跑完后把 `site/` 目录部署到 GitHub Pages（也可手动触发）
- 阿里云 ESA Pages——导入同一仓库，生产分支 `main`，根目录 `/`，静态资源目录 `site`，安装与构建命令留空；访问地址 <https://aipolicy.solocraft.top/>
- 依赖目前不做自动 PR 更新；升级依赖时需人工运行校验并审阅变更

## 更新日志

完整变更记录见 [CHANGELOG.md](CHANGELOG.md)，以下为最近版本摘要：

### v1.3.0 (2026-09-18)

- **修复线上死链**：`docs/` 曾被 `.gitignore` 整体忽略，首页方法论与 sitemap 中的 `docs/*.html` 线上 404；现拆分为发布页面（入库）+ `site/docs/internal/`（忽略）
- **社区文档**：新增 `CODE_OF_CONDUCT.md`（行为准则）、`SECURITY.md`（安全政策）、`CHANGELOG.md`（变更日志）
- **回归测试**：新增 `tests/test_scripts.py`（数据完整性、汇总表生成、发布文档链接有效性），CI 已接入
- **工程**：CI 拆分为只读校验 job 与 main 发布 job（最小权限）、工作流并发控制、贡献指南英文快速上手

## 贡献指南

欢迎贡献政策更新和新产品数据！请阅读 [贡献指南](CONTRIBUTING.md) 了解如何参与。提交 PR 前请运行 `.venv/bin/python scripts/validate_data.py`、README / 文档 / 产品页 / feed / API 五项生成器 `--check` 与 `.venv/bin/python -m unittest discover -s tests`。

参与本项目即表示你同意遵守 [行为准则](CODE_OF_CONDUCT.md)；如发现安全相关问题，请按 [安全政策](SECURITY.md) 私密报告。完整版本历史见 [CHANGELOG.md](CHANGELOG.md)。

## 许可证

[MIT License](LICENSE) © 2025-2026

## 免责声明

本项目数据仅供参考，不构成法律建议。各产品政策可能随时变更，请以官方最新政策为准。在做出重要决策前，请咨询专业法律人士。

数据核实日期见各产品详情页的"最后核实"字段。建议定期运行监控脚本检查政策更新。
