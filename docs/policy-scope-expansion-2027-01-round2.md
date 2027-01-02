# 政策追踪范围变更包 · 现有条目变更点（2027-01-02）

> 已落库：`site/data/policies/` 新增 4 条单列条目（1 正式监控 + 3 `monitor=false` 占位），回填 2 个现有条目；`products.json` 75 → 79。
> 本轮仅处理原「6 条现有条目变更点」，其他新平台调研条目均不处理。拆分口径见 `CONTRIBUTING.md`「2. 拆分口径」与 `AGENTS.md` §6。

## 0. 处理摘要

- **4 条单列新增**（原 6 条变更点中的产品线发布，按独立产品口径单列展示）：`minimax-code`（正式监控）、`grok-5-beta-api` / `cohere-north-code` / `perplexity-for-engineering`（`monitor=false` 占位，沿用已有条款，前端显示「↪ 无独立政策」）。
- **2 条现有条目回填**：`jetbrains-junie`（Air Platform ToS v3.1 取代 v2.1，协议版本替换）、`antigravity`（附加条款第 6 条官方文本与日期核验回填）。
- 已重新生成 `bundle.json`、79 个产品静态页与 sitemap、feed.xml、api/v1、README 汇总表；全量回归测试与六项生成器 `--check` 通过。

## 1. 4 条单列新增（按平台类型）

### 1.1 模型厂商/模型平台（1）

| ID / 平台（监控方式） | 公司与地区 | 产品/服务类型 | Policy 名称与链接 | 适用对象 | 关键限制/合规要求 | 生效/更新时间 | 相较现有清单 | 置信度 |
|---|---|---|---|---|---|---|---|---|
| `grok-5-beta-api` **Grok 5 Beta API（SpaceX Super Intelligence）** · `monitor=false` 占位 | SpaceX Super Intelligence LLC（原 xAI）（美国） | 面向选定企业团队的 Beta 模型 API（576k 上下文，$1/M 输入、$3/M 输出） | Grok 5 Beta API 企业条款（待补一手官方链接）；沿用 x.ai 企业条款/AUP<br>[Enterprise Terms / x.ai 开发者文档（待补一手链接）](https://x.ai/legal)；[现有 xai-grok 隐私政策](https://x.ai/legal/privacy-policy) | 选定企业团队与开发者（Beta 开放）；不同于 `xai-grok` 的消费者条款适用范围 | 2026-12-31 开放的企业 Beta 明确：未经订单表（Order Form）明确许可，不得使用模型输出训练其他 AI 系统。当前未取得一手企业条款页面，按占位条目挂靠 `xai-grok` 的企业条款/AUP，monitor=false 避免与 `xai-grok` 重复抓取；待官方企业条款 URL 核实后转为正式监控并替换 policy_url。 | 2026-12-31（Grok 5 Beta API 发布与企业限制报道；页面未取得一手条款日期） | 新增独立占位条目（monitor=false）：按长期拆分口径，Grok 5 Beta API 是独立企业产品线且带有专门的「禁输出训练他模」条款，与 `xai-grok` 并列展示；因一手企业条款链接未核实，先沿用其企业条款、不计监控异常，补证后转正式监控。 | medium（Beta 企业条款一手原文待核） |

### 1.2 编程智能体/AI 编程工具（3）

| ID / 平台（监控方式） | 公司与地区 | 产品/服务类型 | Policy 名称与链接 | 适用对象 | 关键限制/合规要求 | 生效/更新时间 | 相较现有清单 | 置信度 |
|---|---|---|---|---|---|---|---|---|
| `minimax-code` **MiniMax Code 企业版** · 正式监控 | 上海稀宇科技有限公司（MiniMax 集团；与开放平台「上海稀宇极智科技有限公司」不同）（中国） | 企业/团队 AI 编程与工作智能体（Coding & Work 双模式、MCode Team、Agent 沙盒、浏览器代理与空间托管） | MiniMax Code 企业版隐私政策；MiniMax Code 企业版用户协议<br>[MiniMax Code 企业版隐私政策](https://code.minimax.cn/enterprise_home/doc/zh/enterprise-privacy-policy.html)；[MiniMax Code 企业版用户协议](https://code.minimax.cn/enterprise_home/doc/zh/enterprise-terms-of-service.html) | 企业客户、事业单位、社会团体及其他组织及其授权成员；主要面向成年人，未成年人须监护人陪同并同意；通过手机号实名注册或企业邀请/席位分配加入团队 | 独立运营主体与独立协议，应单列条目并正常监控。隐私政策 1.7.2：经安全加密技术处理、去标识化且无法重新识别特定个人的前提下，可能将输入内容、输出内容、行为信息用于模型训练以优化模型与体验，可通过第七条联系方式撤回授权；1.12 区分客户数据与账号个人信息，客户对客户数据来源与终端用户同意负责；1.3.4 浏览器代理可读取已登录付费/验证网站内容，在登录/消费决策/支付等关键权益节点前主动停止由用户接管，可在「输入框-项目设置」关闭；1.3.2 Agent 沙盒收集上传/生成文件、shell 命令及输出、代码、调试与安全日志；1.9 浏览器插件与连接器需授权，撤回授权不自动删除已保存在对话/任务/记忆中的内容；境内运营个人信息存中国境内。用户协议 6.5 禁止反向工程、提取源代码/模型权重、爬虫批量抓取、以输出蒸馏/合成数据训练或微调与 MiniMax 竞争的基础大模型、用本服务开发基础模型、倒卖/滥用 API Key；4.5 客户对外托管或发布的应用/空间为独立运营者与责任主体，须自行履行深度合成/生成式 AI 显著标识、算法或大模型合规备案、数据安全及终端用户协议告知等法定义务；13.1 适用中国法律、上海市徐汇区签订地法院管辖。 | 2026-12-20（企业版隐私政策生效，12-13 更新）；2027-01-05（企业版用户协议生效，12-29 更新） | 新增独立条目（monitor=true）：按长期拆分口径，MiniMax Code 企业版是独立面向用户的产品，且有两份专属协议、独立运营主体与独立训练/合规条款，与 `minimax`（海螺 AI / 开放平台）并列单列展示，不再作为 `minimax` 的变更点回填。 | high |
| `cohere-north-code` **Cohere North Code** · `monitor=false` 占位 | Cohere Inc.（加拿大） | 企业级 AI 软件开发平台（代码生成/修改、PR 审查、漏洞检测、集中治理与审计） | Cohere Enterprise Data Commitments（30 天删除 / 可申请 ZDR）；沿用 cohere.com 条款与隐私政策<br>[Cohere Privacy Policy](https://cohere.com/privacy)；[Cohere Terms of Use](https://cohere.com/terms-of-use)；[North Code 发布报道](https://www.ai-digest-1.com/zh/news/cohere-north-code-enterprise-ai-development-29386) | 大型组织与企业客户（专设 Cohere 基础设施；客户自有云与本地部署计划于 2027 年） | 基于 OpenCode / T3 Code 与 2026-11 收购的 cubic 技术，2026-12-17 发布；企业数据沿用 Cohere Enterprise Data Commitments：记录 30 天后自动删除、可申请零数据留存（ZDR）。集中控制平面允许管理员定义模型/工具/命令/MCP 白名单、强制人工审批，并提供用量成本跟踪、按用户/团队预算与模型调用审计日志；本地会话保存在开发者机器上，提示词与代码只发往组织批准的模型端点。当前未取得 North Code 专属公开政策页面，按占位条目挂靠 `cohere` 的企业数据承诺，monitor=false 避免重复抓取。 | 2026-12-17（North Code 发布；沿用 Cohere 2026-05-01 隐私政策） | 新增独立占位条目（monitor=false）：按长期拆分口径，North Code 是独立企业编程平台，与 `cohere` 并列展示；因专属政策/企业承诺原文链接未完全核实，先沿用其企业条款并标 medium，补证后转正式监控。 | medium（发布与数据承诺来自公开报道，专属一手条款待核） |
| `perplexity-for-engineering` **Perplexity for Engineering** · `monitor=false` 占位 | Perplexity AI, Inc.（美国） | 多模型工程/编码智能体（macOS App 与 CLI、Code Mode、中途切换模型、Teammates、Connected Devices） | 无独立政策；沿用 Perplexity Privacy Notice 与 Enterprise Terms / DPA<br>[Perplexity Privacy Notice](https://www.perplexity.ai/hub/legal/privacy-notice)；[Enterprise Terms of Service / DPA](https://www.perplexity.ai/hub/legal/enterprise-terms-of-service) | Pro / Max 及自服务 Enterprise 订阅用户；企业/API 客户适用 Enterprise Terms 与 DPA（不适用消费者隐私声明） | 2026-12-17 随 Pro/Max 与自服务 Enterprise 提供的多模型编码智能体（12 个工程 Teammates、Code Mode），未检索到独立新条款。按登录/订阅档位沿用现有 Perplexity 消费者隐私声明（2027-01-01，prompts/queries/uploads 可能用于改进或创建服务与 AI 模型，无独立训练退出开关）或 Enterprise 条款/DPA（企业数据不入训、上传文件 7 天删除）。按占位条目设 monitor=false，由 `perplexity` 的现有监控覆盖政策正文变化。 | 2026-12-17（产品上线；沿用隐私声明 2027-01-01） | 新增独立占位条目（monitor=false）：按长期拆分口径，Perplexity for Engineering 是面向工程用户的独立产品形态，与 `perplexity` 并列展示；无独立政策故不重复监控，待发布专属条款后转正式监控。 | high（产品与沿用政策可核验）；无独立政策 |

## 2. 2 条现有条目回填

| 现有 ID | 事件 | 变更点 | 官方/可核验来源 | 生效/更新时间 | 置信度 |
|---|---|---|---|---|---|
| antigravity | Google Antigravity 附加条款第 6 条改写日期确认（2026-12-01） | 现有条目 timeline 以「2026-11-30 公开报道、页面未标注生效日」记录；本轮核验官方 https://antigravity.google/terms 第 6 条现行文本：明确允许未修改官方 harness 通过 ACP 接入第三方 UI、作为子代理/工具调用、无头 CLI 与 MCP/Skills/Rules/Hooks；仍禁止在官方运行时外提取/代理 OAuth 令牌、修改或绕过运行时作裸模型代理、共享/拼车/转售个人额度；违规仅停用 Antigravity 访问并提供申诉路径，不影响整个 Google 账号。建议将事件日期回填为 2026-12-01 并更新 training/interaction 描述来源。 | https://antigravity.google/terms ；https://digintoai.com/zh/articles/google-antigravity-12-1-acp-cli-mcp-google-97aced902d04 | 2026-12-01（官方条款现行文本，页面未标注日期） | high |
| jetbrains-junie | JetBrains Air Platform ToS v3.1 取代 JetBrains AI ToS v2.1（2026-12-15） | JetBrains 于 2026-12-15 以《JetBrains Air Platform Terms of Service v3.1》取代原 v2.1（2025-09-30）及《AI Credits Terms v1.0》。新条款新增 Agentic Behavior / AI Agent / AI Credit / Data 等定义，用户须监督 Agent 自主行为并自担后果；§4(d) 明确承诺「除非用户明确同意，不使用 Inputs、Data、Outputs、Suggestions 训练可提取用户内容的语言模型」，§4(e) 要求 AI Subcontractors 承担同等不训练义务；§4(c) 允许假名化行为数据（不含 Inputs/Outputs/Suggestions 内容）用于产品改进，安全审查可有限期监控相关内容；EAP 版本需同意增强遥测，不同意须立即停用。此项显著缓解上轮标注的 EAP 条款滞后与口径冲突，建议把 `jetbrains-junie` 的 policy_url 与监控目标切换至 v3.1 并保留 Product Data Collection Notice 作为补充来源。 | https://www.jetbrains.com/legal/docs/terms/jetbrains-ai-release ；https://www.jetbrains.com/legal/docs/terms/jetbrains-ai-credits/jetbrains-ai-credits.pdf | 2026-12-15（Version 3.1 effective） | high |

## 3. 与原 6 条变更点的对照

| 原 6 条 | 落库处理 |
|---|---|
| `minimax`（MiniMax Code 企业版独立协议） | 新增正式条目 `minimax-code` |
| `xai-grok`（Grok 5 Beta API 企业条款） | 新增占位条目 `grok-5-beta-api`（`monitor=false`） |
| `cohere`（North Code） | 新增占位条目 `cohere-north-code`（`monitor=false`） |
| `perplexity`（Perplexity for Engineering） | 新增占位条目 `perplexity-for-engineering`（`monitor=false`） |
| `jetbrains-junie`（ToS v3.1 取代 v2.1） | 现有条目切换 `policy_url`、更新训练口径与 timeline |
| `antigravity`（第 6 条官方文本核验） | 现有条目补 timeline 日期、来源与逐字引文 |

## 4. 后续跟进

- `jetbrains-junie` 的 `policy_url` 已切换至 v3.1；下轮监控会触发 `changed` 进待核实队列，届时按官方原文核对快照后执行 `policy_verify.py --resolve`。
- 3 个占位条目待补一手专属条款后，改 `monitor` 为开、替换 `policy_url` 并在 `timeline` 记录；占位条目不是「未公开」。
- `minimax-code` 与 `Product Data Collection Notice` 等并行来源一并纳入监控，注意 v3.1 与该 Notice v1.5 的详细代码相关数据口径仍需复核。
