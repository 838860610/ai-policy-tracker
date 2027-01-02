# 贡献指南

感谢您对 AI 用户政策追踪器项目的关注！欢迎贡献政策更新、新增产品和改进建议。

参与本项目即表示同意遵守 [行为准则](CODE_OF_CONDUCT.md)；安全相关问题请按 [安全政策](SECURITY.md) 私密报告。

## English quick start

The rest of this guide is in Chinese. The essentials:

1. **One file per product**: `site/data/policies/{id}.json` is the single source of truth (name, company, per-version policy fields, timeline, cited clauses). `site/data/products.json` only lists product IDs in display order.
2. **Every claim needs evidence**: quote the official policy verbatim in `key_clauses`, and set `last_verified` to the date you checked.
3. **Before opening a PR**, run (after `./start.sh` or `python3 -m venv .venv && .venv/bin/pip install -r scripts/requirements.txt`):

   ```bash
   .venv/bin/python scripts/validate_data.py              # must report 0 errors
   .venv/bin/python scripts/gen_readme_table.py --check
   .venv/bin/python scripts/gen_docs.py --check
   .venv/bin/python scripts/gen_product_pages.py --check
   .venv/bin/python scripts/gen_feed.py --check
   .venv/bin/python scripts/gen_api.py --check
   .venv/bin/python -m unittest discover -s tests         # 全量回归测试
   ```

4. **Privacy check is mandatory on every commit and push** (hard rule): staged content and commit messages must not contain personal data (real names, personal emails, phone numbers, local paths) or credentials (API keys, tokens, passwords, private keys). Public contact details quoted from the official policies are fine. CI runs a repository-wide secret scan (`TestSecretLeakGuard`) on every push; if a credential ever leaks, revoke and rotate it immediately — never hide it by rewriting history (see `SECURITY.md`).
5. **Commit message**: `update: ...` / `add: ...` / `fix: ...` / `docs: ...` / `feat: ...`
6. In the PR description, always include the official source URL(s) you verified against.

Questions are welcome via Issues — use the "数据纠错" template if you spotted wrong data.

## 数据模型（重要）

- **`site/data/policies/{id}.json` 是每个产品唯一的数据源**，包含该产品的名称、公司、版本政策、时间线等全部字段
- `site/data/products.json` 只维护产品 ID 的排列顺序（定义首页/README 表格的展示顺序）与项目元信息，**不存储产品数据**
- 修改产品数据只需要改 `site/data/policies/{id}.json` 一个文件，不存在需要同步的两份数据
- **目录分层**：`data/` 只放人工维护的源数据（`products.json` + `policies/`）；脚本产物包括 `site/generated/` 下的 `bundle.json`、`update_status.json`、`pending_verification.json`、`monitor_health.json`、`snapshots/`、`api/v1/`、`og-card.png`，以及 `site/feed.xml`、`site/docs/*.html`、`site/p/*.html`、`site/sitemap.xml`，**不要手工编辑**，改动会被下次 CI 或监控覆盖

## 如何贡献政策更新

### 1. 发现政策变更

当监控（`check_updates.py`）检测到政策变更时，CI 会自动：

1. 保存新旧快照到 `site/generated/snapshots/{id}/{target}/`（`latest.txt` 当前、`prev.txt` 变更前）
2. 把 `changed` 目标写入 `site/generated/pending_verification.json`（待核实队列）

**人工跟进步骤**（在本地用 `policy-change-verify` skill）：

1. 运行 `.venv/bin/python skills/policy-change-verify/scripts/policy_verify.py --list` 查看待核实项
2. 对每项运行 `.venv/bin/python skills/policy-change-verify/scripts/policy_verify.py <product_id> [target]` 看新旧 diff
3. 判断是实质性条款变更还是噪声（页脚年/时间戳/导航重排/抓取失败等属噪声）
4. 如为实质变更：访问官方政策页面，更新 `site/data/policies/{id}.json`，同步 `last_verified` 与 `timeline`
5. 核实并更新数据后，运行 `.venv/bin/python skills/policy-change-verify/scripts/policy_verify.py --resolve <product_id>` 同时清除队列项和页面告警

### 2. 拆分口径：何时单列产品条目（长期约定）

首页与 README 汇总表是**一行对应 `products.json` 的一个 ID**，不是按公司合并展示；`company` 字段仅用于展示和搜索。同一厂商可以同时拥有多个条目（如智谱AI 的 `bigmodel`、`zcode`、`glm-coding-plan`、`zhipu-qingyan` 等 8 条；阶跃星辰的 `yuewen`、`stepfun-api`、`stepcode`）。

判断「产品线发布 / 新协议」该单列还是回填现有条目，按以下三条口径执行：

| 情形 | 处理方式 | 监控 | 示例 |
|---|---|---|---|
| **独立面向用户的产品/平台 + 独立政策或协议文件**（含独立运营主体、独立训练/留存/合规条款） | **单列新 ID**，写入独立 `policy_url` 与 `sources[]` | 正常纳入监控（`monitor` 默认为开） | `zcode` vs `bigmodel`、`doubao-api` vs `doubao`、`keling-api` vs `keling-ai`、`minimax-code` vs `minimax`（海螺 AI）、`minimax-platform` vs `minimax`（海螺 AI） |
| **独立产品，但暂无独立政策**，按登录方式/套餐沿用已有产品条款 | **仍单列新 ID**，作为占位条目：`policy_url` 指向所沿用的官方政策，`monitor: false`，`sources[]` 记录产品文档且 `monitored: false` | 不重复抓取；前端显示「↪ 无独立政策」徽标，详情页按钮改为「查看沿用政策（无独立政策）」，不计入「未监控」异常 | `stepcode`（沿用 `yuewen` / `stepfun-api`）；`perplexity-for-engineering`、`cohere-north-code`、`grok-5-beta-api`（待补一手条款后转正式监控） |
| **同一产品的功能/模型/版本迭代**，未形成独立产品形态或独立协议 | **不单列**，在现有条目 `timeline` / 描述中记录；若是替换原协议的版本升级，则切换 `policy_url` 并更新 `versions.*` | 沿用原目标 | Qoder QBot → `qoder-cn`；Claude 5.6 → `claude`；JetBrains Air Platform ToS v3.1 取代 v2.1 → `jetbrains-junie` |

补充原则：

- **以政策文件与产品形态为准，不以公司主体为准**。即使属于同一集团，只要有独立协议与独立条款，就应单列；反之同一协议覆盖多个入口时不重复建条目。
- **占位条目（`monitor: false`）不是「未公开」**：沿用条款本身是公开且可核验的，只是该产品无专属政策；待其发布独立政策后，改为 `monitor` 开启并替换 `policy_url`，同时在 `timeline` 记录政策上线时间。
- 新增占位条目同样必须加入 `products.json` 并重新生成全部产物（见下节），否则 sitemap / bundle 与索引不一致会导致 CI 红灯。

### 2.1 `company` 字段命名规范（厂商归类，2027-01-02 起统一）

首页分组、详情页「同厂商其他产品」与 README「厂商」列都以 `company`（经 `vendorOf` 归一化）为准。**同一厂商的所有条目必须使用完全一致的规范厂商名**，不要在 `company` 里写法定全称、括号后缀或运营主体别名——写法不一致会把同一厂商拆成多个分组（历史上出过 MiniMax Code 被单归到「上海稀宇科技」、商汤小浣熊脱离「商汤科技」、百度词元所脱离「百度」的事故）。运营主体信息写进 `description` / `analysis_summary`（如「上海禹幻科技运营」「北京百度网讯科技有限公司运营」），`timeline` 记录主体更名。

国内厂商规范名：腾讯、字节跳动、阿里巴巴、百度、华为、智谱AI、月之暗面（Moonshot AI）、DeepSeek（深度求索）、科大讯飞、快手、MiniMax、阶跃星辰、昆仑万维、商汤科技、360、百川智能、零一万物、硅基流动、网易。海外条目用一致的品牌/主体名（如 Google、Cohere、OpenAI、Anthropic）。

新增厂商时：在 `site/js/common.js` 与 `scripts/gen_readme_table.py` 的 `VENDOR_RULES` 各加一条同名兜底规则（**两处必须保持同步**），并在 `site/js/app.js` 与 `scripts/gen_readme_table.py` 的 `VENDOR_SORT` 补排序键（国内厂商用拼音键）。

### 3. 新增产品

如需添加新的 AI 产品：

1. 先按上一节口径确认应「单列正式条目」「单列占位条目」还是「回填现有条目」
2. 在 `site/data/policies/` 下创建 `{id}.json` 详细政策文件（id 用小写英文+连字符，如 `github-copilot.json`）；独立产品无独立政策时设 `"monitor": false`
3. 在 `site/data/products.json` 的 `products` 数组中加入该 ID（决定展示顺序；**国内产品排在前面，海外产品排在后面**，组内沿用既有顺序）
4. 确保所有必填字段都已填写
5. 运行 `.venv/bin/python scripts/gen_readme_table.py` 重新生成 README 汇总表

### 增删产品后必须同步生成产物

新增或删除产品（即改动 `site/data/products.json` 的 `products` 数组）后，**必须重新生成/同步站点产物**，否则 CI 的回归测试会直接红灯：

```bash
# 重新生成 site/generated/bundle.json（首页数据合并包，由 products.json + 全部 policies 重建）
.venv/bin/python scripts/gen_data_bundle.py
# 重新生成 site/p/{id}.html 与 site/sitemap.xml（每个产品一个独立静态详情页）
.venv/bin/python scripts/gen_product_pages.py
# 重新生成订阅 feed 与只读 API
.venv/bin/python scripts/gen_feed.py
.venv/bin/python scripts/gen_api.py
```

`site/p/*.html` 与 `site/sitemap.xml` 都是 `scripts/gen_product_pages.py` 的产物，**不要手工编辑**。生成器以 `site/detail.html` 为模板，写入产品专属 title/描述/OG/canonical 与静态 `<noscript>` 摘要；sitemap 的 id 集合与 `products.json` **完全一致**，多一个少一个都会让 `test_sitemap_matches_products` 失败。

> 实战踩坑：曾删除 `pangu`/`skyreels` 两个产品后漏了重新生成产物，导致 `test_bundle_is_slim_and_complete` 与 `test_sitemap_matches_products` 双双失败、CI 红灯。记住——`products.json` 一变，bundle、sitemap、产品静态页、feed 与 API 必须跟着变（CI 会分别跑对应生成器的 `--check`）。

> 注：`update_status.json` / `pending_verification.json` / `monitor_health.json` / `snapshots/` 由监控脚本每轮按当前索引重建；已删除产品或已移除监控目标的旧快照和队列项会在下一轮监控后清理（`monitor_health.json` 每轮整体重建，目标恢复后条目自动消失）。

### 4. 提交 PR

```bash
# 创建分支
git checkout -b update/xxx-policy

# 修改文件
# ... 编辑数据文件 ...

# 提交前运行校验（首次请先创建虚拟环境，见下方"运行验证"）
.venv/bin/python scripts/validate_data.py
.venv/bin/python scripts/gen_readme_table.py --check
.venv/bin/python scripts/gen_docs.py --check
.venv/bin/python scripts/gen_product_pages.py --check
.venv/bin/python scripts/gen_feed.py --check
.venv/bin/python scripts/gen_api.py --check
.venv/bin/python -m unittest discover -s tests -q

# 隐私泄漏自检（铁律：每次提交/推送必做；机器扫描 TestSecretLeakGuard 由 CI 兜底）
git diff --staged | grep -iE "本机用户名|私人邮箱|/Users/|api[_-]?key|token|secret" && echo "⚠️ 发现疑似隐私内容，请逐条人工确认" || echo "暂存内容未见明显隐私痕迹（仍请过目 diff）"

# 提交
git add -A
git commit -m "update: 更新 XXX 产品政策信息"

# 推送并创建 PR
git push origin update/xxx-policy
```

**🔒 隐私泄漏检验铁律（每次 `git commit` / `git push` 前必做）**：暂存内容与提交信息不得包含个人隐私（真实姓名、个人邮箱、电话、住址、`/Users/...` 本地路径、调试日志）与凭据密钥（API key、token、密码、私钥）；`key_clauses` 与快照中引用的政策原文（含官方公开的客服邮箱）不算泄漏。全量测试中的 `TestSecretLeakGuard` 会在 CI 每次推送时全仓扫描；凭据一旦泄漏**立即作废并轮换**，并按 `SECURITY.md` 渠道报告，不要试图删提交掩盖。

## 数据格式规范

### products.json（仅索引）

```json
{
  "meta": { "project": "...", "last_updated": "YYYY-MM-DD", "...": "..." },
  "products": ["tencent-yuanbao", "doubao", "deepseek"]
}
```

### policies/{id}.json 顶层字段

```json
{
  "id": "product-id",            // 必须与文件名一致，小写英文+连字符
  "name": "产品名称",
  "company": "公司名称",
  "region": "地区",               // 中国/美国/等
  "description": "产品简介",
  "policy_url": "官方政策URL",    // 监控脚本抓取目标
  "sources": [                    // 可选：补充政策/帮助中心来源
    {"id": "faq", "role": "help", "url": "填入已核实的官方来源URL", "monitored": true}
  ],
  "last_verified": "YYYY-MM-DD",
  "versions": { "toc": { ... }, "tob": { ... } },
  "timeline": [
    { "date": "YYYY-MM", "event": "事件描述" }
  ],
  "analysis_summary": "分析摘要",
  "key_findings": ["发现1", "发现2"],
  "recommendations": ["建议1", "建议2"],
  "icon": "🛡️",                  // 可选，展示用图标
  "product_url": "产品主页URL"    // 可选
}
```

### 版本字段 (versions.toc / versions.tob)

```json
{
  "used_for_training": true,     // 兼容字段：布尔值
  "training_status": "default_on_opt_out", // explicit_yes/explicit_no/default_on_opt_out/default_off_opt_in/unknown/inferred
  "training_note": "训练说明",
  "default_state": "默认开启",    // 默认开启/默认关闭
  "opt_out": "设置开关",          // 设置开关/邮件申请/无需退出/合同约定
  "opt_out_method": "退出操作说明",
  "deidentified": false,         // 布尔值
  "data_retention": "30天",
  "copyright": "用户所有",
  "risk_level": "red",           // green/yellow/red
  "key_clauses": ["政策原文条款摘录1", "条款2"],
  "policy_link": "版本专属政策链接",
  "other_uses": "其他用途说明",
  "label": "个人版"               // 详情页标签页文案
}
```

> **注意**：`key_clauses` 必须是政策原文摘录，不要填"待核实"占位文字或评述性文字。`validate_data.py` 会对占位文字给出警告。
>
> **不要把核实过程写进 `key_clauses`**：诸如"该文档已 404""此条引自 A 协议用于对比""2026-08-30 修正了条款编号"这类内容，请放到可选的 `verification_notes`（数组）里——`key_clauses` 会被详情页当作厂商条款渲染，混进核对记录会误导读者。

### 其他可选字段

| 字段 | 位置 | 说明 |
|------|------|------|
| `verification_notes` | `versions.toc` / `versions.tob` | 核实说明数组（非政策原文），不参与条款展示 |
| `monitor` | 顶层 | 设为 `false` 时该产品**不纳入自动监控**。适用于没有独立公开政策页、政策 URL 只能指向产品首页的占位条目，否则监控脚本会对首页做正文哈希，产生持续误报 |
| `toc_note` / `tob_note` | 顶层 | 该版本无数据时的书面说明（填了就不会产生"缺少版本数据"警告） |
| `fetch_method` | 顶层 / `targets.main` / `versions.*` / `sources[]` 条目 | 抓取方式：`requests`（默认）或 `browser`（无头 Chromium）。仅配置为 `browser` 的目标启用 Playwright，不会自动兜底，也不承诺零漏报；CI 会安装浏览器依赖 |
| `content_selector` | 同上 | CSS 选择器，正文不在 `<main>` / `<article>` 内时指定容器（文档预览页、富文本页等） |
| `wait_for_selector` | 同上 | 浏览器抓取时等待该节点出现即视为已渲染，缩短 SPA 页耗时 |
| `min_body_chars` | 同上 | 该目标的正文下限，覆盖默认 500 字符 |
| `targets` | 顶层（只含 `main` 键） | 顶层 `policy_url` 对应 `main` 目标的配置载体。`toc`/`tob` 写进 `versions.*`，补充来源写进 `sources[]` 条目——不要在 `targets` 里重复定义，避免两处配置歧义 |
| `monitor_scope` | 顶层 / `targets.main` / `versions.*` / `sources[]` 条目 | `ci`（默认，两边都跑）或 `local`（**仅本地跑**）。用于 GitHub runner 连接层不可达的站点（备用机制；**当前无在用 local 目标**）。CI 不检查 local 目标，但沿用旧目标状态，仅标 `skipped_this_run`，健康轮次与 `last_seen` 不虚增；本地 `--scope local` 沿用非 local 目标且不重置其 checked 标记，只更新 `last_local_run`；改由 `./scripts/local_monitor.sh` 在本地跑，以本地结果为准。**注意**：连接失败时先排查能否换源（如 trae 于 2026-12-02 换源后回归 CI），403 无 `cf-ray` 通常不是 Cloudflare 挑战 |

四个载体的优先级是 **目标级 > 产品级 > 全局默认**，所以 `targets.main.fetch_method` 会覆盖顶层 `fetch_method`，而顶层仍对其余目标生效（既有数据文件无需迁移）。

目标级抓取配置只影响监控脚本的抓取行为，不参与页面展示，也不进 `bundle.json`。首页出现"抓取降级"时按 `site/generated/monitor_health.json` 里的 `next_action` 处置：先 `--only <pid>:<key> --timeout 60` 排除网络抖动，再考虑加 `content_selector` 或切 `browser`。

## 风险等级评定标准

| 等级 | 颜色 | 条件 |
|------|------|------|
| 低风险 | 🟢 green | 默认不训练（默认关闭）+ 去标识化 + 留存明确且≤30天 + 内容版权归用户（**四项全满足**） |
| 中风险 | 🟡 yellow | 训练但提供明确的退出机制；或留存较长但可配置；或去标识化不明确（任一） |
| 高风险 | 🔴 red | 训练且无退出机制/退出困难；或长期留存且无明确删除机制；或训练场景下未去标识化；或数据使用边界不清晰（任一） |

> 完整判定口径与逐条示例见 `site/docs/methodology.md`（判定以条款实质为准，检索须用同义词组）。

## PR 提交说明

### 提交信息格式

- `update: 更新 XXX 政策信息` — 更新现有产品政策
- `add: 新增 XXX 产品` — 添加新产品
- `fix: 修复 XXX 数据错误` — 修正错误数据
- `docs: 更新文档` — 文档变更
- `feat: 新功能` — 新功能开发

### PR 要求

1. **数据准确**：所有信息必须来源于官方政策，不得推测
2. **核实日期**：更新 `last_verified` 为实际核实日期
3. **格式一致**：遵循现有数据文件的格式规范
4. **校验通过**：`validate_data.py` 0 错误，README / 文档 / 产品页 / feed / API 五项 `--check` 通过，`.venv/bin/python -m unittest discover -s tests` 全绿（全量）
5. **描述清晰**：PR 描述中说明变更原因和信息来源 URL

## 核实要求

### 必须核实的信息

- [ ] 是否使用用户数据训练模型
- [ ] 默认状态（开启/关闭）
- [ ] 退出机制是否存在及操作方法
- [ ] 数据留存期限
- [ ] 是否去标识化
- [ ] 版权归属
- [ ] 政策链接有效性

### 核实注意事项

1. **使用最新政策**：确保查阅的是最新版本的隐私政策
2. **区分版本**：注意个人版和企业版的差异
3. **交叉验证**：对照产品实际设置界面验证政策描述
4. **记录来源**：在 PR 描述中注明信息来源 URL
5. **标注日期**：准确记录核实日期

## 运行验证

提交 PR 前，请验证。所有 Python 脚本统一使用项目虚拟环境 `.venv`（避免污染系统 Python，也规避新版 Python 禁止直接 pip 装包的限制）：

```bash
# 首次：创建虚拟环境并安装依赖（或直接跑 ./start.sh 自动完成）
python3 -m venv .venv
.venv/bin/pip install -r scripts/requirements.txt
# 只有需要本地抓取 browser 目标时才安装
.venv/bin/pip install -r scripts/requirements-browser.txt
.venv/bin/playwright install chromium

# 数据结构校验（0 错误才可提交）
.venv/bin/python scripts/validate_data.py

# README 汇总表是否与数据一致
.venv/bin/python scripts/gen_readme_table.py --check

# 文档页是否由 Markdown 最新生成
.venv/bin/python scripts/gen_docs.py --check

# 产品详情页与 sitemap 是否由数据最新生成
.venv/bin/python scripts/gen_product_pages.py --check

# 订阅 feed 与只读 API 是否最新
.venv/bin/python scripts/gen_feed.py --check
.venv/bin/python scripts/gen_api.py --check

# 回归测试（标准库 unittest，无需额外依赖）
.venv/bin/python -m unittest discover -s tests -v

# 启动本地服务预览（自动打开浏览器；根目录为 site/，与线上一致）
./start.sh
# 或手动：python3 -m http.server 8080 --directory site，访问 http://localhost:8080 检查页面
```

### 自动化链路与跳过语义

- `ci.yml` 运行全量回归测试、数据结构校验及 README / 文档 / 产品页 / feed / API 五项 `--check`；main push 全绿后先 `git pull --rebase origin main` 同步最新真源，再生成五类产物、复验并按最终差异提交；生成后不再 rebase，若 push 因新提交失败则整轮不部署旧产物。
- `monitor.yml` 运行 `check_updates.py --scope ci` → 生成 feed → 可选 webhook 通知（仅发送本轮新状态，未配置静默跳过、失败不阻断）→ rebase → 提交状态、快照、两个队列与 feed；监控失败仍保留结果并标红，部署照常进行。
- 首页读 `bundle.json`、`update_status.json`、`monitor_health.json`，不读 pending；详情页额外读 `policies/{id}.json`、`pending_verification.json` 与 `monitor_health.json`（缺失时从状态兜底）。
- local 目标在 CI 中沿用旧状态，仅标 `skipped_this_run`；本地 `--scope local` 沿用非 local 目标且不重置其 checked 标记，只更新 `meta.last_local_run`。`--products` / `--only` 合并未检查目标并跳过孤儿快照清理；`--no-browser` 混合产品只查 requests 目标，被跳过的 browser 目标沿用旧状态；整产品全 browser 且无旧状态时才产品级 `skipped`。这些都不是完整监控轮次。
- 单目标 `changed` 只与 `health=ok` 同现；`rebaselined` 只与 `ok` / `suspicious` 同现，不存在 `changed + rebaselined`。
- 线上有两个入口：GitHub Pages <https://838860610.github.io/ai-policy-tracker/> 由 `deploy.yml` 发布；阿里云 ESA Pages <https://aipolicy.solocraft.top/> 直接导入本仓库，生产分支 `main`，根目录 `/`，静态资源目录 `site`，安装与构建命令留空。ESA 不执行构建，OG 图片需本地生成后提交。
- ESA Pages 的静态资源目录不要填仓库根目录 `/`，也不要把 `site` 写成 `.site`；否则要么找不到资源，要么会暴露内部工程文件。

> **文档约定**：`site/docs/` 下的 `methodology` / `update-monitoring` 是线上站点与 `sitemap.xml` 直接引用的页面，**必须入库**。
> - **`.md` 是唯一源，`.html` 由 `scripts/gen_docs.py` 渲染生成，不要手工编辑 html**（此前两份手工维护导致 html 长期停留在旧版本）；CI 会跑 `--check`，不一致即失败
> - `site/docs/internal/` 存放内部工作底稿（核实报告、优化清单），已被 `.gitignore` 忽略，站点不得引用其中的文件（测试 `tests/test_scripts.py` 会校验这一点）

### 其他维护脚本

```bash
# 条款提取工具：从协议 HTML 中按标准同义词组提取关键条款上下文
.venv/bin/python scripts/extract_clauses.py <协议.html>

# 生成数据合并包（首页加载加速，CI 会自动生成）
.venv/bin/python scripts/gen_data_bundle.py

# 生成社交分享卡片（需额外安装 Pillow：.venv/bin/pip install pillow）
.venv/bin/python scripts/gen_og_image.py

# 运行政策更新监控（检查各产品政策页面是否变化，写待核实队列）
.venv/bin/python scripts/check_updates.py

# 文档页生成：site/docs/*.md 是唯一源，*.html 由脚本渲染（不要手工改 html）
.venv/bin/python scripts/gen_docs.py            # 重新生成

# 订阅 feed：site/feed.xml 由脚本生成（timeline + 待核实队列），CI 会 --check
.venv/bin/python scripts/gen_feed.py

# 只读数据 API：site/generated/api/v1/{products,summary}.json，v1 只增字段不删（CI 会 --check）
.venv/bin/python scripts/gen_api.py

# 变更通知：检测到政策变更时推送 webhook（飞书/钉钉/Telegram/通用）。
# 仅 monitor.yml 里调用；本地调试可设 WEBHOOK_URL/WEBHOOK_TYPE 后运行
.venv/bin/python scripts/notify_webhook.py
.venv/bin/python scripts/gen_docs.py --check    # CI 用：校验是否已最新
```

### 转录型字段联动复审

更新产品数据时，注意以下字段需联动复审（避免更新一处而遗漏关联字段）：

- `key_clauses` 更新时检查 `other_uses` 是否需同步（元宝案例：条款更新但 other_uses 未同步）
- `training_note` / `used_for_training` 更新时检查 `description` 是否需同步（豆包案例）
- 引用旧版协议字样（如"不可撤销""品牌推广"）时，检查是否需更新为新版表述
- `risk_level` 变更时检查 `key_clauses` 佐证是否充分

### 变更核实（本地）

政策变更核实不再在 CI 内运行 LLM，也不依赖仓库 secret。核实与起草补丁全部在本地由 `policy-change-verify` skill 完成——详见 `site/docs/update-monitoring.md` 的"本地核实"一节与 skill 自带 `SKILL.md`。

感谢您的贡献！
