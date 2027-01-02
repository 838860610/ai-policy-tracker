#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
基础回归测试：覆盖数据完整性、README 汇总表生成逻辑与线上文档链接有效性。

使用标准库 unittest，无需安装任何第三方依赖：

  python3 -m unittest discover -s tests -v
  python3 tests/test_scripts.py          # 等价写法
  pytest tests/                          # 如已安装 pytest 亦可运行
"""

import importlib.util
import io
import contextlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock
from datetime import date, datetime, timedelta, timezone

# 与 scripts/validate_data.py 一致：按北京时间判断"今天"，避免 CI（UTC）误判
PROJECT_TZ = timezone(timedelta(hours=8))


def today_in_project_tz():
    return datetime.now(PROJECT_TZ).date()

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# 站点根目录：index.html / css / js / data / generated / docs 都在其下，
# 部署工作流发布的正是这个目录，因此路径断言都应以它为基准
SITE_DIR = os.path.join(BASE_DIR, "site")
SCRIPTS_DIR = os.path.join(BASE_DIR, "scripts")
DATA_DIR = os.path.join(SITE_DIR, "data")
POLICIES_DIR = os.path.join(DATA_DIR, "policies")


def load_script(name):
    """按文件路径加载 scripts/ 下的脚本模块（scripts 不是包，无法直接 import）。"""
    path = os.path.join(SCRIPTS_DIR, name + ".py")
    spec = importlib.util.spec_from_file_location("script_" + name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


class TestDataIntegrity(unittest.TestCase):
    """数据与索引的一致性（与 validate_data.py 互补，这里只断言最关键的硬约束）。"""

    @classmethod
    def setUpClass(cls):
        cls.index = load_json(os.path.join(DATA_DIR, "products.json"))
        cls.ids = cls.index["products"]
        cls.policies = {}
        for pid in cls.ids:
            cls.policies[pid] = load_json(os.path.join(POLICIES_DIR, pid + ".json"))

    def test_index_ids_unique(self):
        self.assertEqual(len(self.ids), len(set(self.ids)), "products.json 存在重复 ID")

    def test_every_indexed_product_has_policy_file(self):
        missing = [pid for pid in self.ids
                   if not os.path.exists(os.path.join(POLICIES_DIR, pid + ".json"))]
        self.assertEqual(missing, [], f"索引中的产品缺少数据文件：{missing}")

    def test_no_orphan_policy_files(self):
        files = {f[:-5] for f in os.listdir(POLICIES_DIR) if f.endswith(".json")}
        self.assertEqual(files - set(self.ids), set(), "存在未被索引收录的 policy 文件")

    def test_id_matches_filename(self):
        for pid, data in self.policies.items():
            self.assertEqual(data.get("id"), pid, f"{pid}.json 的 id 字段与文件名不一致")

    def test_required_fields_present(self):
        required = ["id", "name", "company", "region", "description", "policy_url",
                    "last_verified", "versions", "analysis_summary",
                    "key_findings", "recommendations"]
        for pid, data in self.policies.items():
            for key in required:
                self.assertIn(key, data, f"{pid} 缺少必填字段 {key}")

    def test_last_verified_format(self):
        pattern = re.compile(r"^\d{4}-\d{2}-\d{2}$")
        for pid, data in self.policies.items():
            lv = data["last_verified"]
            self.assertRegex(lv, pattern, f"{pid}.last_verified 格式应为 YYYY-MM-DD")
            self.assertLessEqual(date.fromisoformat(lv), today_in_project_tz(),
                                 f"{pid}.last_verified 晚于今天")

    def test_policy_url_is_https(self):
        for pid, data in self.policies.items():
            self.assertTrue(str(data["policy_url"]).startswith("https://"),
                            f"{pid}.policy_url 应以 https:// 开头")

    def test_version_fields(self):
        version_required = ["used_for_training", "default_state", "opt_out",
                            "opt_out_method", "deidentified", "data_retention",
                            "copyright", "risk_level", "key_clauses"]
        for pid, data in self.policies.items():
            for tier in ("toc", "tob"):
                version = data.get("versions", {}).get(tier)
                if not version:
                    continue
                for key in version_required:
                    self.assertIn(key, version, f"{pid}.versions.{tier} 缺少字段 {key}")
                self.assertIsInstance(version["used_for_training"], bool)
                self.assertIsInstance(version["deidentified"], bool)
                self.assertIn(version["risk_level"], {"green", "yellow", "red"})
                self.assertTrue(version["key_clauses"], f"{pid}.versions.{tier}.key_clauses 不能为空")

    def test_validate_script_reports_no_error(self):
        """validate_data.py 在 CI 中被直接调用，这里确保它当前返回 0（无 error）。"""
        module = load_script("validate_data")
        self.assertEqual(module.main(), 0, "validate_data.py 报告了错误，请运行该脚本查看")


class TestReadmeTable(unittest.TestCase):
    """gen_readme_table.py 的纯函数与 README 一致性（不落盘，只读校验）。"""

    @classmethod
    def setUpClass(cls):
        cls.m = load_script("gen_readme_table")

    def test_vendor_of(self):
        self.assertEqual(self.m.vendor_of("火山引擎（字节跳动）"), "字节跳动")
        self.assertEqual(self.m.vendor_of("腾讯云计算（北京）"), "腾讯")
        self.assertEqual(self.m.vendor_of("某不知名厂商"), "某不知名厂商")

    def test_training_cell(self):
        self.assertEqual(self.m.training_cell(True), "✅ 是")
        self.assertEqual(self.m.training_cell(False), "❌ 否")
        self.assertEqual(self.m.training_cell(None), "—")

    def test_training_status_distinguishes_conditional_and_unknown(self):
        opt_in = {"used_for_training": False, "training_note": "加入式优化计划，默认关闭"}
        unknown = {"used_for_training": False, "default_state": "未明示", "training_note": "协议沉默"}
        inferred = {"used_for_training": True, "training_note": "按实质口径涵盖模型优化"}
        self.assertEqual(self.m.training_cell(opt_in), "❌ 默认否")
        self.assertEqual(self.m.training_cell(unknown), "❓ 未明确")
        self.assertEqual(self.m.training_cell(inferred), "⚠️ 疑似是")

    def test_opt_out_cell(self):
        self.assertEqual(self.m.opt_out_cell("设置开关"), "✅ 支持")
        self.assertEqual(self.m.opt_out_cell("邮件申请"), "⚠️ 需邮件申请")
        self.assertEqual(self.m.opt_out_cell("无需退出"), "—")
        self.assertEqual(self.m.opt_out_cell(None), "—")

    def test_build_stats(self):
        products = [
            {"id": "a", "versions": {"toc": {"risk_level": "red"}}},
            {"id": "b", "versions": {"toc": {"risk_level": "green"}}},
            {"id": "c", "versions": {}},  # 无 toc 块 → 未评定
        ]
        stats = self.m.build_stats(products)
        self.assertIn("共 3 款", stats)
        self.assertIn("🔴 高风险 1 款", stats)
        self.assertIn("🟢 低风险 1 款", stats)
        self.assertIn("未评定 1 款", stats)

    def test_build_table_row(self):
        product = {
            "id": "a", "name": "A", "company": "腾讯",
            "versions": {
                "toc": {"risk_level": "red", "used_for_training": True, "opt_out": "设置开关"},
                "tob": {"used_for_training": False},
            },
        }
        table = self.m.build_table([product])
        self.assertIn("| A | 腾讯 | ✅ 是（可退出） | ✅ 支持 | ❌ 否 | 🔴 高 |", table)
        self.assertTrue(table.startswith("| 产品 |"))

    def test_readme_table_is_up_to_date(self):
        """等价于 gen_readme_table.py --check，但不修改 README。"""
        argv = sys.argv
        sys.argv = ["gen_readme_table.py", "--check"]
        try:
            self.assertEqual(self.m.main(), 0, "README 汇总表与数据不一致，请重新生成")
        finally:
            sys.argv = argv


class TestPublishedDocs(unittest.TestCase):
    """防止出现线上死链：站点引用的 docs/ 页面必须真实存在且未被 .gitignore 忽略。"""

    REFERENCING_FILES = ["index.html", "detail.html", "sitemap.xml"]
    DOC_LINK = re.compile(r"docs/[\w./-]+\.html?")

    def test_referenced_docs_exist(self):
        refs = set()
        for name in self.REFERENCING_FILES:
            path = os.path.join(SITE_DIR, name)
            if not os.path.exists(path):
                continue
            with open(path, encoding="utf-8") as f:
                refs.update(self.DOC_LINK.findall(f.read()))
        self.assertTrue(refs, "未在站点文件中找到任何 docs 引用，测试本身可能失效")
        for ref in refs:
            self.assertTrue(os.path.exists(os.path.join(SITE_DIR, ref)),
                            f"{ref} 被站点引用但文件不存在（线上会 404）")

    def test_internal_docs_not_referenced(self):
        """site/docs/internal/ 已被 .gitignore 忽略，站点不得引用其中的文件。"""
        for name in self.REFERENCING_FILES:
            path = os.path.join(SITE_DIR, name)
            if not os.path.exists(path):
                continue
            with open(path, encoding="utf-8") as f:
                self.assertNotIn("site/docs/internal/", f.read(),
                                 f"{name} 引用了被忽略的 site/docs/internal/ 内容")

    def test_gitignore_does_not_ignore_published_docs(self):
        with open(os.path.join(BASE_DIR, ".gitignore"), encoding="utf-8") as f:
            gitignore = f.read()
        self.assertNotIn("docs/*", gitignore, "docs/* 会整体忽略发布页面，导致线上死链")
        self.assertIn("site/docs/internal/", gitignore)


class TestLayout(unittest.TestCase):
    """目录分层约定：data/ 只放源数据，site/generated/ 只放生成物。"""

    def test_data_dir_only_contains_source(self):
        entries = set(os.listdir(DATA_DIR))
        self.assertEqual(entries, {"products.json", "policies"},
                         f"data/ 应只含源数据，实际：{sorted(entries)}")

    def test_no_artifact_left_in_data_or_assets(self):
        for stale in ["bundle.json", "update_status.json", "snapshots", "change_reports"]:
            self.assertFalse(os.path.exists(os.path.join(DATA_DIR, stale)),
                             f"site/data/{stale} 已迁至 site/generated/，不应残留")
        self.assertFalse(os.path.exists(os.path.join(BASE_DIR, "assets")),
                         "assets/ 已合并进 site/generated/，不应残留")

    def test_app_js_reads_from_generated(self):
        """app.js 里的路径是相对站点根的，即 site/generated/... """
        with open(os.path.join(SITE_DIR, "js", "app.js"), encoding="utf-8") as f:
            app = f.read()
        self.assertIn("generated/bundle.json", app)
        self.assertIn("generated/update_status.json", app)
        self.assertIn("generated/monitor_health.json", app)
        self.assertNotIn("data/bundle.json", app)

    def test_home_table_passes_version_objects_to_train_cell(self):
        """回归：trainCell 读取 v.training_status，曾误传布尔值
        （toc && toc.used_for_training），导致主表两列全部显示"未明确"。"""
        with open(os.path.join(SITE_DIR, "js", "app.js"), encoding="utf-8") as f:
            app = f.read()
        self.assertNotIn("trainCell(toc && toc.used_for_training)", app)
        self.assertNotIn("trainCell(tob && tob.used_for_training)", app)
        self.assertIn("trainCell(v)", app)  # versionCell 内部按版本对象渲染
        self.assertIn("versionCell(toc)", app)
        self.assertIn("versionCell(tob)", app)

    def test_desktop_table_header_sticks_below_topbar(self):
        """回归：.table-wrapper 的 overflow-x 会让表头 sticky 失效。

        桌面必须放开 overflow，并把表头吸附在 56px 固定顶栏下方；
        否则 48 行滚到后面就看不到列名。
        """
        with open(os.path.join(SITE_DIR, "css", "style.css"), encoding="utf-8") as f:
            css = f.read()
        match = re.search(r"@media \(min-width: 769px\) \{(.*?)\n\}", css, re.S)
        self.assertIsNotNone(match, "缺少桌面端表头吸附的媒体查询")
        block = match.group(1)
        self.assertIn(".table-wrapper { overflow: visible; }", block)
        self.assertIn("#compareTable thead th { top: 56px; }", block)

    def test_mobile_table_renders_as_cards(self):
        """窄屏不再横向滚动找列：表格改为卡片，每个单元格带列名。"""
        with open(os.path.join(SITE_DIR, "js", "app.js"), encoding="utf-8") as f:
            app = f.read()
        self.assertIn('data-label="个人版"', app)
        self.assertIn('data-label="企业版"', app)
        self.assertNotIn('data-label="个人版风险"', app, "风险不应再单独占一列")
        with open(os.path.join(SITE_DIR, "css", "style.css"), encoding="utf-8") as f:
            css = f.read()
        match = re.search(r"@media \(max-width: 640px\) \{(.*?)\n\}", css, re.S)
        self.assertIsNotNone(match, "缺少窄屏卡片布局的媒体查询")
        block = match.group(1)
        self.assertIn("#compareTable thead { display: none; }", block)
        self.assertIn("content: attr(data-label)", block)

    def test_group_rows_are_keyboard_operable(self):
        """厂商分组行必须可聚焦、可键盘折叠，并同步 aria-expanded。"""
        with open(os.path.join(SITE_DIR, "js", "app.js"), encoding="utf-8") as f:
            app = f.read()
        self.assertIn('tabindex="0" role="button" aria-expanded="', app)
        self.assertIn('row.setAttribute("aria-expanded"', app)
        self.assertIn('e.target.closest("tr.group-row")', app)

    def test_empty_state_has_result_count_and_clear_filters(self):
        """筛选无结果时要说明条数并提供一键清除，避免被误认为数据缺失。"""
        with open(os.path.join(SITE_DIR, "js", "app.js"), encoding="utf-8") as f:
            app = f.read()
        for needle in ("resultCount", "clearFilters", "清除全部筛选"):
            self.assertIn(needle, app)
        with open(os.path.join(SITE_DIR, "index.html"), encoding="utf-8") as f:
            html = f.read()
        self.assertIn('id="resultCount"', html)

    def test_verified_date_is_derived_from_product_last_verified(self):
        """首页核实日期不能再读 meta.last_updated（会停留在旧日期）。

        bundle 白名单必须带上 last_verified，否则首页取不到字段。
        """
        with open(os.path.join(SITE_DIR, "js", "app.js"), encoding="utf-8") as f:
            app = f.read()
        self.assertIn('p.last_verified', app)
        self.assertIn("stat-num-date", app)
        bundle_module = load_script("gen_data_bundle")
        self.assertIn("last_verified", bundle_module.BUNDLE_TOP_FIELDS)
        bundle = load_json(os.path.join(SITE_DIR, "generated", "bundle.json"))
        missing = [p["id"] for p in bundle["policies"] if not p.get("last_verified")]
        self.assertEqual(missing, [], "bundle 缺少 last_verified 字段")

    def test_detail_tabs_expose_aria_roles(self):
        with open(os.path.join(SITE_DIR, "detail.html"), encoding="utf-8") as f:
            html = f.read()
        for needle in ('role="tablist"', 'role="tab"', 'role="tabpanel"', 'aria-selected'):
            self.assertIn(needle, html)
        with open(os.path.join(SITE_DIR, "js", "detail.js"), encoding="utf-8") as f:
            js = f.read()
        self.assertIn('setAttribute("aria-selected"', js)
        self.assertIn('"ArrowRight"', js)

    def test_tertiary_text_meets_wcag_aa(self):
        """--text-tertiary 用于统计标签、页脚等小字，对比度须 >= 4.5:1。"""
        with open(os.path.join(SITE_DIR, "css", "style.css"), encoding="utf-8") as f:
            css = f.read()
        fg = re.search(r"--text-tertiary:\s*#([0-9a-fA-F]{6})", css).group(1)
        bg = re.search(r"--bg:\s*#([0-9a-fA-F]{6})", css).group(1)

        def luminance(hex_color):
            channels = [int(hex_color[i:i + 2], 16) / 255 for i in (0, 2, 4)]
            linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
                      for c in channels]
            return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]

        hi, lo = sorted([luminance(fg), luminance(bg)], reverse=True)
        ratio = (hi + 0.05) / (lo + 0.05)
        self.assertGreaterEqual(ratio, 4.5, f"--text-tertiary 对比度仅 {ratio:.2f}:1")

    def test_light_theme_toggle_is_wired_on_main_pages(self):
        """明亮主题：CSS 提供 token，页面提供切换按钮，theme.js 必须先于样式表执行。"""
        with open(os.path.join(SITE_DIR, "css", "style.css"), encoding="utf-8") as f:
            css = f.read()
        self.assertIn('html[data-theme="light"]', css)
        self.assertIn("color-scheme: light", css)

        for page in ("index.html", "detail.html",
                     os.path.join("docs", "methodology.html")):
            with open(os.path.join(SITE_DIR, page), encoding="utf-8") as f:
                html = f.read()
            self.assertIn("data-theme-toggle", html, f"{page} 缺少主题切换按钮")
            self.assertIn("theme.js", html, f"{page} 未加载 theme.js")
            self.assertLess(html.index("theme.js"), html.index("css/style.css"),
                            f"{page} 的 theme.js 必须在样式表之前，避免主题闪烁")

        with open(os.path.join(SITE_DIR, "js", "theme.js"), encoding="utf-8") as f:
            js = f.read()
        for needle in ("localStorage.getItem", "localStorage.setItem", "data-theme"):
            self.assertIn(needle, js, f"theme.js 缺少：{needle}")
        # 未存过偏好时默认明亮：只有显式选过 dark 才保持暗色
        self.assertIn('storedTheme() === "dark" ? "dark" : "light"', js,
                      "theme.js 应在无偏好时默认使用明亮主题")

        # 亮色 Hero 渐变必须用 background-image：background 简写会重置
        # background-clip: text，整个标题会变成一块纯色块。
        accent = re.search(
            r'html\[data-theme="light"\] \.hero-title-accent\s*\{(.*?)\}', css, re.S)
        self.assertIsNotNone(accent, "缺少亮色 Hero 渐变覆盖")
        self.assertRegex(accent.group(1), r"background-image\s*:")
        self.assertNotRegex(accent.group(1), r"background\s*:",
                            "不要用 background 简写，会覆盖 background-clip: text")

    def test_compare_table_merges_training_and_risk_into_two_columns(self):
        """个人版/企业版各一列：训练结论与风险等级在同一单元格内展示。"""
        with open(os.path.join(SITE_DIR, "js", "app.js"), encoding="utf-8") as f:
            app = f.read()
        self.assertIn("function versionCell(", app)
        self.assertIn("trainCell(v) + riskMini(v)", app)
        self.assertIn('<td colspan="3"', app)
        self.assertNotIn('<td colspan="5"', app)
        # 风险展示完整等级文案，不再用「🔴 高」这类缩写/emoji
        self.assertIn("PT.RISK_LABELS[v.risk_level]", app)
        for emoji in ("🟢", "🟡", "🔴"):
            self.assertNotIn(emoji, app)

        with open(os.path.join(SITE_DIR, "index.html"), encoding="utf-8") as f:
            html = f.read()
        self.assertIn("<th>个人版</th>", html)
        self.assertIn("<th>企业版</th>", html)
        self.assertNotIn("<th>个人版训练</th>", html)
        for level in ("低风险", "中风险", "高风险"):
            self.assertIn(f">{level}</button>", html)

        with open(os.path.join(SITE_DIR, "css", "style.css"), encoding="utf-8") as f:
            css = f.read()
        self.assertIn(".version-cell", css)
        self.assertIn(".risk-mini.green", css)
        self.assertIn(".version-cell .risk-mini .risk-dot", css)

    def test_light_theme_colors_meet_wcag_aa(self):
        """亮色 token 的正文与信号色在白底/浅灰底上须保持 >= 4.5:1。"""
        with open(os.path.join(SITE_DIR, "css", "style.css"), encoding="utf-8") as f:
            css = f.read()
        block = re.search(r'html\[data-theme="light"\]\s*\{(.*?)\n\}', css, re.S).group(1)

        def token(name):
            return re.search(rf"--{name}:\s*#([0-9a-fA-F]{{6}})", block).group(1)

        def luminance(hex_color):
            channels = [int(hex_color[i:i + 2], 16) / 255 for i in (0, 2, 4)]
            linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
                      for c in channels]
            return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]

        def contrast(fg, bg):
            hi, lo = sorted([luminance(fg), luminance(bg)], reverse=True)
            return (hi + 0.05) / (lo + 0.05)

        backgrounds = [token("bg"), token("bg-card")]
        for name in ("text-tertiary", "green", "yellow", "red"):
            for bg in backgrounds:
                ratio = contrast(token(name), bg)
                self.assertGreaterEqual(
                    ratio, 4.5, f"亮色 --{name} 在 #{bg} 上对比度仅 {ratio:.2f}:1")

    def test_compare_table_layout_is_stable_when_detail_row_opens(self):
        """展开行是 colspan=3 的内容；表格若用 auto 布局会反过来挤动列宽。"""
        with open(os.path.join(SITE_DIR, "css", "style.css"), encoding="utf-8") as f:
            css = f.read()
        self.assertIn("table-layout: fixed", css)
        for width in ("width: 34%", "width: 33%"):
            self.assertIn(width, css)

    def test_detail_page_supports_static_entry_and_deep_links(self):
        """详情页既支持 p/{id}.html 静态入口，也保留旧 ?id= 入口；
        ?tab= 可深链到指定版本，切换时同步地址栏。"""
        with open(os.path.join(SITE_DIR, "detail.html"), encoding="utf-8") as f:
            html = f.read()
        self.assertIn('id="detailNav"', html)
        self.assertIn('aria-label="产品导航"', html)
        with open(os.path.join(SITE_DIR, "js", "detail.js"), encoding="utf-8") as f:
            js = f.read()
        for needle in ("data-product-id", 'getQueryParam("tab")',
                       "history.replaceState", "renderNav"):
            self.assertIn(needle, js, f"detail.js 缺少：{needle}")

    def test_ambient_glow_has_no_large_blur(self):
        """3 个 500px 光晕曾用 filter: blur(120px)，移动端持续合成开销高。
        改用 radial-gradient 的天然柔边，并在窄屏少画一层。"""
        with open(os.path.join(SITE_DIR, "css", "style.css"), encoding="utf-8") as f:
            css = f.read()
        glow_block = re.search(r"\.glow\s*\{[^}]*\}", css)
        self.assertIsNotNone(glow_block, "缺少 .glow 样式")
        self.assertNotIn("filter: blur", glow_block.group(0))
        self.assertIn(".glow-c { display: none; }", css)
        self.assertIn("backdrop-filter: none", css)

    def test_monitor_health_queue_is_tracked_and_consistent(self):
        """健康队列必须入库（首页直接读取），且与 update_status.json 里的 health 对得上。"""
        health_path = os.path.join(SITE_DIR, "generated", "monitor_health.json")
        self.assertTrue(os.path.exists(health_path), "缺少 site/generated/monitor_health.json")
        with open(os.path.join(BASE_DIR, ".gitignore"), encoding="utf-8") as f:
            self.assertNotIn("monitor_health.json", f.read())
        health = load_json(health_path)
        self.assertIsInstance(health.get("items"), dict)

        status = load_json(os.path.join(SITE_DIR, "generated", "update_status.json"))
        expected = set()
        for pid, info in (status.get("products") or {}).items():
            for key, target in (info.get("targets") or {}).items():
                if target.get("health") in ("degraded", "no_baseline", "blocked"):
                    expected.add(f"{pid}:{key}")
        self.assertEqual(set(health["items"]), expected,
                         "健康队列与 update_status.json 的 health 字段不一致")
        for pk, item in health["items"].items():
            self.assertIn(item.get("health"), ("degraded", "no_baseline", "blocked"))
            self.assertTrue(item.get("next_action"), f"{pk} 缺少处置建议")
            self.assertIn("first_seen", item)
            self.assertIn("consecutive_runs", item)


    def test_health_details_are_rendered_and_escaped(self):
        """抓取降级明细必须真的渲染出来（而不是只读文件不展示），
        且所有插入 HTML 的字段都要走转义/URL 白名单。"""
        with open(os.path.join(SITE_DIR, "js", "app.js"), encoding="utf-8") as f:
            app = f.read()
        for needle in ("monitor-health", "healthItems", "last_good_at",
                       "next_action", "PT.safeUrl", "PT.escapeHtml"):
            self.assertIn(needle, app, f"app.js 缺少健康明细相关代码：{needle}")
        with open(os.path.join(SITE_DIR, "css", "style.css"), encoding="utf-8") as f:
            css = f.read()
        self.assertIn(".monitor-health", css)
        self.assertIn(".health-tag", css)

    def test_detail_page_renders_monitor_health_warnings(self):
        with open(os.path.join(SITE_DIR, "detail.html"), encoding="utf-8") as f:
            html = f.read()
        with open(os.path.join(SITE_DIR, "js", "detail.js"), encoding="utf-8") as f:
            js = f.read()
        self.assertIn('id="monitorHealthCard"', html)
        for needle in ("generated/monitor_health.json", "renderMonitorHealth",
                       "generated/update_status.json", "上次成功抓取"):
            self.assertIn(needle, js)

    def test_detail_shows_version_verification_date_and_unknown_deidentification(self):
        with open(os.path.join(SITE_DIR, "js", "detail.js"), encoding="utf-8") as f:
            js = f.read()
        self.assertIn("本版本核实日期", js)
        self.assertIn("version.last_verified", js)
        self.assertIn("未证明（非明确否定）", js)

    def test_home_stats_explain_training_and_verification_coverage(self):
        with open(os.path.join(SITE_DIR, "index.html"), encoding="utf-8") as f:
            html = f.read()
        with open(os.path.join(SITE_DIR, "js", "app.js"), encoding="utf-8") as f:
            app = f.read()
        self.assertIn("使用/疑似用于训练", html)
        self.assertIn("最新人工核实", html)
        self.assertIn("近 30 天人工核实覆盖", app)
        self.assertIn("skipped_this_run", app)
        self.assertIn("个目标本轮未检查", app)
        self.assertIn("本地目标未在 CI 检查", app)

    def test_home_banner_separates_last_run_from_current_queue(self):
        """last_run 是监控轮次时间，人工核实不改它；文案要区分当前队列与最近核实时间。"""
        with open(os.path.join(SITE_DIR, "js", "app.js"), encoding="utf-8") as f:
            app = f.read()
        self.assertIn("当前无待核实变更", app)
        self.assertIn("最近核实", app)
        self.assertIn("resolved_at", app)
        self.assertNotIn("未检测到政策变更", app)

    def test_dynamic_json_fetches_bypass_browser_cache(self):
        with open(os.path.join(SITE_DIR, "js", "app.js"), encoding="utf-8") as f:
            app = f.read()
        with open(os.path.join(SITE_DIR, "js", "detail.js"), encoding="utf-8") as f:
            detail = f.read()
        self.assertIn('fetch(url, { cache: "no-store" })', app)
        self.assertGreaterEqual(detail.count('{ cache: "no-store" }'), 5)

    def test_generated_docs_remove_raw_script_and_unsafe_links(self):
        module = load_script("gen_docs")
        rendered = module.render_markdown(
            "<script>window.bad=1</script>\n\n"
            "[bad](javascript:alert(1))\n\n正文"
        )
        self.assertNotIn("<script", rendered)
        self.assertNotIn("javascript:", rendered)
        self.assertIn("正文", rendered)

    def test_site_dir_is_the_publish_root(self):
        """部署工作流发布 site/，站点根文件必须都在其下，URL 才不会变。"""
        for required in ["index.html", "detail.html", "404.html", "robots.txt",
                         "sitemap.xml", ".nojekyll", "css", "js", "data", "generated"]:
            self.assertTrue(os.path.exists(os.path.join(SITE_DIR, required)),
                            f"site/{required} 缺失——部署后对应 URL 会 404")


class _FakeResponse:
    """模仿 requests.Response 的最小实现：只需 headers / encoding / apparent_encoding / text。"""

    def __init__(self, content_type, body_bytes, encoding="ISO-8859-1", apparent="utf-8"):
        self.headers = {"Content-Type": content_type}
        self.content = body_bytes
        self.encoding = encoding
        self.apparent_encoding = apparent

    @property
    def text(self):
        return self.content.decode(self.encoding, errors="replace")


try:
    CHECK_UPDATES = load_script("check_updates")
except ModuleNotFoundError:  # 未安装 requests（CI 会装）
    CHECK_UPDATES = None

POLICY_VERIFY_PATH = os.path.join(
    BASE_DIR, "skills", "policy-change-verify", "scripts", "policy_verify.py"
)
_policy_verify_spec = importlib.util.spec_from_file_location("policy_verify", POLICY_VERIFY_PATH)
POLICY_VERIFY = importlib.util.module_from_spec(_policy_verify_spec)
_policy_verify_spec.loader.exec_module(POLICY_VERIFY)


@unittest.skipIf(CHECK_UPDATES is None, "需要 requests 才能加载 check_updates.py")
class TestResponseDecoding(unittest.TestCase):
    """中文页面不能被解成 mojibake——否则快照不可读、AI 变更分析失效。"""

    BODY = "用户协议 隐私政策".encode("utf-8")

    def test_no_charset_uses_apparent_encoding(self):
        resp = _FakeResponse("text/html", self.BODY)  # 未声明 charset，默认 latin-1
        self.assertIn("用户协议", CHECK_UPDATES.response_text(resp))
        self.assertNotIn("ç¨", CHECK_UPDATES.response_text(resp))

    def test_declared_utf8_is_left_alone(self):
        resp = _FakeResponse("text/html; charset=utf-8", self.BODY, encoding="utf-8")
        self.assertEqual(CHECK_UPDATES.response_text(resp), "用户协议 隐私政策")

    def test_pdf_snapshot_is_treated_as_missing_text_baseline(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "demo", "main")
            os.makedirs(path)
            with open(os.path.join(path, "latest.txt"), "w", encoding="utf-8") as f:
                f.write("%PDF-1.7\nnot extracted")
            with mock.patch.object(CHECK_UPDATES, "SNAPSHOTS_DIR", directory):
                self.assertIsNone(CHECK_UPDATES.load_baseline_text("demo", "main"))

    def test_invalid_utf8_snapshot_is_treated_as_missing_baseline(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "demo", "main")
            os.makedirs(path)
            with open(os.path.join(path, "latest.txt"), "wb") as f:
                f.write(b"\xff\xfe\x00")
            with mock.patch.object(CHECK_UPDATES, "SNAPSHOTS_DIR", directory):
                self.assertIsNone(CHECK_UPDATES.load_baseline_text("demo", "main"))

    def test_pdf_content_is_not_written_as_decoded_binary(self):
        resp = _FakeResponse("application/pdf", b"%PDF-1.7\ninvalid")
        with mock.patch.object(CHECK_UPDATES, "extract_pdf_text", return_value=""):
            self.assertEqual(CHECK_UPDATES.response_text(resp), "")

    def test_wrong_iso8859_declaration_is_repaired(self):
        resp = _FakeResponse("text/html; charset=ISO-8859-1", self.BODY)
        self.assertIn("用户协议", CHECK_UPDATES.response_text(resp))

    def test_main_content_is_preferred_over_navigation(self):
        raw = ("<html><body><nav>导航首页帮助</nav><main><p>用户内容用于训练的条款。</p>"
               "</main><footer>版权所有</footer></body></html>")
        text = CHECK_UPDATES.extract_text(raw)
        self.assertIn("用户内容用于训练的条款", text)
        self.assertNotIn("导航首页帮助", text)

    def test_long_number_in_policy_body_is_not_globally_removed(self):
        raw = "<html><body><main><p>政策编号 123456789012345678 的约定继续有效。</p></main></body></html>"
        text = CHECK_UPDATES.extract_text(raw)
        self.assertIn("123456789012345678", text)

    def test_anchor_early_in_body_does_not_truncate_legal_text(self):
        raw = ("<html><body><main><p>版权所有仍归用户。</p><p>训练和退出机制条款继续有效。</p>"
               "</main></body></html>")
        text = CHECK_UPDATES.extract_text(raw)
        self.assertIn("训练和退出机制条款继续有效", text)

    def test_language_dropdown_state_does_not_change_hash(self):
        """回归：chatgpt/tob 的语言下拉列表展开与否导致 15147 ↔ 15752 字波动，
        条款正文零差异。正文起始标记（Updated: YYYY年）之前的头部 UI 应被切掉。"""
        body = ("Updated: 2025年12月1日 生效日期：2026 年 1 月 1 日 "
                + "本协议约定了服务内容与数据使用。" * 400)
        collapsed = f"<html><body><main>OpenAI 服务协议 | OpenAI 输入语言 … {body}</main></body></html>"
        expanded = ("<html><body><main>OpenAI 服务协议 | OpenAI 输入语言 "
                    "English (United States) العربية ไทย 日本語 한국어 Português "
                    f"{body}</main></body></html>")
        text_collapsed = CHECK_UPDATES.extract_text(collapsed)
        text_expanded = CHECK_UPDATES.extract_text(expanded)
        self.assertNotEqual(collapsed, expanded, "两个样本应确实不同")
        self.assertEqual(
            CHECK_UPDATES.compute_text_hash(text_collapsed),
            CHECK_UPDATES.compute_text_hash(text_expanded))
        self.assertIn("本协议约定了服务内容", text_expanded)

    def test_lead_in_marker_keeps_chinese_title_and_update_date(self):
        """回归：曾把中文"生效日期："也当正文起始标记，导致腾讯系协议页开头的
        「文档标题 + 更新日期」被切掉（tencent-yuanbao 少 26 字符、ima 少 62、
        yuanqi 少 28）——这些字段是政策版本标识，必须保留。"""
        raw = ("<html><body><main>元宝用户服务协议 更新日期： 2025-12-06 "
               "生效日期： 2025-12-13 导言 1.关于本服务 2.账号注册与管理"
               + "本协议条款内容。" * 200 + "</main></body></html>")
        text = CHECK_UPDATES.extract_text(raw)
        self.assertIn("元宝用户服务协议", text)
        self.assertIn("更新日期： 2025-12-06", text)
        self.assertIn("导言", text)

    def test_guided_tour_overlay_does_not_change_hash(self):
        """回归：火山方舟文档站的新手引导浮层（我知道了 不再提醒）显示与否
        导致 doubao-api 11564 ↔ 11593 字波动。"""
        body = "火山方舟模型服务协议。" * 300
        with_overlay = f"<html><body><main>我知道了 不再提醒 {body}</main></body></html>"
        without = f"<html><body><main>{body}</main></body></html>"
        self.assertEqual(
            CHECK_UPDATES.compute_text_hash(CHECK_UPDATES.extract_text(with_overlay)),
            CHECK_UPDATES.compute_text_hash(CHECK_UPDATES.extract_text(without)))

    def test_lead_in_marker_guard_still_protects_late_mentions(self):
        """位置护栏：正文深处才出现"生效日期"时不得截断其前内容。"""
        body = "训练与数据使用条款继续有效。" * 100
        raw = f"<html><body><main>{body} 生效日期：2026 年 1 月 1 日</main></body></html>"
        text = CHECK_UPDATES.extract_text(raw)
        self.assertIn("训练与数据使用条款继续有效", text[:200])

    def test_dynamic_update_timestamp_does_not_change_hash(self):
        """回归：阿里云帮助中心标题旁的"更新时间：2026-09-10 15:03:51"含时分秒，
        每次页面重新发布都变（实测 15:03:51 → 07:03:51），正文零差异却误报 changed。
        火山方舟协议页文末的"最近更新时间：2026.09.18 14:35:02"是点号分隔，同属此类。"""
        body = "隐私与安全 说明 我们如何处理您的数据。" * 200
        labels = ["更新时间：", "最近更新时间：", "更新于", "最后更新时间：",
                  "最后更新时间 (UTC)：", "最后更新时间（UTC）：",
                  "Last updated:", "Updated at:"]
        stamps = ["2026-09-10 15:03:51", "2026-09-10 07:03:51", "2026-09-12",
                  "2026年9月10日 15:03", "2026/09/10 15:03:51",
                  "2026.09.18 14:35:02"]
        baseline = CHECK_UPDATES.compute_text_hash(
            CHECK_UPDATES.extract_text(f"<html><body><main>{body}</main></body></html>"))
        for label in labels:
            for stamp in stamps:
                raw = (f"<html><body><main>{body}{label}{stamp}</main></body></html>")
                self.assertEqual(
                    CHECK_UPDATES.compute_text_hash(CHECK_UPDATES.extract_text(raw)),
                    baseline,
                    f"{label}{stamp} 未被剥离")

    def test_wait_until_text_stable_stops_when_growth_ceases(self):
        """分批注入的文档站必须等到"长度不再增长"再取文，
        否则会稳定地停在半截内容上（看起来从未变化，实则漏掉后半段条款）。"""
        class FakePage:
            def __init__(self, series):
                self.series = series
                self.calls = 0
                self.waits = 0

            def wait_for_timeout(self, ms):
                self.waits += 1

            def evaluate(self, js, sel=None):
                value = self.series[min(self.calls, len(self.series) - 1)]
                self.calls += 1
                return value

        # 仍在快速增长时不该提前返回
        growing = FakePage([1000, 5000, 20000, 60000])
        self.assertEqual(
            CHECK_UPDATES.wait_until_text_stable(growing, None, 0, max_rounds=4), 60000)
        # 稳定后立刻收敛，不必跑满 max_rounds
        stable = FakePage([1000, 1000, 1000, 1000, 1000])
        self.assertEqual(
            CHECK_UPDATES.wait_until_text_stable(stable, None, 0, max_rounds=40), 1000)
        self.assertLess(stable.waits, 10, "长度稳定后应尽快退出")
        # 全程为 0（挑战页）不应死等
        empty = FakePage([0, 0, 0])
        self.assertEqual(
            CHECK_UPDATES.wait_until_text_stable(empty, None, 0, max_rounds=5), 0)

    def test_measure_rendered_text_uses_selector_and_longest_match(self):
        """按实际取文容器测长度、且多个匹配取最长——与 extract_text 一致。"""
        class FakePage:
            def __init__(self, value):
                self.value = value

            def evaluate(self, js, sel=None):
                self.seen_selector = sel
                return self.value

        page = FakePage(1234)
        self.assertEqual(CHECK_UPDATES.measure_rendered_text(page, "#app-content"), 1234)
        self.assertEqual(page.seen_selector, "#app-content")
        self.assertEqual(CHECK_UPDATES.measure_rendered_text(page, None), 1234)
        self.assertIsNone(page.seen_selector)
        # evaluate 抛异常时返回 0，不能让整次抓取失败
        class Broken:
            def evaluate(self, js, sel=None):
                raise RuntimeError("navigation destroyed")
        self.assertEqual(CHECK_UPDATES.measure_rendered_text(Broken(), "#x"), 0)

    def test_legal_dates_in_body_are_preserved(self):
        """去噪只针对带标签的元信息，条款里的日期必须原样保留。"""
        for sentence in ("本政策自2026年1月1日起施行。",
                         "最后更新时间为2025年12月1日。",
                         "数据留存期限为180天。"):
            raw = f"<html><body><main>{sentence}</main></body></html>"
            self.assertIn(sentence, CHECK_UPDATES.extract_text(raw))

    def test_help_center_feedback_ui_does_not_change_hash(self):
        """回归：Google 帮助中心文末"该内容对您有帮助吗？"反馈区渲染时机不定
        （gemini/tob 实测 +22 字符），它是文末 UI，从该锚点起整体剔除。"""
        body = "最后更新时间 (UTC)：2026-09-26。 " + "条款正文内容。" * 300
        with_feedback = f"<html><body><main>{body} 该内容对您有帮助吗？ 有用 无用</main></body></html>"
        without = f"<html><body><main>{body}</main></body></html>"
        self.assertEqual(
            CHECK_UPDATES.compute_text_hash(CHECK_UPDATES.extract_text(with_feedback)),
            CHECK_UPDATES.compute_text_hash(CHECK_UPDATES.extract_text(without)))

    def test_hash_scheme_covers_extractor_variant(self):
        """哈希方案必须带提取器标识：bs4 与正则回退剥离的标签不同，
        若共用 scheme，一旦依赖缺失就会全库哈希漂移 → 批量误报。"""
        self.assertTrue(CHECK_UPDATES.HASH_SCHEME.startswith("text-v6-"))
        self.assertIn(CHECK_UPDATES.EXTRACTOR, CHECK_UPDATES.HASH_SCHEME)
        self.assertIn(CHECK_UPDATES.EXTRACTOR, ("bs4", "regex"))

    def test_min_body_chars_threshold_exists(self):
        """空壳正文（SPA 只返回标题）不能建基线，否则监控空转。"""
        self.assertIsInstance(CHECK_UPDATES.MIN_BODY_CHARS, int)
        self.assertGreaterEqual(CHECK_UPDATES.MIN_BODY_CHARS, 200)

    def test_304_without_baseline_is_not_accepted(self):
        response = _FakeResponse("text/html; charset=utf-8", b"unused", encoding="utf-8")
        previous = {
            "url": "https://example.com/policy",
            "hash_scheme": CHECK_UPDATES.HASH_SCHEME,
            "current_hash": "old",
            "content_etag": "old-etag",
        }
        with mock.patch.object(CHECK_UPDATES, "load_baseline_text", return_value=None):
            with mock.patch.object(CHECK_UPDATES, "fetch_with_retry", return_value=(response, True)):
                result = CHECK_UPDATES.check_target(
                    "demo", "Demo", "main", "https://example.com/policy", previous, 1
                )
        self.assertEqual(result["status"], "suspicious")
        self.assertIsNone(result["current_hash"])

    def test_missing_baseline_disables_conditional_headers(self):
        body = ("<html><body><main>" + "政策正文用于测试训练、退出和留存。" * 40 +
                "</main></body></html>").encode("utf-8")
        response = _FakeResponse("text/html; charset=utf-8", body, encoding="utf-8")
        seen = {}

        def fake_fetch(url, etag, last_modified, timeout):
            seen["etag"] = etag
            seen["last_modified"] = last_modified
            return response, False

        previous = {
            "url": "https://example.com/policy",
            "hash_scheme": CHECK_UPDATES.HASH_SCHEME,
            "current_hash": "old",
            "content_etag": "old-etag",
        }
        with mock.patch.object(CHECK_UPDATES, "load_baseline_text", return_value=None):
            with mock.patch.object(CHECK_UPDATES, "fetch_with_retry", side_effect=fake_fetch):
                with mock.patch.object(CHECK_UPDATES, "save_snapshot") as save:
                    result = CHECK_UPDATES.check_target(
                        "demo", "Demo", "main", "https://example.com/policy", previous, 1
                    )
        self.assertIsNone(seen["etag"])
        self.assertIsNone(seen["last_modified"])
        self.assertEqual(result["status"], "suspicious")
        save.assert_called_once()

    def test_url_change_is_flagged_without_reusing_validators(self):
        body = ("<html><body><main>" + "新来源正文用于测试政策变化。" * 40 +
                "</main></body></html>").encode("utf-8")
        response = _FakeResponse("text/html; charset=utf-8", body, encoding="utf-8")
        seen = {}

        def fake_fetch(url, etag, last_modified, timeout):
            seen["etag"] = etag
            return response, False

        previous = {
            "url": "https://old.example.com/policy",
            "hash_scheme": CHECK_UPDATES.HASH_SCHEME,
            "current_hash": "old",
            "content_etag": "old-etag",
        }
        with mock.patch.object(CHECK_UPDATES, "load_baseline_text", return_value="旧正文"):
            with mock.patch.object(CHECK_UPDATES, "fetch_with_retry", side_effect=fake_fetch):
                with mock.patch.object(CHECK_UPDATES, "save_snapshot"):
                    result = CHECK_UPDATES.check_target(
                        "demo", "Demo", "main", "https://new.example.com/policy", previous, 1
                    )
        self.assertIsNone(seen["etag"])
        self.assertEqual(result["status"], "changed")

    def test_hash_scheme_change_rebuilds_snapshot_without_false_change(self):
        body = ("<html><body><main>" + "新提取器正文用于测试训练、退出和留存。" * 40 +
                "</main></body></html>").encode("utf-8")
        response = _FakeResponse("text/html; charset=utf-8", body, encoding="utf-8")
        previous = {
            "url": "https://example.com/policy",
            "hash_scheme": "old-scheme",
            "current_hash": "old",
            "content_etag": "old-etag",
        }
        baseline = CHECK_UPDATES.normalize_text(CHECK_UPDATES.extract_text(body.decode("utf-8")))
        with mock.patch.object(CHECK_UPDATES, "load_baseline_text", return_value=baseline):
            with mock.patch.object(CHECK_UPDATES, "fetch_with_retry", return_value=(response, False)):
                with mock.patch.object(CHECK_UPDATES, "save_snapshot") as save:
                    result = CHECK_UPDATES.check_target(
                        "demo", "Demo", "main", "https://example.com/policy", previous, 1
                    )
        self.assertEqual(result["status"], "ok")
        save.assert_called_once_with("demo", "main", mock.ANY, archived=False)


class TestFetchWithRetry(unittest.TestCase):
    """fetch_with_retry 的内部重试策略此前在测试里被整体 mock（测的是它
    成功/抛错之后的行为），429/Retry-After 与退避序列零覆盖——这些是与
    目标站点打交道的正确性关键，单独锁住。"""

    def _http_error(self, status, headers=None):
        resp = CHECK_UPDATES.requests.Response()
        resp.status_code = status
        resp.headers.update(headers or {})
        return CHECK_UPDATES.requests.exceptions.HTTPError(
            f"{status} Error", response=resp)

    def test_429_honors_retry_after_header(self):
        """429 且带 Retry-After 头：按头的秒数等待后重试，成功即返回。"""
        attempts = {"n": 0}

        def fake_fetch(url, etag, last_modified, timeout):
            attempts["n"] += 1
            if attempts["n"] == 1:
                raise self._http_error(429, {"Retry-After": "7"})
            return ("body", False)

        sleeps = []
        with mock.patch.object(CHECK_UPDATES, "fetch_url", side_effect=fake_fetch), \
             mock.patch.object(CHECK_UPDATES.time, "sleep", sleeps.append):
            result = CHECK_UPDATES.fetch_with_retry("https://example.com/policy",
                                                    None, None, 10)
        self.assertEqual(result, ("body", False))
        self.assertEqual(attempts["n"], 2)
        self.assertEqual(sleeps, [7])

    def test_429_without_retry_after_uses_backoff(self):
        def fake_fetch(url, etag, last_modified, timeout):
            raise self._http_error(429)

        sleeps = []
        with mock.patch.object(CHECK_UPDATES, "fetch_url", side_effect=fake_fetch), \
             mock.patch.object(CHECK_UPDATES.time, "sleep", sleeps.append):
            with self.assertRaises(CHECK_UPDATES.requests.exceptions.HTTPError):
                CHECK_UPDATES.fetch_with_retry("https://example.com/policy",
                                               None, None, 10)
        self.assertEqual(sleeps, [CHECK_UPDATES.RETRY_BACKOFF * 2,
                                  CHECK_UPDATES.RETRY_BACKOFF * 3])

    def test_non_429_http_error_not_retried(self):
        """403/500 等非 429 HTTP 错误不重试直接抛出（对反爬站点重试只会加剧）。"""
        attempts = {"n": 0}

        def fake_fetch(url, etag, last_modified, timeout):
            attempts["n"] += 1
            raise self._http_error(403)

        sleeps = []
        with mock.patch.object(CHECK_UPDATES, "fetch_url", side_effect=fake_fetch), \
             mock.patch.object(CHECK_UPDATES.time, "sleep", sleeps.append):
            with self.assertRaises(CHECK_UPDATES.requests.exceptions.HTTPError):
                CHECK_UPDATES.fetch_with_retry("https://example.com/policy",
                                               None, None, 10)
        self.assertEqual(attempts["n"], 1)
        self.assertEqual(sleeps, [])

    def test_network_errors_retry_linearly(self):
        """网络类错误按线性退避重试：间隔 = RETRY_BACKOFF × 尝试序号。
        此前 docstring 写的是"指数退避"，与实现不符，已按实现修正措辞。"""
        attempts = {"n": 0}

        def fake_fetch(url, etag, last_modified, timeout):
            attempts["n"] += 1
            if attempts["n"] <= 2:
                raise CHECK_UPDATES.requests.exceptions.ConnectTimeout("timed out")
            return ("body", False)

        sleeps = []
        with mock.patch.object(CHECK_UPDATES, "fetch_url", side_effect=fake_fetch), \
             mock.patch.object(CHECK_UPDATES.time, "sleep", sleeps.append):
            result = CHECK_UPDATES.fetch_with_retry("https://example.com/policy",
                                                    None, None, 10)
        self.assertEqual(result, ("body", False))
        self.assertEqual(sleeps, [CHECK_UPDATES.RETRY_BACKOFF, CHECK_UPDATES.RETRY_BACKOFF * 2])

    def test_redirect_hops_are_revalidated(self):
        """fetch_url 必须对每一跳重定向重跑 SSRF 校验——只校验首个 URL 时，
        公网站点 302 到内网地址就能绕过防护。"""
        resp = CHECK_UPDATES.requests.Response()
        resp.status_code = 301
        resp.headers["Location"] = "https://127.0.0.1/evil"
        resp.raw = io.BytesIO(b"")  # fetch_url 对重定向会 resp.close()，stub 需要可关闭的 raw
        with mock.patch.object(CHECK_UPDATES.requests, "get", return_value=resp), \
             mock.patch.object(CHECK_UPDATES, "safe_fetch_url", side_effect=[True, False]) as safety:
            with self.assertRaises(CHECK_UPDATES.requests.exceptions.InvalidURL):
                CHECK_UPDATES.fetch_url("https://example.com/policy", timeout=10)
        self.assertEqual(safety.call_count, 2)


class TestFeedGeneration(unittest.TestCase):
    """gen_feed.py：Atom 订阅源 = timeline（人工核实）+ 待核实队列（自动检测），
    按时间倒序合并；输出必须确定性，CI 用 --check 锁定入库版本最新。"""

    def setUp(self):
        self.feed = load_script("gen_feed")

    def test_feed_matches_current_data(self):
        old_argv = sys.argv
        try:
            sys.argv = ["gen_feed.py", "--check"]
            self.assertEqual(self.feed.main(), 0)
        finally:
            sys.argv = old_argv

    def test_merges_timeline_and_pending_sorted_desc(self):
        with tempfile.TemporaryDirectory() as directory:
            policies_dir = os.path.join(directory, "policies")
            os.makedirs(policies_dir)
            with open(os.path.join(policies_dir, "demo.json"), "w", encoding="utf-8") as f:
                json.dump({"name": "Demo 产品", "timeline": [
                    {"date": "2026-01-02", "event": "训练模式从加入式翻转为退出式。详情略"},
                ]}, f, ensure_ascii=False)
            pending_path = os.path.join(directory, "pending.json")
            with open(pending_path, "w", encoding="utf-8") as f:
                json.dump({"updated_at": "2026-01-04T09:00:00+08:00", "items": {
                    "demo:main": {
                        "pid": "demo", "key": "main", "name": "Demo 产品", "label": "主监控页",
                        "url": "https://example.com/p", "status": "changed",
                        "first_seen": "2026-01-03T09:00:00+08:00",
                        "last_seen": "2026-01-04T09:00:00+08:00",
                        "diff_preview": "-旧条款\n+新条款",
                    },
                }}, f, ensure_ascii=False)
            with mock.patch.object(self.feed, "POLICIES_DIR", policies_dir), \
                 mock.patch.object(self.feed, "PENDING_FILE", pending_path):
                xml = self.feed.build_feed_xml()
        self.assertIn("<feed xmlns=", xml)
        self.assertIn("训练模式从加入式翻转为退出式", xml)
        self.assertIn("待核实：Demo 产品（主监控页）", xml)
        self.assertIn("-旧条款", xml)
        # 时间统一为 RFC3339：纯日期按北京时间补 00:00，naive 不出现
        self.assertIn("2026-01-02T00:00:00+08:00", xml)
        self.assertNotIn("<updated>2026-01-02</updated>", xml)
        # 倒序：更新的待核实条目在 timeline 之前；feed updated = 最新条目时间
        self.assertLess(xml.index("待核实：Demo 产品"), xml.index("训练模式从加入式"))
        self.assertIn("<updated>2026-01-04T09:00:00+08:00</updated>",
                      xml.split("<entry>", 1)[0])

    def test_pending_entry_id_binds_first_seen(self):
        """last_seen 每轮监控都会刷新，entry id 若绑定它会导致同一未核实变更
        每周重复推送；id 必须绑定首次检测时间，核实出队后自然消失。"""
        base_item = {
            "pid": "demo", "key": "main", "name": "Demo", "label": "主监控页",
            "url": "https://example.com/p", "status": "changed",
            "first_seen": "2026-01-03T09:00:00+08:00",
            "diff_preview": "-x\n+y",
        }
        with tempfile.TemporaryDirectory() as directory:
            pending_path = os.path.join(directory, "pending.json")
            ids = {}
            with mock.patch.object(self.feed, "PENDING_FILE", pending_path):
                for last_seen in ("2026-01-04T09:00:00+08:00", "2026-01-11T09:00:00+08:00"):
                    item = dict(base_item, last_seen=last_seen)
                    with open(pending_path, "w", encoding="utf-8") as f:
                        json.dump({"updated_at": last_seen, "items": {"demo:main": item}}, f)
                    ids[last_seen] = re.search(r"<id>([^']+?)</id>",
                                               self.feed.build_feed_xml()).group(1)
        self.assertEqual(ids["2026-01-04T09:00:00+08:00"],
                         ids["2026-01-11T09:00:00+08:00"])

    def test_xml_escaping(self):
        with tempfile.TemporaryDirectory() as directory:
            policies_dir = os.path.join(directory, "policies")
            os.makedirs(policies_dir)
            with open(os.path.join(policies_dir, "demo.json"), "w", encoding="utf-8") as f:
                json.dump({"name": "A<B>产品", "timeline": [
                    {"date": "2026-01-02", "event": "条款含 <tag> & \"引号\""},
                ]}, f, ensure_ascii=False)
            pending_path = os.path.join(directory, "pending.json")
            with open(pending_path, "w", encoding="utf-8") as f:
                json.dump({"updated_at": "", "items": {}}, f, ensure_ascii=False)
            with mock.patch.object(self.feed, "POLICIES_DIR", policies_dir), \
                 mock.patch.object(self.feed, "PENDING_FILE", pending_path):
                xml = self.feed.build_feed_xml()
        self.assertNotIn("<tag>", xml)
        self.assertIn("&lt;tag&gt;", xml)
        self.assertIn("&amp;", xml)


class TestNotifyWebhook(unittest.TestCase):
    """notify_webhook.py：平台 payload 适配与消息组装（纯函数不联网），
    由 monitor.yml 在监控轮后调用，配置 Secrets 后自动生效。"""

    def setUp(self):
        self.mod = load_script("notify_webhook")

    def test_collect_changed(self):
        status = {"products": {
            "demo": {"name": "Demo", "status": "changed", "targets": {
                "main": {"status": "changed", "url": "https://x/main"},
                "toc": {"status": "ok"},
            }},
            "other": {"status": "ok", "targets": {"main": {"status": "ok"}}},
        }}
        changed = self.mod.collect_changed(status)
        self.assertEqual([(c["pid"], c["key"]) for c in changed], [("demo", "main")])

    def test_build_text_lists_targets_and_truncates_diff(self):
        changed = [{"pid": "demo", "key": "main", "name": "Demo",
                    "label": "主监控页", "url": "https://x"}]
        previews = {"demo:main": "\n".join(f"line{i}" for i in range(20))}
        text = self.mod.build_text(changed, previews, 3)
        self.assertIn("Demo（主监控页）", text)
        self.assertIn("https://x", text)
        self.assertIn("line5", text)
        self.assertNotIn("line6", text)
        self.assertIn("待核实队列 3 项", text)

    def test_build_payload_platform_formats(self):
        mod = self.mod
        self.assertEqual(mod.build_payload("hi", "feishu"),
                         {"msg_type": "text", "content": {"text": "hi"}})
        self.assertEqual(mod.build_payload("hi", "dingtalk"),
                         {"msgtype": "text", "text": {"content": "hi"}})
        self.assertEqual(mod.build_payload("hi", "telegram", "42"),
                         {"chat_id": "42", "text": "hi"})
        self.assertEqual(mod.build_payload("hi", "generic"), {"text": "hi"})

    def test_platform_ok(self):
        self.assertFalse(self.mod.platform_ok({"errcode": 310000}))   # 钉钉业务失败
        self.assertFalse(self.mod.platform_ok({"code": 19021}))       # 飞书业务失败
        self.assertFalse(self.mod.platform_ok({"ok": False}))         # telegram 失败
        self.assertTrue(self.mod.platform_ok({"errcode": 0}))
        self.assertTrue(self.mod.platform_ok({"ok": True, "result": {}}))
        self.assertTrue(self.mod.platform_ok(None))  # 非 JSON 响应交给 HTTP 状态码

    def test_main_without_webhook_url_is_silent_success(self):
        """未配置通知端点不是错误：CI 未配 Secrets 时该 step 不应报错。"""
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual(self.mod.main(), 0)

    def test_redact_secrets_removes_bot_tokens_and_query_secrets(self):
        text = "failed for https://api.telegram.org/bot123456:SECRET/sendMessage?token=abc&key=def"
        redacted = self.mod.redact_secrets(text)
        self.assertNotIn("123456:SECRET", redacted)
        self.assertNotIn("token=abc", redacted)
        self.assertNotIn("key=def", redacted)

    def test_status_is_fresh_rejects_previous_run(self):
        status = {"meta": {"last_run": "2026-11-23T16:46:21+08:00"}}
        with mock.patch.dict(os.environ, {"MONITOR_STARTED_AT": "2026-11-23T16:47:00+08:00"}):
            self.assertFalse(self.mod.status_is_fresh(status))
        with mock.patch.dict(os.environ, {"MONITOR_STARTED_AT": "2026-11-23T16:46:00+08:00"}):
            self.assertTrue(self.mod.status_is_fresh(status))

    def test_main_skips_stale_status_without_posting(self):
        with tempfile.TemporaryDirectory() as directory:
            status_path = os.path.join(directory, "status.json")
            with open(status_path, "w", encoding="utf-8") as f:
                json.dump({"meta": {"last_run": "2026-11-23T16:46:21+08:00"},
                           "products": {"demo": {"name": "Demo", "targets": {
                               "main": {"status": "changed", "url": "https://x/main"},
                           }}}}, f)
            with mock.patch.dict(os.environ, {
                    "WEBHOOK_URL": "https://hook.example/x",
                    "MONITOR_STARTED_AT": "2026-11-23T16:47:00+08:00"}), \
                    mock.patch.object(self.mod, "STATUS_FILE", status_path), \
                    mock.patch.object(self.mod.requests, "post") as post:
                self.assertEqual(self.mod.main(), 0)
            post.assert_not_called()

    def test_main_posts_platform_payload(self):
        with tempfile.TemporaryDirectory() as directory:
            status_path = os.path.join(directory, "status.json")
            with open(status_path, "w", encoding="utf-8") as f:
                json.dump({"products": {"demo": {"name": "Demo", "status": "changed", "targets": {
                    "main": {"status": "changed", "url": "https://x/main"},
                }}}}, f, ensure_ascii=False)
            pending_path = os.path.join(directory, "pending.json")
            with open(pending_path, "w", encoding="utf-8") as f:
                json.dump({"updated_at": "t", "items": {
                    "demo:main": {"pid": "demo", "key": "main", "diff_preview": "-旧\n+新"},
                }}, f, ensure_ascii=False)
            resp = mock.Mock(status_code=200)
            resp.json.return_value = {"errcode": 0}
            with mock.patch.dict(os.environ, {"WEBHOOK_URL": "https://hook.example/x",
                                              "WEBHOOK_TYPE": "dingtalk"}), \
                 mock.patch.object(self.mod, "STATUS_FILE", status_path), \
                 mock.patch.object(self.mod, "PENDING_FILE", pending_path), \
                 mock.patch.object(self.mod.requests, "post", return_value=resp) as post:
                self.assertEqual(self.mod.main(), 0)
            self.assertEqual(post.call_args.kwargs.get("json"),
                             {"msgtype": "text", "text": {"content": mock.ANY}})


class TestPolicyLogic(unittest.TestCase):
    """policy_logic.py：训练状态/绿色标准/红色条件的共享推导（唯一权威实现）。
    gen_data_bundle / gen_readme_table / validate_data 三处此前各自复制，
    口径分叉出过真实事故；本类锁住推导行为与迁移不变量。"""

    def setUp(self):
        self.pl = load_script("policy_logic")

    def test_explicit_training_status_matches_data(self):
        """迁移不变量：全库 99 个版本的显式 training_status 必须与推导函数
        输出一致——不一致说明数据被手改后口径漂移（提交前就该发现）。"""
        checked = 0
        for pid in json.load(open(os.path.join(DATA_DIR, "products.json"),
                                  encoding="utf-8"))["products"]:
            policy = load_json(os.path.join(POLICIES_DIR, pid + ".json"))
            for tier in ("toc", "tob"):
                v = (policy.get("versions") or {}).get(tier)
                if not v:
                    continue
                checked += 1
                self.assertEqual(v.get("training_status"),
                                 self.pl.infer_training_status(v),
                                 f"{pid}:{tier} 显式 training_status 与推导不一致")
        self.assertEqual(checked, 103)

    def test_opt_out_class_mapping(self):
        cases = [
            ("设置开关", "setting"),
            ("设置开关（企业场景由管理员配置）", "setting"),
            ("企业管理关闭", "setting"),
            ("由组织与豆包的协议约定", "setting"),
            ("邮件申请", "contact"),
            ("联系关闭（隐私声明第十一条）", "contact"),
            ("撤回同意", "contact"),
            ("未明示退出机制", "none"),
            ("未明示独立退出开关", "none"),
            ("无需退出（默认不训练）", "none"),
            ("无（匿名化使用不依赖授权同意）", "none"),
            ("指引路径", "other"),
            ("", "none"),
        ]
        for text, expected in cases:
            self.assertEqual(self.pl.opt_out_class(text), expected,
                             f"opt_out={text!r} 应归类为 {expected}")

    def test_red_flags(self):
        def version(**kw):
            base = {"used_for_training": True, "training_status": "explicit_yes",
                    "opt_out": "未明示退出机制", "deidentified": True}
            base.update(kw)
            return base
        # 训练 + 无退出渠道 → 红①
        self.assertIn("训练且未明示退出机制", self.pl.red_flags(version()))
        # 训练 + 设置开关 → 不命中
        self.assertEqual(self.pl.red_flags(version(opt_out="设置开关")), [])
        # 训练 + 联系式退出 → 不机械命中（既有校准黄/红并存，留人工判定）
        self.assertEqual(self.pl.red_flags(version(opt_out="邮件申请")), [])
        # 训练 + 未去标识化 → 红③
        self.assertIn("训练场景下未进行去标识化处理",
                      self.pl.red_flags(version(opt_out="设置开关", deidentified=False)))
        # 明示不训练 → 未去标识化不升红（2026-09-19 修订口径）
        no_training = version(used_for_training=False, training_status="explicit_no",
                              opt_out="未明示", deidentified=False)
        self.assertEqual(self.pl.red_flags(no_training), [])

    def test_criteria_overrides_text_heuristics(self):
        """criteria 显式值优先于文本启发式（迁移后为唯一口径）；null 视为不满足。"""
        v = {"data_retention": "最长保存 90 天", "copyright": "归用户所有",
             "criteria": {"retention_clear_30": True, "copyright_user": None}}
        self.assertTrue(self.pl.retention_clear_30(v))
        self.assertFalse(self.pl.copyright_user(v))
        v2 = {"data_retention": "最长保存 90 天"}
        self.assertFalse(self.pl.retention_clear_30(v2))
        self.assertFalse(self.pl.copyright_user({"copyright": "待核实"}))
        self.assertTrue(self.pl.copyright_user({"copyright": "归用户所有"}))

    def test_green_unmet(self):
        full_green = {"used_for_training": False, "training_status": "explicit_no",
                      "deidentified": True, "data_retention": "30 天后删除",
                      "copyright": "归用户所有"}
        self.assertEqual(self.pl.green_unmet(full_green), [])
        partial = dict(full_green, deidentified=False)
        self.assertIn("未载明去标识化", self.pl.green_unmet(partial))


class TestGenApi(unittest.TestCase):
    """gen_api.py：只读数据 API（v1 兼容承诺，输出确定性）。"""

    def setUp(self):
        self.mod = load_script("gen_api")

    def test_api_matches_current_data(self):
        old_argv = sys.argv
        try:
            sys.argv = ["gen_api.py", "--check"]
            self.assertEqual(self.mod.main(), 0)
        finally:
            sys.argv = old_argv

    def test_envelope_and_passthrough(self):
        with tempfile.TemporaryDirectory() as directory:
            index_path = os.path.join(directory, "products.json")
            with open(index_path, "w", encoding="utf-8") as f:
                json.dump({"products": ["demo", "other"]}, f)
            policies_dir = os.path.join(directory, "policies")
            os.makedirs(policies_dir)
            demo = {
                "name": "Demo", "company": "Demo Inc", "region": "中国",
                "last_verified": "2026-11-01",
                "versions": {"toc": {
                    "risk_level": "red", "training_status": "explicit_yes",
                    "criteria": {"retention_clear_30": False, "copyright_user": True},
                    "risk_override_reason": "依据条款实质人工判定为红",
                }},
            }
            other = {"name": "Other", "last_verified": "2026-11-15", "versions": {}}
            for pid, data in (("demo", demo), ("other", other)):
                with open(os.path.join(policies_dir, pid + ".json"), "w", encoding="utf-8") as f:
                    json.dump(data, f, ensure_ascii=False)
            api_dir = os.path.join(directory, "api")
            with mock.patch.object(self.mod, "INDEX_FILE", index_path), \
                 mock.patch.object(self.mod, "POLICIES_DIR", policies_dir), \
                 mock.patch.object(self.mod, "API_DIR", api_dir), \
                 mock.patch.object(self.mod, "PRODUCTS_FILE", os.path.join(api_dir, "products.json")), \
                 mock.patch.object(self.mod, "SUMMARY_FILE", os.path.join(api_dir, "summary.json")):
                self.assertEqual(self.mod.main(), 0)
                with open(os.path.join(api_dir, "products.json"), encoding="utf-8") as f:
                    products_doc = json.load(f)
                with open(os.path.join(api_dir, "summary.json"), encoding="utf-8") as f:
                    summary_doc = json.load(f)
        self.assertEqual(products_doc["schema_version"], "1.0")
        self.assertEqual(products_doc["count"], 2)
        self.assertEqual([p["id"] for p in products_doc["products"]], ["demo", "other"])
        self.assertEqual(products_doc["products"][0]["detail_url"],
                         "https://838860610.github.io/ai-policy-tracker/p/demo.html")
        toc = products_doc["products"][0]["versions"]["toc"]
        self.assertEqual(toc["criteria"], {"retention_clear_30": False, "copyright_user": True})
        self.assertIn("risk_override_reason", toc)
        # generated_at 取数据内最新 last_verified（确定性输出，--check 才能成立）
        self.assertEqual(products_doc["generated_at"], "2026-11-15")
        self.assertEqual(summary_doc["total_products"], 2)
        self.assertEqual(summary_doc["versions_by_risk_level"], {"red": 1})


class TestMonitorState(unittest.TestCase):
    def test_fetch_url_rejects_non_https_and_private_targets(self):
        self.assertFalse(CHECK_UPDATES.safe_fetch_url("http://example.com/policy"))
        self.assertFalse(CHECK_UPDATES.safe_fetch_url("file:///etc/passwd"))
        self.assertFalse(CHECK_UPDATES.safe_fetch_url("https://127.0.0.1/policy"))
        self.assertFalse(CHECK_UPDATES.safe_fetch_url("https://169.254.169.254/latest/meta-data/"))
        self.assertTrue(CHECK_UPDATES.safe_fetch_url("https://8.8.8.8/policy"))

    def test_dns_failure_does_not_reject_legitimate_public_url(self):
        """回归：曾把"DNS 没解析出来 / 解析超时"当成 SSRF 拒绝，GitHub runner 上
        偶发慢解析导致合法公网 URL 被记成"仅允许解析到公网地址"——真实故障原因
        被安全策略掩盖，且整轮监控跟着失败。无法判定时应放行，让请求自然失败。"""
        def boom(*args, **kwargs):
            raise CHECK_UPDATES.socket.gaierror("Name or service not known")

        with mock.patch.object(CHECK_UPDATES.socket, "getaddrinfo", boom):
            self.assertTrue(CHECK_UPDATES.safe_fetch_url("https://policy.example.com/terms"))

    def test_browser_route_fails_closed_when_dns_cannot_be_verified(self):
        def boom(*args, **kwargs):
            raise CHECK_UPDATES.socket.gaierror("Name or service not known")

        with mock.patch.object(CHECK_UPDATES.socket, "getaddrinfo", boom):
            self.assertFalse(CHECK_UPDATES.safe_fetch_url(
                "https://policy.example.com/terms", resolve_dns=True, fail_open=False))

    def test_dns_timeout_does_not_reject_legitimate_public_url(self):
        with mock.patch.object(CHECK_UPDATES.socket, "getaddrinfo",
                               lambda *a, **k: time.sleep(30)):
            self.assertTrue(CHECK_UPDATES.safe_fetch_url("https://policy.example.com/terms"))

    def test_resolved_private_address_is_still_rejected(self):
        """放行"无法判定"不能削弱真正的 SSRF 防护。"""
        import socket as _socket

        def private_only(*args, **kwargs):
            return [(2, 1, 6, "", ("169.254.169.254", 443))]

        with mock.patch.object(CHECK_UPDATES.socket, "getaddrinfo", private_only):
            self.assertFalse(CHECK_UPDATES.safe_fetch_url("https://policy.example.com/terms"))

    def test_resolved_mixed_public_and_private_is_rejected(self):
        def mixed(*args, **kwargs):
            return [(2, 1, 6, "", ("93.184.216.34", 443)),
                    (2, 1, 6, "", ("10.0.0.5", 443))]

        with mock.patch.object(CHECK_UPDATES.socket, "getaddrinfo", mixed):
            self.assertFalse(CHECK_UPDATES.safe_fetch_url("https://policy.example.com/terms"))

    def test_source_registry_adds_deduplicated_monitor_targets(self):
        policy = {
            "policy_url": "https://example.com/main",
            "versions": {"toc": {"policy_link": "https://example.com/terms"}},
            "sources": [
                {"id": "faq", "url": "https://example.com/faq"},
                {"id": "duplicate", "url": "https://example.com/faq"},
                {"id": "disabled", "url": "https://example.com/private", "monitored": False},
            ],
        }
        targets = CHECK_UPDATES.collect_targets(policy)
        self.assertEqual([key for key, _ in targets], ["main", "toc", "source_faq"])
        self.assertEqual(targets[-1][1], "https://example.com/faq")

    def test_pending_alert_is_reapplied_when_target_returns_ok(self):
        products = {
            "demo": {
                "status": "ok",
                "targets": {"main": {"status": "ok", "message": "内容未变化"}},
            }
        }
        pending = {
            "demo:main": {"pid": "demo", "key": "main"},
        }
        restored = CHECK_UPDATES.reapply_pending_alerts(products, pending)
        self.assertEqual(restored, 1)
        self.assertEqual(products["demo"]["targets"]["main"]["status"], "changed")
        self.assertEqual(products["demo"]["status"], "changed")

    def test_orphan_snapshot_directories_are_removed(self):
        with tempfile.TemporaryDirectory() as directory:
            active = os.path.join(directory, "demo", "main")
            orphan = os.path.join(directory, "demo", "old")
            os.makedirs(active)
            os.makedirs(orphan)
            with open(os.path.join(orphan, "latest.txt"), "w", encoding="utf-8") as f:
                f.write("old")
            # 按配置判定：demo 只监控 main，old 已从配置里移除
            policies = {"demo": {"policy_url": "https://example.com/main"}}
            with mock.patch.object(CHECK_UPDATES, "SNAPSHOTS_DIR", directory):
                removed = CHECK_UPDATES.prune_orphan_snapshots(policies)
            self.assertEqual(removed, 1)
            self.assertTrue(os.path.isdir(active))
            self.assertFalse(os.path.exists(orphan))

    def test_prune_keeps_snapshots_of_targets_skipped_this_run(self):
        """回归：曾按"本轮状态里的 targets"判定活跃目标，导致本轮被跳过
        （--no-browser / monitor=false）的产品快照被当成孤儿删掉——
        快照是检测→核实回路唯一的持久历史，删掉等于让历史无法 diff。"""
        with tempfile.TemporaryDirectory() as directory:
            browser_dir = os.path.join(directory, "chatgpt", "main")
            off_dir = os.path.join(directory, "zread", "main")
            os.makedirs(browser_dir)
            os.makedirs(off_dir)
            for path in (browser_dir, off_dir):
                with open(os.path.join(path, "latest.txt"), "w", encoding="utf-8") as f:
                    f.write("x")
            policies = {
                # 本轮被 --no-browser 跳过，状态里没有 targets，但配置里仍是活跃目标
                "chatgpt": {"policy_url": "https://chatgpt.com/policy",
                            "fetch_method": "browser"},
                # monitor=false：明确不监控，快照应被清理
                "zread": {"policy_url": "https://zread.ai/policy", "monitor": False},
            }
            with mock.patch.object(CHECK_UPDATES, "SNAPSHOTS_DIR", directory):
                removed = CHECK_UPDATES.prune_orphan_snapshots(policies)
            self.assertEqual(removed, 1)
            self.assertTrue(os.path.isdir(browser_dir), "被跳过的浏览器目标快照被误删")
            self.assertFalse(os.path.exists(off_dir))

    def test_prune_skips_products_with_unreadable_policy(self):
        """回归：load_policy 读 JSON 失败返回空 dict，prune 此前把该产品
        全部快照当孤儿删光，且 monitor.yml 会把删除 commit 进历史——一次
        数据文件损坏等于永久丢掉快照 diff 历史。空 dict 表示无法判定活跃
        目标，必须跳过。"""
        with tempfile.TemporaryDirectory() as directory:
            kept = os.path.join(directory, "demo", "main")
            os.makedirs(kept)
            with open(os.path.join(kept, "latest.txt"), "w", encoding="utf-8") as f:
                f.write("x")
            # {"demo": {}} 正是 load_policy 读到坏 JSON 时的返回值
            policies = {"demo": {}}
            with mock.patch.object(CHECK_UPDATES, "SNAPSHOTS_DIR", directory):
                removed = CHECK_UPDATES.prune_orphan_snapshots(policies)
            self.assertEqual(removed, 0)
            self.assertTrue(os.path.isdir(kept), "读取失败产品的快照被误删")

    def test_prune_dated_keeps_recent_archives(self):
        with tempfile.TemporaryDirectory() as directory:
            for day in range(1, 16):  # 2026-01-01 .. 2026-01-15，共 15 份日期存档
                with open(os.path.join(directory, f"2026-01-{day:02d}.txt"),
                          "w", encoding="utf-8") as f:
                    f.write("x")
            with open(os.path.join(directory, "latest.txt"), "w", encoding="utf-8") as f:
                f.write("x")
            CHECK_UPDATES.prune_dated(directory, keep=12)
            remaining = set(os.listdir(directory))
            self.assertEqual(len(remaining), 13)  # 12 份日期存档 + latest.txt
            self.assertIn("latest.txt", remaining)
            self.assertIn("2026-01-15.txt", remaining)     # 最新档保留
            self.assertNotIn("2026-01-03.txt", remaining)  # 最旧 3 份被清

    def test_unresolved_changes_keep_original_prev_and_same_day_archives(self):
        with tempfile.TemporaryDirectory() as directory:
            snapshots = os.path.join(directory, "snapshots")
            target_dir = os.path.join(snapshots, "demo", "main")
            os.makedirs(target_dir)
            pending_path = os.path.join(directory, "pending.json")
            with open(pending_path, "w", encoding="utf-8") as f:
                json.dump({"items": {"demo:main": {"pid": "demo", "key": "main"}}}, f)
            with open(os.path.join(target_dir, "latest.txt"), "w", encoding="utf-8") as f:
                f.write("A\n")
            with open(os.path.join(target_dir, "prev.txt"), "w", encoding="utf-8") as f:
                f.write("A\n")
            with mock.patch.object(CHECK_UPDATES, "SNAPSHOTS_DIR", snapshots), \
                    mock.patch.object(CHECK_UPDATES, "PENDING_FILE", pending_path):
                CHECK_UPDATES.save_snapshot("demo", "main", "B\n", archived=True)
                CHECK_UPDATES.save_snapshot("demo", "main", "C\n", archived=True)
            with open(os.path.join(target_dir, "prev.txt"), encoding="utf-8") as f:
                self.assertEqual(f.read(), "A\n")
            with open(os.path.join(target_dir, "latest.txt"), encoding="utf-8") as f:
                self.assertEqual(f.read(), "C\n")
            dated = [name for name in os.listdir(target_dir)
                     if re.match(r"\d{4}-\d{2}-\d{2}.*\.txt$", name)]
            self.assertEqual(len(dated), 2)

    def test_timestamps_are_timezone_aware(self):
        """状态字段的时间戳必须带时区：CI（UTC）与本地（UTC+8）混写会让
        前端展示产生 8 小时歧义。"""
        self.assertTrue(CHECK_UPDATES.now_iso().endswith("+08:00"))

    def test_failure_reason_summary_uses_structured_prefix(self):
        """失败原因按 message 的结构化前缀归纳；此前对整条 message 做
        裸子串匹配，URL 恰好含 "403"/"429" 时会误判类别。"""
        cases = [
            ({"message": "检查失败：HTTP 403 错误 - 403 Client Error for url: https://x/403?q=429"},
             "403 Forbidden（服务器拒绝访问，可能有反爬）"),
            ({"message": "检查失败：HTTP 500 错误 - 500 Server Error"},
             "HTTP 500 错误"),
            ({"message": "检查失败：请求异常 - SSLError"},
             "SSL 证书验证失败（可能是防火墙/代理拦截）"),
            ({"message": "检查失败：请求异常 - ConnectTimeout"},
             "连接超时（网站不可达）"),
            ({"message": "检查失败：请求异常 - WeirdError"},
             "请求异常（WeirdError）"),
            ({"message": "浏览器渲染失败（自定义文案）"},
             "浏览器渲染失败（自定义文案）"),
        ]
        for target, expected in cases:
            self.assertEqual(CHECK_UPDATES.summarize_failure_reason(target), expected)

    def test_build_diff_preview_from_snapshots(self):
        with tempfile.TemporaryDirectory() as directory:
            target_dir = os.path.join(directory, "demo", "main")
            os.makedirs(target_dir)
            with open(os.path.join(target_dir, "prev.txt"), "w", encoding="utf-8") as f:
                f.write("旧条款A\n旧条款B\n")
            with open(os.path.join(target_dir, "latest.txt"), "w", encoding="utf-8") as f:
                f.write("旧条款A\n新条款B2\n")
            with mock.patch.object(CHECK_UPDATES, "SNAPSHOTS_DIR", directory):
                preview = CHECK_UPDATES.build_diff_preview("demo", "main")
        self.assertIn("-旧条款B", preview)
        self.assertIn("+新条款B2", preview)
        self.assertTrue(preview.startswith("---"))

    def test_build_diff_preview_missing_snapshots_returns_none(self):
        with tempfile.TemporaryDirectory() as directory:
            with mock.patch.object(CHECK_UPDATES, "SNAPSHOTS_DIR", directory):
                self.assertIsNone(CHECK_UPDATES.build_diff_preview("ghost", "main"))

    def test_pending_items_gain_diff_preview(self):
        """集成：检测到 changed 入队时，diff 片段随条目一起写入待核实队列。"""
        with tempfile.TemporaryDirectory() as directory:
            snap_dir = os.path.join(directory, "snapshots")
            os.makedirs(os.path.join(snap_dir, "demo", "main"))
            with open(os.path.join(snap_dir, "demo", "main", "prev.txt"), "w", encoding="utf-8") as f:
                f.write("旧条款A\n旧条款B\n")
            with open(os.path.join(snap_dir, "demo", "main", "latest.txt"), "w", encoding="utf-8") as f:
                f.write("旧条款A\n新条款B2\n")
            pending_path = os.path.join(directory, "pending.json")
            with mock.patch.object(CHECK_UPDATES, "SNAPSHOTS_DIR", snap_dir), \
                 mock.patch.object(CHECK_UPDATES, "PENDING_FILE", pending_path):
                products = {"demo": {"name": "Demo", "status": "changed", "targets": {
                    "main": {"status": "changed", "url": "https://example.com/p"},
                }}}
                items = CHECK_UPDATES.update_pending_verification(products)
        self.assertIn("-旧条款B", items["demo:main"]["diff_preview"])
        self.assertIn("+新条款B2", items["demo:main"]["diff_preview"])

    def test_pending_queue_drops_targets_no_longer_monitored(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "pending_verification.json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump({"items": {
                    "demo:main": {"pid": "demo", "key": "main", "first_seen": "old"},
                    "removed:main": {"pid": "removed", "key": "main", "first_seen": "old"},
                }}, f)
            status = {"demo": {"name": "Demo", "targets": {"main": {"url": "https://e.com"}}}}
            with mock.patch.object(CHECK_UPDATES, "PENDING_FILE", path):
                items = CHECK_UPDATES.update_pending_verification(status)
            self.assertEqual(set(items), {"demo:main"})

    def test_pending_queue_uses_flat_products_mapping(self):
        """回归：入参是 {pid: info} 映射。若误传 {"products": {...}}，
        队列会被当成空状态重建，历史待核实项每轮被静默清空。"""
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "pending_verification.json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump({"items": {
                    "other:main": {"pid": "other", "key": "main", "first_seen": "old"},
                }}, f)
            products = {"other": {"name": "Other", "status": "ok",
                                  "targets": {"main": {"status": "ok", "url": "https://e.com"}}}}
            with mock.patch.object(CHECK_UPDATES, "PENDING_FILE", path):
                items = CHECK_UPDATES.update_pending_verification(products)
            self.assertEqual(set(items), {"other:main"})
            self.assertEqual(items["other:main"]["url"], "https://e.com")

    def test_pending_queue_collects_changed_targets(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "pending_verification.json")
            products = {"demo": {"name": "Demo", "status": "changed", "targets": {
                "main": {"status": "changed", "url": "https://e.com/p"},
                "tob": {"status": "ok", "url": "https://e.com/t"},
            }}}
            with mock.patch.object(CHECK_UPDATES, "PENDING_FILE", path):
                items = CHECK_UPDATES.update_pending_verification(products)
            self.assertEqual(set(items), {"demo:main"})
            self.assertEqual(items["demo:main"]["label"], "主监控页")

    def test_invalid_pending_file_fails_closed(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "site", "generated", "pending_verification.json")
            os.makedirs(os.path.dirname(path))
            with open(path, "w", encoding="utf-8") as f:
                f.write("not json")
            with contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as context:
                    POLICY_VERIFY.load_pending(directory)
            self.assertEqual(context.exception.code, 2)

    def test_resolve_cli_target_does_not_clear_sibling_targets(self):
        with tempfile.TemporaryDirectory() as directory:
            generated = os.path.join(directory, "site", "generated")
            os.makedirs(generated)
            pending_path = os.path.join(generated, "pending_verification.json")
            status_path = os.path.join(generated, "update_status.json")
            with open(pending_path, "w", encoding="utf-8") as f:
                json.dump({"items": {
                    "demo:toc": {"pid": "demo", "key": "toc"},
                    "demo:tob": {"pid": "demo", "key": "tob"},
                }}, f)
            with open(status_path, "w", encoding="utf-8") as f:
                json.dump({"meta": {}, "products": {"demo": {
                    "status": "changed", "targets": {
                        "toc": {"status": "changed", "health": "ok"},
                        "tob": {"status": "changed", "health": "ok"},
                    }
                }}}, f)
            result = subprocess.run(
                [sys.executable, POLICY_VERIFY_PATH, "--repo", directory,
                 "--resolve", "demo", "toc"],
                text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            pending = load_json(pending_path)
            status = load_json(status_path)
            self.assertEqual(set(pending["items"]), {"demo:tob"})
            self.assertEqual(status["products"]["demo"]["targets"]["toc"]["status"], "ok")
            self.assertEqual(status["products"]["demo"]["targets"]["tob"]["status"], "changed")
            self.assertEqual(status["products"]["demo"]["status"], "changed")

    def test_all_targets_includes_normal_targets(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            POLICY_VERIFY.print_product(BASE_DIR, "trae", None, 1, 1, True)
        self.assertIn("目标 main", output.getvalue())
        self.assertIn("目标 tob", output.getvalue())


@unittest.skipIf(CHECK_UPDATES is None, "需要 requests 才能加载 check_updates.py")
class TestFetchHealth(unittest.TestCase):
    """抓取健康状态必须与"政策是否变化"分开：抓取坏了不能伪装成"未变化"。"""

    def _html(self, body, length=600):
        filler = "训练与退出机制条款。" * (length // 12)
        return f"<html><body><main><p>{body}</p><p>{filler}</p></main></body></html>"

    def _response(self, html):
        return _FakeResponse("text/html; charset=utf-8", html.encode("utf-8"),
                             encoding="utf-8")

    def test_first_baseline_is_initialized_not_suspicious(self):
        """首次建基线不是异常：标 initialized + status ok，避免首页长期误报可疑。"""
        with mock.patch.object(CHECK_UPDATES, "load_baseline_text", return_value=None):
            with mock.patch.object(CHECK_UPDATES, "save_snapshot"):
                with mock.patch.object(CHECK_UPDATES, "fetch_with_retry",
                                       return_value=(self._response(self._html("首次抓取。")), False)):
                    result = CHECK_UPDATES.check_target(
                        "demo", "Demo", "main", "https://example.com/p", {}, 1)
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["health"], "initialized")
        self.assertIsNotNone(result["last_good_at"])

    def test_min_body_chars_zero_is_respected(self):
        """回归：config.get("min_body_chars") or MIN_BODY_CHARS 会把合法的 0
        回退成 500，导致显式关闭长度下限的配置失效。"""
        response = _FakeResponse(
            "text/html; charset=utf-8",
            "<html><body><main>短正文</main></body></html>".encode("utf-8"),
            encoding="utf-8")
        with mock.patch.object(CHECK_UPDATES, "load_baseline_text", return_value=None):
            with mock.patch.object(CHECK_UPDATES, "save_snapshot"):
                with mock.patch.object(CHECK_UPDATES, "fetch_with_retry",
                                       return_value=(response, False)):
                    result = CHECK_UPDATES.check_target(
                        "demo", "Demo", "main", "https://example.com/p", {}, 1,
                        config={"min_body_chars": 0})
        self.assertEqual(result["health"], "initialized")
        self.assertEqual(result["status"], "ok")

    def test_whitespace_only_change_updates_baseline_without_alert(self):
        response = _FakeResponse(
            "text/html; charset=utf-8",
            "<html><body><main>模型API接口条款</main></body></html>".encode("utf-8"),
            encoding="utf-8")
        with mock.patch.object(CHECK_UPDATES, "load_baseline_text",
                               return_value="模型 API 接口条款"), \
                mock.patch.object(CHECK_UPDATES, "save_snapshot") as save, \
                mock.patch.object(CHECK_UPDATES, "fetch_with_retry",
                                  return_value=(response, False)):
            result = CHECK_UPDATES.check_target(
                "demo", "Demo", "main", "https://example.com/p",
                {"url": "https://example.com/p", "hash_scheme": CHECK_UPDATES.HASH_SCHEME},
                1, config={"min_body_chars": 0})
        self.assertEqual(result["status"], "ok")
        self.assertIn("仅空白排版变化", result["message"])
        save.assert_called_once()
        self.assertFalse(save.call_args.kwargs["archived"])

    def test_formatting_key_preserves_english_word_boundaries(self):
        self.assertNotEqual(CHECK_UPDATES.formatting_key("not able"),
                            CHECK_UPDATES.formatting_key("notable"))
        self.assertEqual(CHECK_UPDATES.formatting_key("模型 API 接口"),
                         CHECK_UPDATES.formatting_key("模型API接口"))

    def test_empty_body_without_baseline_is_no_baseline(self):
        with mock.patch.object(CHECK_UPDATES, "load_baseline_text", return_value=None):
            with mock.patch.object(CHECK_UPDATES, "fetch_with_retry",
                                   return_value=(self._response("<html><body>hi</body></html>"), False)):
                result = CHECK_UPDATES.check_target(
                    "demo", "Demo", "main", "https://example.com/p", {}, 1)
        self.assertEqual(result["status"], "suspicious")
        self.assertEqual(result["health"], "no_baseline")
        self.assertEqual(result["health_reason"], "empty_body")

    def test_empty_body_with_baseline_is_degraded_and_keeps_snapshot(self):
        baseline = "历史有效正文。" * 60
        with mock.patch.object(CHECK_UPDATES, "load_baseline_text", return_value=baseline):
            with mock.patch.object(CHECK_UPDATES, "save_snapshot") as save:
                with mock.patch.object(CHECK_UPDATES, "fetch_with_retry",
                                       return_value=(self._response("<html><body>hi</body></html>"), False)):
                    result = CHECK_UPDATES.check_target(
                        "demo", "Demo", "main", "https://example.com/p",
                        {"url": "https://example.com/p",
                         "hash_scheme": CHECK_UPDATES.HASH_SCHEME}, 1)
        self.assertEqual(result["status"], "suspicious")
        self.assertEqual(result["health"], "degraded")
        save.assert_not_called()  # 降级不覆盖上次有效快照
        self.assertIn("已保留上次有效快照", result["message"])

    def test_last_good_at_falls_back_to_snapshot_mtime(self):
        """旧状态文件没有 last_good_at：有基线的目标应回填快照保存时间，
        否则"已保留上次快照"却显示"从未成功抓取"，前后矛盾。"""
        with tempfile.TemporaryDirectory() as directory:
            target = os.path.join(directory, "demo", "main")
            os.makedirs(target)
            with open(os.path.join(target, "latest.txt"), "w", encoding="utf-8") as f:
                f.write("历史有效正文。" * 60)
            with mock.patch.object(CHECK_UPDATES, "SNAPSHOTS_DIR", directory):
                saved = CHECK_UPDATES.baseline_saved_at("demo", "main")
                self.assertIsNotNone(saved)
                with mock.patch.object(
                        CHECK_UPDATES, "fetch_with_retry",
                        return_value=(self._response("<html><body>hi</body></html>"), False)):
                    result = CHECK_UPDATES.check_target(
                        "demo", "Demo", "main", "https://example.com/p",
                        {"url": "https://example.com/p",
                         "hash_scheme": CHECK_UPDATES.HASH_SCHEME}, 1)
        self.assertEqual(result["status"], "suspicious")
        self.assertEqual(result["health"], "degraded")
        self.assertEqual(result["last_good_at"], saved)

    def test_http_403_is_blocked(self):
        error = CHECK_UPDATES.requests.exceptions.HTTPError("403 Forbidden")
        error.response = _FakeResponse("text/html", b"")
        error.response.status_code = 403
        with mock.patch.object(CHECK_UPDATES, "load_baseline_text", return_value="历史正文。" * 80):
            with mock.patch.object(CHECK_UPDATES, "fetch_with_retry", side_effect=error):
                result = CHECK_UPDATES.check_target(
                    "demo", "Demo", "main", "https://example.com/p",
                    {"url": "https://example.com/p",
                     "hash_scheme": CHECK_UPDATES.HASH_SCHEME}, 1)
        self.assertEqual(result["status"], "failed")
        self.assertEqual(result["health"], "blocked")
        self.assertEqual(result["health_reason"], "blocked")

    def test_network_failure_degrades_instead_of_claiming_unchanged(self):
        error = CHECK_UPDATES.requests.exceptions.ConnectTimeout("timed out")
        previous = {"url": "https://example.com/p",
                    "hash_scheme": CHECK_UPDATES.HASH_SCHEME,
                    "last_good_at": "2026-01-01T00:00:00"}
        with mock.patch.object(CHECK_UPDATES, "load_baseline_text", return_value="历史正文。" * 80):
            with mock.patch.object(CHECK_UPDATES, "fetch_with_retry", side_effect=error):
                result = CHECK_UPDATES.check_target(
                    "demo", "Demo", "main", "https://example.com/p", previous, 1)
        self.assertEqual(result["status"], "failed")
        self.assertEqual(result["health"], "degraded")
        self.assertEqual(result["last_good_at"], "2026-01-01T00:00:00")

    def test_content_change_stays_healthy(self):
        """正文变化是内容事件，不应被记为抓取故障（避免污染健康队列）。"""
        with mock.patch.object(CHECK_UPDATES, "load_baseline_text", return_value="旧正文。" * 80):
            with mock.patch.object(CHECK_UPDATES, "save_snapshot"):
                with mock.patch.object(CHECK_UPDATES, "fetch_with_retry",
                                       return_value=(self._response(self._html("全新条款。")), False)):
                    result = CHECK_UPDATES.check_target(
                        "demo", "Demo", "main", "https://example.com/p",
                        {"url": "https://example.com/p",
                         "hash_scheme": CHECK_UPDATES.HASH_SCHEME}, 1)
        self.assertEqual(result["status"], "changed")
        self.assertEqual(result["health"], "ok")

    def test_content_selector_overrides_main_heuristic(self):
        raw = ("<html><body><main>导航壳子内容</main>"
               "<div class='policy-doc'>真正的政策正文在这里。</div></body></html>")
        text = CHECK_UPDATES.extract_text(raw, content_selector=".policy-doc")
        self.assertIn("真正的政策正文", text)
        self.assertNotIn("导航壳子内容", text)

    def _fixture(self, name):
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            "fixtures", name)
        with open(path, encoding="utf-8") as f:
            return f.read()

    def test_real_empty_shell_fixture_is_classified_empty_body(self):
        """真实 JS 空壳样本：去噪后可见正文为 0，必须判 empty_body 且不覆盖基线。"""
        raw = self._fixture("empty_shell.html")
        text = CHECK_UPDATES.normalize_text(CHECK_UPDATES.extract_text(raw))
        self.assertLess(len(text), 50, f"样本应几乎无正文，实际 {len(text)} 字符")
        with mock.patch.object(CHECK_UPDATES, "load_baseline_text",
                               return_value="历史有效正文。" * 80):
            with mock.patch.object(CHECK_UPDATES, "save_snapshot") as save:
                with mock.patch.object(CHECK_UPDATES, "fetch_with_retry",
                                       return_value=(self._response(raw), False)):
                    result = CHECK_UPDATES.check_target(
                        "demo", "Demo", "main", "https://example.com/doc",
                        {"url": "https://example.com/doc",
                         "hash_scheme": CHECK_UPDATES.HASH_SCHEME}, 1)
        self.assertEqual(result["status"], "suspicious")
        self.assertEqual(result["health"], "degraded")
        self.assertEqual(result["health_reason"], "empty_body")
        save.assert_not_called()

    def test_real_challenge_shell_fixture_is_classified_render_required(self):
        """真实挑战页样本：有少量文案但远低于下限，判 render_required 而非 empty_body。"""
        raw = self._fixture("render_required_shell.html")
        text = CHECK_UPDATES.normalize_text(CHECK_UPDATES.extract_text(raw))
        self.assertGreaterEqual(len(text), 50)
        self.assertLess(len(text), CHECK_UPDATES.MIN_BODY_CHARS)
        with mock.patch.object(CHECK_UPDATES, "load_baseline_text", return_value=None):
            with mock.patch.object(CHECK_UPDATES, "save_snapshot"):
                with mock.patch.object(CHECK_UPDATES, "fetch_with_retry",
                                       return_value=(self._response(raw), False)):
                    result = CHECK_UPDATES.check_target(
                        "demo", "Demo", "main", "https://example.com/verify", {}, 1)
        self.assertEqual(result["health_reason"], "render_required")
        self.assertEqual(result["health"], "no_baseline")

    def test_content_selector_recovers_body_from_real_shell_fixture(self):
        """目标级 content_selector 的真实用途：正文容器已知时能从空壳里取到正文。"""
        raw = self._fixture("empty_shell.html").replace(
            '<div class="doc-loading">正在加载文档…</div>',
            '<div class="doc-body">一、我们收集的信息。二、我们如何使用数据。'
            '三、模型训练与优化。四、您的权利。</div>')
        text = CHECK_UPDATES.normalize_text(
            CHECK_UPDATES.extract_text(raw, content_selector=".doc-body"))
        self.assertIn("我们如何使用数据", text)
        self.assertNotIn("京公网安备", text)

    def test_unknown_selector_falls_back_instead_of_empty(self):
        raw = "<html><body><main><p>兜底正文仍然可用。</p></main></body></html>"
        text = CHECK_UPDATES.extract_text(raw, content_selector=".not-exists")
        self.assertIn("兜底正文仍然可用", text)

    def test_content_selector_picks_longest_match(self):
        """选择器常同时命中正文容器与页脚/侧栏小容器，必须取文本最长的。
        只取第一个会因 DOM 顺序变化而抓到页脚（trae 的 [class*=content]
        命中 3 个 1.2 万字符的正文容器 + 3 个 0～217 字符的小容器）。"""
        raw = ("<html><body>"
               '<div class="content-footer"><a>条款</a><a>联系我们</a></div>'
               '<div class="content-wrap">' + "政策正文内容。" * 200 + "</div>"
               '<div class="content-empty"></div>'
               "</body></html>")
        text = CHECK_UPDATES.extract_text(raw, content_selector="[class*=content]")
        self.assertIn("政策正文内容", text)
        self.assertNotIn("联系我们", text)

    def test_shell_description_distinguishes_failure_modes(self):
        """'正文仅 0 字符' 必须能区分挑战页/登录墙/404/纯空壳——处置完全不同。"""
        challenge = CHECK_UPDATES.describe_shell(
            "<html><head><title>Just a moment...</title></head>"
            "<body>Checking your browser before accessing</body></html>")
        self.assertIn("Just a moment", challenge)
        shell = CHECK_UPDATES.describe_shell("<html><body><div id='app'></div></body></html>")
        self.assertIn("空文档", shell)
        self.assertIn("无响应内容", CHECK_UPDATES.describe_shell(None))

    def test_short_body_message_includes_actual_page_clues(self):
        response = _FakeResponse(
            "text/html; charset=utf-8",
            "<html><head><title>Just a moment...</title></head>"
            "<body>Checking your browser</body></html>".encode("utf-8"),
            encoding="utf-8")
        with mock.patch.object(CHECK_UPDATES, "load_baseline_text", return_value=None):
            with mock.patch.object(CHECK_UPDATES, "fetch_with_retry",
                                   return_value=(response, False)):
                result = CHECK_UPDATES.check_target(
                    "demo", "Demo", "main", "https://example.com/p", {}, 1)
        self.assertEqual(result["status"], "suspicious")
        self.assertIn("Just a moment", result["message"])

    def test_target_level_fetch_config_overrides_product_level(self):
        policy = {"policy_url": "https://example.com/main", "fetch_method": "requests",
                  "sources": [{"id": "faq", "url": "https://example.com/faq",
                               "fetch_method": "browser", "wait_for_selector": ".doc",
                               "min_body_chars": 1200}]}
        specs = {spec["key"]: spec for spec in CHECK_UPDATES.collect_target_specs(policy)}
        self.assertEqual(specs["main"]["method"], "requests")
        self.assertEqual(specs["source_faq"]["method"], "browser")
        self.assertEqual(specs["source_faq"]["wait_for_selector"], ".doc")
        self.assertEqual(specs["source_faq"]["min_body_chars"], 1200)

    def test_main_target_has_its_own_config_carrier(self):
        """main 的 URL(policy_url) 在顶层，天然没有内层对象可挂配置。
        targets.main 补上这个唯一缺失的载体，使"每个目标都能独立配置"没有例外。"""
        policy = {"policy_url": "https://example.com/main", "fetch_method": "requests",
                  "versions": {"toc": {"policy_link": "https://example.com/toc"}},
                  "targets": {"main": {"fetch_method": "browser",
                                       "content_selector": ".legal-doc"}}}
        specs = {spec["key"]: spec for spec in CHECK_UPDATES.collect_target_specs(policy)}
        self.assertEqual(specs["main"]["method"], "browser")
        self.assertEqual(specs["main"]["content_selector"], ".legal-doc")
        # 顶层 fetch_method 仍对其他目标生效（向后兼容）
        self.assertEqual(specs["toc"]["method"], "requests")

    def test_main_target_still_accepts_top_level_config(self):
        """既有数据文件的顶层 fetch_method 必须继续生效，不能因新增载体而失效。"""
        policy = {"policy_url": "https://example.com/main", "fetch_method": "browser"}
        specs = {spec["key"]: spec for spec in CHECK_UPDATES.collect_target_specs(policy)}
        self.assertEqual(specs["main"]["method"], "browser")

    def test_main_carrier_does_not_leak_into_other_targets(self):
        """main 需要 browser、toc 是静态页时，两者必须能独立配置。"""
        policy = {"policy_url": "https://example.com/main",
                  "versions": {"toc": {"policy_link": "https://example.com/toc"}},
                  "targets": {"main": {"fetch_method": "browser"}}}
        specs = {spec["key"]: spec for spec in CHECK_UPDATES.collect_target_specs(policy)}
        self.assertEqual(specs["main"]["method"], "browser")
        self.assertEqual(specs["toc"]["method"], "requests")

    def test_monitor_scope_defaults_to_ci(self):
        policy = {"policy_url": "https://example.com/main"}
        specs = {spec["key"]: spec for spec in CHECK_UPDATES.collect_target_specs(policy)}
        self.assertEqual(specs["main"]["monitor_scope"], "ci")
        # 非法值退回默认，不让配置写错就静默改变监控范围
        bad = {"policy_url": "https://example.com/main",
               "targets": {"main": {"monitor_scope": "sometimes"}}}
        specs = {spec["key"]: spec for spec in CHECK_UPDATES.collect_target_specs(bad)}
        self.assertEqual(specs["main"]["monitor_scope"], "ci")

    def test_user_agent_override_is_target_scoped(self):
        """反爬站点需为目标单独指定浏览器 UA，不能改变其他目标的默认 UA。"""
        ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/131.0.0.0 Safari/537.36"
        policy = {"policy_url": "https://example.com/main",
                  "versions": {"toc": {"policy_link": "https://example.com/toc"}},
                  "targets": {"main": {"fetch_method": "browser", "user_agent": ua}}}
        specs = {spec["key"]: spec for spec in CHECK_UPDATES.collect_target_specs(policy)}
        self.assertEqual(specs["main"]["user_agent"], ua)
        self.assertEqual(specs["toc"]["user_agent"], CHECK_UPDATES.USER_AGENT)

    def test_ci_scope_skips_local_targets_and_carries_last_result(self):
        """CI 连不上的目标（trae）由本地跑：CI 必须跳过它，且**沿用上次结果**——
        若写成 skipped，监控覆盖率会在状态文件里凭空缩水，快照也会被当孤儿删掉。"""
        policy = {"policy_url": "https://example.com/main",
                  "targets": {"main": {"monitor_scope": "local"}},
                  "versions": {"toc": {"policy_link": "https://example.com/toc",
                                       "monitor_scope": "local"}}}
        prev = {"targets": {
            "main": {"url": "https://example.com/main", "status": "ok", "health": "ok",
                     "last_checked": "2026-01-01T00:00:00"},
        }}
        with contextlib.redirect_stdout(io.StringIO()):
            result = CHECK_UPDATES.check_product(
                "demo", policy, prev, 1, 0, scope="ci")
        self.assertEqual(sorted(result["targets"]), ["main"])
        kept = result["targets"]["main"]
        self.assertTrue(kept["skipped_this_run"])
        self.assertEqual(kept["monitor_scope"], "local")
        # 关键：last_checked 不能被本轮刷新，否则"上次成功"看起来是刚刚
        self.assertEqual(kept["last_checked"], "2026-01-01T00:00:00")
        self.assertIn("本地监控", result["message"])

    def test_local_scope_runs_only_local_targets(self):
        policy = {"policy_url": "https://example.com/main",
                  "targets": {"main": {"monitor_scope": "local"}},
                  "versions": {"toc": {"policy_link": "https://example.com/toc"}}}
        html = "<html><body><main>" + "本地专属目标正文内容。" * 80 + "</main></body></html>"
        response = _FakeResponse("text/html; charset=utf-8", html.encode("utf-8"),
                                 encoding="utf-8")
        with mock.patch.object(CHECK_UPDATES, "load_baseline_text", return_value=None):
            with mock.patch.object(CHECK_UPDATES, "save_snapshot"):
                with mock.patch.object(CHECK_UPDATES, "fetch_with_retry",
                                       return_value=(response, False)):
                    with contextlib.redirect_stdout(io.StringIO()):
                        result = CHECK_UPDATES.check_product(
                            "demo", policy, {}, 1, 0, scope="local")
        self.assertEqual(list(result["targets"]), ["main"])  # toc 是 ci 范围，不跑
        self.assertEqual(result["targets"]["main"]["monitor_scope"], "local")

    def test_local_scope_preserves_ci_targets_and_pending_state(self):
        policy = {"policy_url": "https://example.com/main",
                  "targets": {"main": {"monitor_scope": "local"}},
                  "versions": {"toc": {"policy_link": "https://example.com/toc"},
                               "tob": {"policy_link": "https://example.com/tob"}}}
        prev = {"status": "changed", "targets": {
            "main": {"url": "https://example.com/main", "status": "ok", "health": "ok"},
            "toc": {"url": "https://example.com/toc", "status": "ok", "health": "ok"},
            "tob": {"url": "https://example.com/tob", "status": "changed", "health": "ok"},
        }}
        with mock.patch.object(CHECK_UPDATES, "check_target", return_value={
                "status": "ok", "health": "ok", "message": "内容未变化"}), \
                contextlib.redirect_stdout(io.StringIO()):
            result = CHECK_UPDATES.check_product(
                "demo", policy, prev, 1, 0, scope="local")
        self.assertEqual(sorted(result["targets"]), ["main", "tob", "toc"])
        self.assertEqual(result["status"], "changed")
        self.assertNotIn("skipped_this_run", result["targets"]["toc"])
        self.assertNotIn("skipped_this_run", result["targets"]["tob"])
        self.assertEqual(result["targets"]["tob"]["status"], "changed")

    def test_scope_all_runs_everything(self):
        policy = {"policy_url": "https://example.com/main",
                  "targets": {"main": {"monitor_scope": "local"}},
                  "versions": {"toc": {"policy_link": "https://example.com/toc"}}}
        html = "<html><body><main>" + "正文内容。" * 200 + "</main></body></html>"
        response = _FakeResponse("text/html; charset=utf-8", html.encode("utf-8"),
                                 encoding="utf-8")
        with mock.patch.object(CHECK_UPDATES, "load_baseline_text", return_value=None):
            with mock.patch.object(CHECK_UPDATES, "save_snapshot"):
                with mock.patch.object(CHECK_UPDATES, "fetch_with_retry",
                                       return_value=(response, False)):
                    with contextlib.redirect_stdout(io.StringIO()):
                        result = CHECK_UPDATES.check_product(
                            "demo", policy, {}, 1, 0)
        self.assertEqual(sorted(result["targets"]), ["main", "toc"])  # 默认全跑

    def test_health_queue_does_not_inflate_runs_for_unchecked_targets(self):
        """本轮没检查的目标不能虚增"连续 N 轮"——那会让告警看起来比实际严重。"""
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "monitor_health.json")
            with mock.patch.object(CHECK_UPDATES, "HEALTH_FILE", path):
                unhealthy = {"demo": {"name": "Demo", "targets": {"main": {
                    "url": "https://e.com/p", "health": "degraded", "status": "suspicious",
                    "message": "抓取正文过短", "monitor_scope": "local"}}}}
                CHECK_UPDATES.update_monitor_health(unhealthy)
                first = CHECK_UPDATES.load_health_items()["demo:main"]
                self.assertEqual(first["consecutive_runs"], 1)
                self.assertIn("local_monitor.sh", first["next_action"])
                self.assertEqual(first["monitor_scope"], "local")
                # 第二轮仍未检查（CI 跳过）：轮数与 last_seen 都保持不变
                skipped = {"demo": {"name": "Demo", "targets": {"main": {
                    "url": "https://e.com/p", "health": "degraded", "status": "suspicious",
                    "message": "抓取正文过短", "monitor_scope": "local",
                    "skipped_this_run": True,
                    "last_checked": first["last_checked"]}}}}
                second = CHECK_UPDATES.update_monitor_health(skipped)["demo:main"]
                self.assertEqual(second["consecutive_runs"], 1)
                self.assertEqual(second["last_seen"], first["last_seen"])
                self.assertFalse(second["checked_this_run"])
                # 真正检查到（本地跑了）才 +1
                checked = {"demo": {"name": "Demo", "targets": {"main": {
                    "url": "https://e.com/p", "health": "degraded", "status": "suspicious",
                    "message": "抓取正文过短", "monitor_scope": "local"}}}}
                third = CHECK_UPDATES.update_monitor_health(checked)["demo:main"]
                self.assertEqual(third["consecutive_runs"], 2)
                self.assertTrue(third["checked_this_run"])

    def test_partial_run_marks_unselected_targets_as_skipped(self):
        """回归：--only 局部重试时，未选中的产品会沿用上次状态；
        若不标记 skipped_this_run，健康队列的 consecutive_runs 会被虚增。"""
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "monitor_health.json")
            with mock.patch.object(CHECK_UPDATES, "HEALTH_FILE", path):
                prev = {
                    "demo": {"name": "Demo", "targets": {"main": {
                        "url": "https://e.com/p", "health": "degraded",
                        "status": "suspicious", "message": "抓取正文过短"}}},
                    "other": {"name": "Other", "targets": {"main": {
                        "url": "https://o.com/p", "health": "degraded",
                        "status": "suspicious", "message": "抓取正文过短"}}},
                }
                CHECK_UPDATES.update_monitor_health(prev)
                partial = json.loads(json.dumps(prev))
                CHECK_UPDATES.mark_unselected_targets_skipped(partial, ["demo"])
                items = CHECK_UPDATES.update_monitor_health(partial)
                self.assertEqual(items["demo:main"]["consecutive_runs"], 2)  # 真的检查了
                self.assertTrue(items["demo:main"]["checked_this_run"])
                self.assertEqual(items["other:main"]["consecutive_runs"], 1)  # 未检查
                self.assertFalse(items["other:main"]["checked_this_run"])

    def test_malformed_main_carrier_falls_back_to_top_level(self):
        """targets 结构异常时不崩溃，退回顶层配置（validate_data 会另行报错）。"""
        for broken in ([], {"main": "browser"}, {"toc": {"fetch_method": "browser"}}, "x"):
            policy = {"policy_url": "https://example.com/main",
                      "fetch_method": "requests", "targets": broken}
            specs = {spec["key"]: spec for spec in CHECK_UPDATES.collect_target_specs(policy)}
            self.assertEqual(specs["main"]["method"], "requests", f"targets={broken!r}")

    def test_no_browser_only_skips_browser_targets(self):
        policy = {"policy_url": "https://example.com/main",
                  "sources": [{"id": "faq", "url": "https://example.com/faq",
                               "fetch_method": "browser"}]}
        html = self._html("可抓取正文。")
        with mock.patch.object(CHECK_UPDATES, "load_baseline_text", return_value=None):
            with mock.patch.object(CHECK_UPDATES, "save_snapshot"):
                with mock.patch.object(CHECK_UPDATES, "fetch_with_retry",
                                       return_value=(self._response(html), False)):
                    result = CHECK_UPDATES.check_product(
                        "demo", policy, {}, 1, 0, no_browser=True)
        self.assertEqual(sorted(result["targets"]), ["main"])
        self.assertEqual(result["status"], "ok")

    def test_no_browser_keeps_browser_target_in_mixed_product(self):
        policy = {"policy_url": "https://example.com/main",
                  "sources": [{"id": "faq", "url": "https://example.com/faq",
                               "fetch_method": "browser"}]}
        prev = {"targets": {
            "main": {"url": "https://example.com/main", "status": "ok", "health": "ok"},
            "source_faq": {"url": "https://example.com/faq", "status": "changed",
                           "health": "ok", "current_hash": "faq-hash"},
        }}
        html = self._html("可抓取正文。")
        with mock.patch.object(CHECK_UPDATES, "load_baseline_text", return_value=None), \
                mock.patch.object(CHECK_UPDATES, "save_snapshot"), \
                mock.patch.object(CHECK_UPDATES, "fetch_with_retry",
                                  return_value=(self._response(html), False)), \
                contextlib.redirect_stdout(io.StringIO()):
            result = CHECK_UPDATES.check_product(
                "demo", policy, prev, 1, 0, no_browser=True)
        self.assertEqual(sorted(result["targets"]), ["main", "source_faq"])
        self.assertEqual(result["status"], "changed")
        self.assertTrue(result["targets"]["source_faq"]["skipped_this_run"])
        self.assertEqual(result["targets"]["source_faq"]["current_hash"], "faq-hash")

    def test_no_browser_keeps_previous_results_of_browser_only_product(self):
        """回归：整产品都需浏览器时若直接清空 targets，本地无 playwright 的一次运行
        会把 CI 建立的监控覆盖从状态文件里抹掉（total_targets 缩水、覆盖被低估）。"""
        policy = {"policy_url": "https://example.com/main", "fetch_method": "browser"}
        prev = {"targets": {"main": {"url": "https://example.com/main", "status": "ok",
                                     "health": "ok", "current_hash": "abc",
                                     "last_good_at": "2026-01-01T00:00:00"}}}
        with contextlib.redirect_stdout(io.StringIO()):
            result = CHECK_UPDATES.check_product(
                "demo", policy, prev, 1, 0, no_browser=True)
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["targets"]["main"]["current_hash"], "abc")
        self.assertTrue(result["targets"]["main"]["skipped_this_run"])
        self.assertEqual(result["targets"]["main"]["last_good_at"], "2026-01-01T00:00:00")
        # 沿用的目标不算"本轮抓取降级"，不应凭空进健康队列
        self.assertEqual(result["health"], "ok")
        self.assertEqual(result["health_issues"], 0)


@unittest.skipIf(CHECK_UPDATES is None, "需要 requests 才能加载 check_updates.py")
class TestMonitorHealthQueue(unittest.TestCase):
    """健康队列：抓取坏了但政策没变时，必须有独立于待核实队列的可见信号。"""

    def _status(self, health, status="suspicious", message="抓取正文过短"):
        return {"demo": {"name": "Demo", "targets": {
            "main": {"url": "https://example.com/p", "health": health,
                     "status": status, "message": message,
                     "last_checked": "2026-01-02T00:00:00",
                     "last_good_at": "2026-01-01T00:00:00"}}}}

    def test_degraded_target_enters_health_queue(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "monitor_health.json")
            with mock.patch.object(CHECK_UPDATES, "HEALTH_FILE", path):
                items = CHECK_UPDATES.update_monitor_health(self._status("degraded"))
            self.assertEqual(list(items), ["demo:main"])
            item = items["demo:main"]
            self.assertEqual(item["health"], "degraded")
            self.assertEqual(item["consecutive_runs"], 1)
            self.assertEqual(item["last_good_at"], "2026-01-01T00:00:00")
            self.assertTrue(item["next_action"])

    def test_healthy_target_is_not_queued(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "monitor_health.json")
            with mock.patch.object(CHECK_UPDATES, "HEALTH_FILE", path):
                items = CHECK_UPDATES.update_monitor_health(self._status("ok", status="ok"))
            self.assertEqual(items, {})

    def test_initialized_and_rebaselined_are_not_queued(self):
        for health in ("initialized", "rebaselined"):
            with tempfile.TemporaryDirectory() as directory:
                path = os.path.join(directory, "monitor_health.json")
                with mock.patch.object(CHECK_UPDATES, "HEALTH_FILE", path):
                    items = CHECK_UPDATES.update_monitor_health(self._status(health, status="ok"))
                self.assertEqual(items, {}, f"{health} 不应进入健康队列")

    def test_recovered_target_leaves_queue_and_resets_counter(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "monitor_health.json")
            with mock.patch.object(CHECK_UPDATES, "HEALTH_FILE", path):
                CHECK_UPDATES.update_monitor_health(self._status("degraded"))
                # 第二轮仍坏：连续计数累加
                items = CHECK_UPDATES.update_monitor_health(self._status("degraded"))
                self.assertEqual(items["demo:main"]["consecutive_runs"], 2)
                # 恢复：条目应消失
                items = CHECK_UPDATES.update_monitor_health(self._status("ok", status="ok"))
                self.assertEqual(items, {})
                # 再坏：重新从 1 开始
                items = CHECK_UPDATES.update_monitor_health(self._status("no_baseline"))
                self.assertEqual(items["demo:main"]["consecutive_runs"], 1)

    def test_corrupt_health_file_is_rebuilt_not_fatal(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "monitor_health.json")
            with open(path, "w", encoding="utf-8") as f:
                f.write("not json")
            with mock.patch.object(CHECK_UPDATES, "HEALTH_FILE", path):
                with contextlib.redirect_stdout(io.StringIO()):
                    items = CHECK_UPDATES.update_monitor_health(self._status("blocked"))
            self.assertEqual(list(items), ["demo:main"])


class TestPartialRetry(unittest.TestCase):
    """局部重试：只重跑一个目标，不能把其他目标的历史结果冲掉。"""

    def test_merge_partial_product_keeps_untouched_targets(self):
        previous = {
            "name": "Demo", "status": "failed", "url": "https://example.com/main",
            "message": "旧", "last_checked": "2026-01-01T00:00:00",
            "targets": {
                "main": {"status": "ok", "health": "ok", "message": "内容未变化"},
                "tob": {"status": "failed", "health": "no_baseline", "message": "失败"},
            },
        }
        new = {"name": "Demo", "url": "https://example.com/main",
               "last_checked": "2026-01-02T00:00:00",
               "targets": {"tob": {"status": "ok", "health": "ok", "message": "内容未变化"}}}
        merged = CHECK_UPDATES.merge_partial_product(previous, new)
        self.assertEqual(sorted(merged["targets"]), ["main", "tob"])
        self.assertEqual(merged["status"], "ok")
        self.assertEqual(merged["message"], "内容未变化")
        # 原始入参不应被就地改写
        self.assertEqual(previous["status"], "failed")

    def test_merge_partial_product_marks_untouched_target_skipped(self):
        """--only 只检查产品内一个目标时，其余目标不是"又检查了一次"。"""
        previous = {"name": "Demo", "targets": {
            "main": {"status": "suspicious", "health": "degraded", "message": "超时"},
            "tob": {"status": "ok", "health": "ok", "message": "内容未变化"}}}
        new = {"name": "Demo", "targets": {
            "tob": {"status": "ok", "health": "ok", "message": "内容未变化"}}}
        merged = CHECK_UPDATES.merge_partial_product(previous, new)
        self.assertTrue(merged["targets"]["main"].get("skipped_this_run"))
        self.assertNotIn("skipped_this_run", merged["targets"]["tob"])

    def test_merge_partial_product_keeps_health_issue_of_other_target(self):
        previous = {"name": "Demo", "targets": {
            "main": {"status": "suspicious", "health": "no_baseline", "message": "空壳"},
            "tob": {"status": "failed", "health": "degraded", "message": "超时"}}}
        new = {"name": "Demo", "targets": {
            "tob": {"status": "ok", "health": "ok", "message": "内容未变化"}}}
        merged = CHECK_UPDATES.merge_partial_product(previous, new)
        self.assertEqual(merged["status"], "suspicious")
        self.assertEqual(merged["health"], "no_baseline")
        self.assertEqual(merged["health_issues"], 1)

    def test_aggregate_reports_health_issue_count(self):
        targets = {
            "main": {"status": "ok", "health": "ok"},
            "tob": {"status": "suspicious", "health": "degraded"},
        }
        status, summary, unhealthy = CHECK_UPDATES.aggregate_targets(targets)
        self.assertEqual(status, "suspicious")
        self.assertEqual(unhealthy, 1)
        self.assertIn("抓取降级", summary)
        self.assertEqual(CHECK_UPDATES.aggregate_health(targets), "degraded")

    def test_aggregate_health_prefers_most_severe(self):
        targets = {
            "main": {"status": "failed", "health": "degraded"},
            "tob": {"status": "failed", "health": "blocked"},
        }
        self.assertEqual(CHECK_UPDATES.aggregate_health(targets), "blocked")

    def test_only_filter_keeps_requested_targets(self):
        policy = {"policy_url": "https://example.com/main",
                  "versions": {"toc": {"policy_link": "https://example.com/toc"}}}
        result = CHECK_UPDATES.check_product("demo", policy, {}, 1, 0, only_keys=["toc"])
        self.assertEqual(list(result["targets"]), ["toc"])

    def test_unsupported_fetch_method_is_blocked_health(self):
        policy = {"policy_url": "https://example.com/main", "fetch_method": "selenium"}
        result = CHECK_UPDATES.check_product("demo", policy, {}, 1, 0)
        self.assertEqual(result["status"], "failed")
        self.assertEqual(result["health"], "blocked")

    def _run_main(self, argv, prev_products, policies, checked, result_factory=None,
                  previous_meta=None):
        """以受控替身运行 main()，返回 (退出码, 写出的 status 数据)。"""
        with tempfile.TemporaryDirectory() as directory:
            status_path = os.path.join(directory, "update_status.json")
            pending_path = os.path.join(directory, "pending_verification.json")
            health_path = os.path.join(directory, "monitor_health.json")

            def fake_check_product(pid, policy, prev, timeout, delay,
                                   no_browser=False, only_keys=None, scope="all"):
                checked.append((pid, only_keys, scope))
                if result_factory:
                    return result_factory(pid, policy)
                return {"name": pid, "status": "ok", "health": "ok", "health_issues": 0,
                        "url": policy.get("policy_url", ""), "message": "内容未变化",
                        "last_checked": "2026-01-02T00:00:00",
                        "targets": {"main": {"url": policy.get("policy_url", ""),
                                             "status": "ok", "health": "ok"}}}

            with mock.patch.object(CHECK_UPDATES, "STATUS_FILE", status_path), \
                 mock.patch.object(CHECK_UPDATES, "PENDING_FILE", pending_path), \
                 mock.patch.object(CHECK_UPDATES, "HEALTH_FILE", health_path), \
                 mock.patch.object(CHECK_UPDATES, "load_product_ids",
                                   return_value=list(policies)), \
                 mock.patch.object(CHECK_UPDATES, "load_previous_status",
                                   return_value={"products": prev_products,
                                                 "meta": previous_meta or {}}), \
                 mock.patch.object(CHECK_UPDATES, "load_policy",
                                   side_effect=lambda pid: policies[pid]), \
                 mock.patch.object(CHECK_UPDATES, "check_product", fake_check_product), \
                 mock.patch.object(CHECK_UPDATES, "prune_orphan_snapshots", return_value=0), \
                 mock.patch.object(sys, "argv", ["check_updates.py"] + argv):
                with contextlib.redirect_stdout(io.StringIO()):
                    code = CHECK_UPDATES.main()
            if not os.path.exists(status_path):
                return code, {}
            with open(status_path, encoding="utf-8") as f:
                return code, json.load(f)

    def test_only_rechecks_single_target_and_keeps_other_products(self):
        prev = {
            "alpha": {"name": "A", "status": "failed", "url": "https://a.com",
                      "targets": {"main": {"status": "failed", "health": "degraded",
                                           "url": "https://a.com"}}},
            "beta": {"name": "B", "status": "ok", "url": "https://b.com",
                     "targets": {"main": {"status": "ok", "health": "ok",
                                          "url": "https://b.com"}}},
        }
        policies = {"alpha": {"policy_url": "https://a.com"},
                    "beta": {"policy_url": "https://b.com"}}
        checked = []
        code, data = self._run_main(["--only", "alpha:main"], prev, policies, checked)
        self.assertEqual(checked, [("alpha", {"main"}, "all")])  # 只检查了 alpha 的 main
        self.assertTrue(data["meta"]["partial_run"])
        self.assertEqual(data["products"]["alpha"]["status"], "ok")
        # 未检查的产品保持原样，且不被清空
        self.assertEqual(data["products"]["beta"]["status"], "ok")
        self.assertEqual(data["meta"]["total_targets"], 2)

    def test_products_flag_does_not_prune_orphan_snapshots(self):
        policies = {"alpha": {"policy_url": "https://a.com"}}
        prev = {"alpha": {"name": "A", "status": "ok", "url": "https://a.com",
                          "targets": {"main": {"status": "ok", "health": "ok"}}}}
        with mock.patch.object(CHECK_UPDATES, "prune_orphan_snapshots") as prune:
            checked = []
            with tempfile.TemporaryDirectory() as directory:
                with mock.patch.object(CHECK_UPDATES, "STATUS_FILE",
                                       os.path.join(directory, "s.json")), \
                     mock.patch.object(CHECK_UPDATES, "PENDING_FILE",
                                       os.path.join(directory, "p.json")), \
                     mock.patch.object(CHECK_UPDATES, "HEALTH_FILE",
                                       os.path.join(directory, "h.json")), \
                     mock.patch.object(CHECK_UPDATES, "load_product_ids",
                                       return_value=["alpha"]), \
                     mock.patch.object(CHECK_UPDATES, "load_previous_status",
                                       return_value={"products": prev}), \
                     mock.patch.object(CHECK_UPDATES, "load_policy",
                                       return_value=policies["alpha"]), \
                     mock.patch.object(CHECK_UPDATES, "check_product",
                                       side_effect=lambda pid, *a, **kw: {
                                           "name": "A", "status": "ok", "health": "ok",
                                           "health_issues": 0, "url": "https://a.com",
                                           "message": "内容未变化",
                                           "targets": {"main": {"status": "ok",
                                                                "health": "ok"}}}), \
                     mock.patch.object(sys, "argv", ["check_updates.py", "--products", "alpha"]):
                    with contextlib.redirect_stdout(io.StringIO()):
                        CHECK_UPDATES.main()
        prune.assert_not_called()

    def test_fail_on_error_counts_failed_targets_hidden_by_changed_product(self):
        policies = {"alpha": {"policy_url": "https://a.com"}}

        def mixed(pid, policy):
            return {"name": pid, "status": "changed", "health": "degraded",
                    "health_issues": 1, "url": policy["policy_url"], "message": "mixed",
                    "targets": {
                        "main": {"url": policy["policy_url"], "status": "changed", "health": "ok"},
                        "tob": {"url": "https://a.com/tob", "status": "failed", "health": "degraded"},
                    }}

        code, data = self._run_main(
            ["--fail-on-error"], {}, policies, [], result_factory=mixed)
        self.assertEqual(code, 1)
        self.assertEqual(data["meta"]["failed"], 0)
        self.assertEqual(data["meta"]["failed_targets"], 1)

    def test_fail_on_error_ignores_failures_from_unchecked_targets(self):
        prev = {"beta": {"name": "B", "status": "failed", "targets": {
            "main": {"status": "failed", "health": "degraded", "url": "https://b.com"},
        }}}
        policies = {"alpha": {"policy_url": "https://a.com"},
                    "beta": {"policy_url": "https://b.com"}}
        code, data = self._run_main(
            ["--only", "alpha:main", "--fail-on-error"], prev, policies, [])
        self.assertEqual(code, 0)
        self.assertEqual(data["meta"]["failed_targets"], 0)
        self.assertTrue(data["products"]["beta"]["targets"]["main"]["skipped_this_run"])

    def test_local_partial_run_preserves_ci_run_metadata_and_unchecked_flags(self):
        prev = {
            "trae": {"name": "Trae", "status": "ok", "targets": {
                "main": {"url": "https://trae.cn/privacy", "status": "ok", "health": "ok",
                         "monitor_scope": "local", "skipped_this_run": True},
                "toc": {"url": "https://trae.cn/privacy", "status": "ok", "health": "ok",
                        "monitor_scope": "ci"},
            }},
            "beta": {"name": "Beta", "status": "ok", "targets": {
                "main": {"url": "https://b.com", "status": "ok", "health": "ok"},
            }},
        }
        policies = {"trae": {"policy_url": "https://trae.cn/privacy",
                             "targets": {"main": {"monitor_scope": "local"}},
                             "versions": {"toc": {"policy_link": "https://trae.cn/privacy"}}},
                    "beta": {"policy_url": "https://b.com"}}

        def local_result(pid, policy):
            return {"name": pid, "status": "ok", "health": "ok", "health_issues": 0,
                    "url": policy["policy_url"], "message": "ok", "targets": {
                        "main": {"url": policy["policy_url"], "status": "ok", "health": "ok",
                                 "monitor_scope": "local"},
                        "toc": {"url": "https://trae.cn/privacy", "status": "ok", "health": "ok",
                                "monitor_scope": "ci"},
                    }}

        code, data = self._run_main(
            ["--scope", "local", "--only", "trae:main"], prev, policies, [],
            result_factory=local_result,
            previous_meta={"last_run": "2026-11-28T19:42:04+08:00"})
        self.assertEqual(code, 0)
        self.assertEqual(data["meta"]["last_run"], "2026-11-28T19:42:04+08:00")
        self.assertIn("last_local_run", data["meta"])
        self.assertNotIn("skipped_this_run", data["products"]["trae"]["targets"]["main"])
        self.assertNotIn("skipped_this_run", data["products"]["trae"]["targets"]["toc"])
        self.assertNotIn("skipped_this_run", data["products"]["beta"]["targets"]["main"])

    def test_unknown_only_target_product_is_rejected(self):
        policies = {"alpha": {"policy_url": "https://a.com"}}
        code, _ = self._run_main(["--only", "nope:main"], {}, policies, [])
        self.assertEqual(code, 2)

    def test_only_requires_pid_key_format(self):
        policies = {"alpha": {"policy_url": "https://a.com"}}
        code, _ = self._run_main(["--only", "alpha"], {}, policies, [])
        self.assertEqual(code, 2)

    def test_browser_render_always_takes_all_attempts(self):
        """回归：曾用"正文超过固定阈值就提前退出"来省时间。
        各页面完整正文长度差异极大（实测同页 9500 / 56422 字符两种结果），
        固定阈值会把渲染未完成的中间态写进基线，之后每轮都误报 changed。"""
        self.assertGreaterEqual(CHECK_UPDATES.BROWSER_RENDER_ATTEMPTS, 3)
        source = open(CHECK_UPDATES.__file__, encoding="utf-8").read()
        fetch_browser_src = source.split("def fetch_browser(")[1].split("\ndef ")[0]
        self.assertNotIn("break", fetch_browser_src,
                         "fetch_browser 不应再按长度提前退出渲染重试")

    def test_browser_picks_longest_render(self):
        """三次渲染取正文最长的一次：残缺渲染不得污染基线。"""
        best, length = CHECK_UPDATES.pick_longest_render(
            [(100, "<p>壳</p>"), (56422, "<p>完整协议</p>"), (9500, "<p>半截</p>")])
        self.assertEqual(best, "<p>完整协议</p>")
        self.assertEqual(length, 56422)

    def test_browser_picks_longest_when_all_renders_are_shells(self):
        best, length = CHECK_UPDATES.pick_longest_render([(0, "<p></p>"), (12, "<p>x</p>")])
        self.assertEqual(best, "<p>x</p>")
        self.assertEqual(length, 12)

    def test_browser_picks_longest_with_empty_render_list(self):
        self.assertEqual(CHECK_UPDATES.pick_longest_render([]), (None, -1))

    def test_unreachable_host_stops_retrying_after_budget(self):
        """域名整体不可达时（受限网络下的境外政策站点）必须有墙钟预算，
        否则单个死目标的重试会吃掉整轮监控的时间预算。"""
        calls = []
        budget = CHECK_UPDATES.RETRY_BUDGET_SECONDS

        def always_timeout(url, etag, last_modified, timeout):
            calls.append(1)
            raise CHECK_UPDATES.requests.exceptions.ConnectTimeout("timed out")

        # 第一次 monotonic（记录起点）返回 0，第二次（检查预算）返回已超预算
        with mock.patch.object(CHECK_UPDATES, "fetch_url", always_timeout), \
             mock.patch.object(CHECK_UPDATES.time, "sleep", lambda s: None), \
             mock.patch.object(CHECK_UPDATES.time, "monotonic",
                               side_effect=[0.0, budget + 1]):
            with self.assertRaises(CHECK_UPDATES.requests.exceptions.ConnectTimeout):
                CHECK_UPDATES.fetch_with_retry("https://unreachable.example/p", None, None, 5)
        self.assertEqual(len(calls), 1, "超出预算后不应继续重试")

    def test_connect_timeout_is_capped(self):
        """requests 会按解析出的每个地址依次连接，必须单独收紧连接阶段超时。"""
        self.assertLessEqual(CHECK_UPDATES.CONNECT_TIMEOUT_CAP, 10)
        self.assertGreater(CHECK_UPDATES.CONNECT_TIMEOUT_CAP, 0)


class TestSiteConsistency(unittest.TestCase):
    """站点层面的跨文件一致性——这几项都是此前真实出过问题的地方。"""

    HTML_LINK = re.compile(r'(?:href|src)="([^"]+)"')
    VERSION = re.compile(r"\?v=(\d{8}-\d+)")

    def html_files(self):
        files = []
        for root, dirs, names in os.walk(SITE_DIR):
            dirs[:] = [d for d in dirs if d != "internal"]  # 内部底稿不发布
            files.extend(os.path.join(root, n) for n in names if n.endswith(".html"))
        return files

    def test_local_links_resolve(self):
        """docs 页曾引用 ../site/css/style.css，部署后是死链 → 页面无样式。

        site/p/*.html 用 <base href="../"> 改变了解析基准，这里必须遵循它，
        否则这些页面里的 css/js 会被误判为死链。
        """
        broken = []
        for path in self.html_files():
            with open(path, encoding="utf-8") as f:
                content = f.read()
            root = os.path.dirname(path)
            base = re.search(r'<base href="([^"]+)"', content)
            if base and not base.group(1).startswith(("http://", "https://", "/")):
                root = os.path.normpath(os.path.join(root, base.group(1)))
            for target in self.HTML_LINK.findall(content):
                if target.startswith(("http://", "https://", "data:", "mailto:", "#")):
                    continue
                resolved = os.path.normpath(
                    os.path.join(root, target.split("?")[0]))
                if not os.path.exists(resolved):
                    broken.append(f"{os.path.relpath(path, BASE_DIR)} -> {target}")
        self.assertEqual(broken, [], f"无法解析的资源引用：{broken}")

    def test_asset_version_is_consistent(self):
        """同一份 CSS/JS 不能有两个版本号：会重复下载，也可能命中旧缓存导致详情页报错。"""
        versions = set()
        for path in self.html_files():
            with open(path, encoding="utf-8") as f:
                versions.update(self.VERSION.findall(f.read()))
        self.assertEqual(len(versions), 1, f"资源版本号不统一：{sorted(versions)}")

    def test_sitemap_matches_products(self):
        with open(os.path.join(SITE_DIR, "sitemap.xml"), encoding="utf-8") as f:
            sitemap_ids = set(re.findall(r"p/([a-z0-9-]+)\.html", f.read()))
        with open(os.path.join(DATA_DIR, "products.json"), encoding="utf-8") as f:
            data_ids = set(json.load(f)["products"])
        self.assertEqual(sitemap_ids, data_ids, "sitemap 与 products.json 产品 id 不一致")

    def test_product_pages_are_static_and_self_describing(self):
        """每个产品都要有独立静态页：唯一 title/OG/canonical，无 JS 也能读到摘要。"""
        with open(os.path.join(DATA_DIR, "products.json"), encoding="utf-8") as f:
            ids = json.load(f)["products"]
        missing = []
        for pid in ids:
            path = os.path.join(SITE_DIR, "p", pid + ".html")
            if not os.path.exists(path):
                missing.append(pid)
                continue
            with open(path, encoding="utf-8") as f:
                content = f.read()
            self.assertIn(f'<body data-product-id="{pid}">', content)
            self.assertIn('<base href="../">', content)
            self.assertIn(f"https://838860610.github.io/ai-policy-tracker/p/{pid}.html", content)
            self.assertIn("<noscript>", content)
            self.assertNotIn("产品详情——AI 用户政策追踪器", content)
        self.assertEqual(missing, [], f"缺少产品静态页：{missing}")

    def test_product_pages_are_up_to_date(self):
        """模板或数据改动后必须重新生成，避免静态页与 detail.html 漂移。"""
        module = load_script("gen_product_pages")
        old_argv = sys.argv
        try:
            sys.argv = ["gen_product_pages.py", "--check"]
            self.assertEqual(module.main(), 0)
        finally:
            sys.argv = old_argv

    def test_public_product_counts_match_data(self):
        index = load_json(os.path.join(DATA_DIR, "products.json"))
        count = len(index["products"])
        version_count = sum(
            len((load_json(os.path.join(POLICIES_DIR, pid + ".json")).get("versions") or {}))
            for pid in index["products"]
        )
        for filename in ("README.md", "README.en.md", "site/index.html", "site/docs/methodology.md"):
            with open(os.path.join(BASE_DIR, filename), encoding="utf-8") as f:
                content = f.read()
            self.assertIn(str(count), content, f"{filename} 未同步产品数量")
        with open(os.path.join(BASE_DIR, "README.en.md"), encoding="utf-8") as f:
            self.assertIn(str(version_count), f.read())

    def test_push_jobs_keep_checkout_credentials(self):
        """回归：ci.yml 的 publish job 与 monitor.yml 都要 `git push` 生成物，
        但 checkout 写了 persist-credentials: false，push 会报
        "could not read Username for 'https://github.com'"——监控结果因此从未
        真正提交入库（仓库里历史上没有任何 bot 提交）。不 push 的 job 才关凭据。

        用标准库按缩进切 job（不引入 PyYAML 依赖），逐 job 检查其 checkout 步骤。
        """
        wf_dir = os.path.join(BASE_DIR, ".github", "workflows")
        checked = 0
        for name in ("ci.yml", "monitor.yml", "deploy.yml"):
            path = os.path.join(wf_dir, name)
            with open(path, encoding="utf-8") as f:
                lines = f.read().splitlines()

            # 顶层 job 定义行形如 "  job-name:"（2 空格缩进）
            starts = [i for i, ln in enumerate(lines)
                      if re.match(r"^  [A-Za-z0-9_-]+:\s*$", ln)]
            for pos, start in enumerate(starts):
                end = starts[pos + 1] if pos + 1 < len(starts) else len(lines)
                job_name = lines[start].strip().rstrip(":")
                body = "\n".join(lines[start:end])
                if "git push" not in body:
                    continue
                checked += 1
                # 在该 job 内定位 checkout 步骤及其 with: 块
                for i in range(start, end):
                    if not re.match(r"^\s*- uses:\s*actions/checkout", lines[i]):
                        continue
                    block = []
                    for j in range(i, min(i + 4, end)):
                        if j > i and re.match(r"^\s*- (uses|name):", lines[j]):
                            break
                        block.append(lines[j])
                    self.assertNotIn(
                        "persist-credentials: false", "\n".join(block),
                        f"{name}: job {job_name} 要 git push 却关掉了 checkout 凭据，"
                        "push 会失败（且监控结果不会入库）")
        self.assertGreaterEqual(checked, 2, "未找到含 git push 的 job，测试本身可能失效")

    def test_ci_syncs_before_generating_artifacts(self):
        with open(os.path.join(BASE_DIR, ".github", "workflows", "ci.yml"),
                  encoding="utf-8") as f:
            ci = f.read()
        sync_pos = ci.index("git pull --rebase origin main")
        generate_pos = ci.index("python scripts/gen_data_bundle.py")
        self.assertLess(sync_pos, generate_pos,
                        "CI 必须在生成前同步 main，不能把旧真源产物 rebase 到新提交")

    def test_ci_supports_manual_dispatch(self):
        with open(os.path.join(BASE_DIR, ".github", "workflows", "ci.yml"),
                  encoding="utf-8") as f:
            ci = f.read()
        self.assertIn("workflow_dispatch:", ci)

    def test_monitor_marks_start_for_fresh_notifications(self):
        with open(os.path.join(BASE_DIR, ".github", "workflows", "monitor.yml"),
                  encoding="utf-8") as f:
            monitor = f.read()
        self.assertIn("MONITOR_STARTED_AT", monitor)
        self.assertIn("MONITOR_STARTED_AT: ${{ env.MONITOR_STARTED_AT }}", monitor)

    def test_browser_route_checks_dns_for_subresources(self):
        with open(CHECK_UPDATES.__file__, encoding="utf-8") as f:
            source = f.read()
        route = source.split("def safe_route(route):", 1)[1].split("page.route", 1)[0]
        self.assertIn("resolve_dns=True", route)

    def test_local_monitor_commit_is_limited_to_monitor_paths(self):
        with open(os.path.join(BASE_DIR, "scripts", "local_monitor.sh"),
                  encoding="utf-8") as f:
            script = f.read()
        self.assertIn('git diff --cached --quiet -- "${MONITOR_PATHS[@]}"', script)
        self.assertIn('-- "${MONITOR_PATHS[@]}"', script)

    def test_deploy_workflow_names_match(self):
        wf_dir = os.path.join(BASE_DIR, ".github", "workflows")

        def name_of(filename):
            with open(os.path.join(wf_dir, filename), encoding="utf-8") as f:
                for line in f:
                    m = re.match(r"^name:\s*(.+?)\s*$", line)
                    if m:
                        return m.group(1)
            return None

        with open(os.path.join(wf_dir, "deploy.yml"), encoding="utf-8") as f:
            deploy = f.read()
        block = re.search(r"workflows:\s*\[([^\]]*)\]", deploy)
        self.assertIsNotNone(block, "deploy.yml 缺少 workflow_run.workflows")
        referenced = set(re.findall(r'"([^"]+)"', block.group(1)))
        expected = {name_of("ci.yml"), name_of("monitor.yml")}
        self.assertEqual(referenced, expected,
                         f"部署触发的工作流名不匹配：引用 {referenced}，实际 {expected}")

    def test_deploy_runs_after_monitor_failure(self):
        """回归：单个目标抓取超时会让 monitor.yml 失败，但结果与快照已经提交；
        部署若只认 conclusion == 'success'，线上数据会被一个超时冻结一周。"""
        with open(os.path.join(BASE_DIR, ".github", "workflows", "deploy.yml"),
                  encoding="utf-8") as f:
            deploy = f.read()
        self.assertIn("github.event.workflow_run.name == '政策更新监控'", deploy)
        self.assertIn("github.event.workflow_run.conclusion == 'failure'", deploy)
        # 数据校验失败仍不能部署
        self.assertIn("github.event.workflow_run.conclusion == 'success'", deploy)

    def test_deploy_retries_when_artifact_listing_lags(self):
        """回归：upload-pages-artifact 上传成功后，Actions 产物后端（Twirp results
        service）可能尚未列出该产物，紧随其后查询的 deploy-pages 会拿到 0 条并报
        "No artifacts named github-pages were found"（2026-11-28、2026-12-07 各一次，
        手动重跑即成功）。部署必须允许首次失败后自动重试，否则整轮部署失败、
        线上数据停留在上一轮监控结果。"""
        with open(os.path.join(BASE_DIR, ".github", "workflows", "deploy.yml"),
                  encoding="utf-8") as f:
            deploy = f.read()
        self.assertEqual(deploy.count("uses: actions/deploy-pages@v5"), 2,
                         "deploy.yml 应有首次部署 + 重试两次 deploy-pages")
        first_pos = deploy.index("- id: deployment\n")
        retry_pos = deploy.index("id: deployment_retry")
        self.assertLess(first_pos, retry_pos, "重试步骤必须排在首次部署之后")
        # 首次部署不 continue-on-error 的话，步骤失败会直接终止 job，重试永远不会执行
        self.assertIn("continue-on-error: true", deploy[first_pos:retry_pos],
                      "首次部署必须 continue-on-error: true 才能走到重试步骤")
        self.assertIn("if: steps.deployment.outcome == 'failure'", deploy,
                      "重试必须只在首次部署失败时执行（用 outcome 而非 conclusion）")
        # 首次失败时 page_url 为空，环境 URL 要能回退到重试步骤的输出
        self.assertIn("steps.deployment_retry.outputs.page_url", deploy,
                      "environment.url 必须能回退到重试步骤的 page_url")

    def test_bundle_is_slim_and_complete(self):
        """bundle 只服务首页，不应携带长条款原文；但产品数必须与索引一致。"""
        with open(os.path.join(BASE_DIR, "site", "generated", "bundle.json"), encoding="utf-8") as f:
            bundle = json.load(f)
        with open(os.path.join(DATA_DIR, "products.json"), encoding="utf-8") as f:
            ids = json.load(f)["products"]
        self.assertEqual([p["id"] for p in bundle["policies"]], ids)
        for policy in bundle["policies"]:
            for version in (policy.get("versions") or {}).values():
                self.assertNotIn("key_clauses", version, "bundle 不应包含长条款原文")
                self.assertIn("training_status", version)
                self.assertIn(version["training_status"], {
                    "explicit_no", "default_off_opt_in", "default_on_opt_out",
                    "explicit_yes", "unknown", "inferred",
                })

    def test_bundle_values_match_source_data(self):
        with open(os.path.join(BASE_DIR, "site", "generated", "bundle.json"), encoding="utf-8") as f:
            bundle = json.load(f)
        with open(os.path.join(DATA_DIR, "products.json"), encoding="utf-8") as f:
            source_ids = json.load(f)["products"]
        source_by_id = {
            pid: load_json(os.path.join(POLICIES_DIR, pid + ".json")) for pid in source_ids
        }
        bundle_module = load_script("gen_data_bundle")
        policy_logic = bundle_module.policy_logic  # 共享推导逻辑（bundle 经它计算 training_status）
        top_fields = ("name", "company", "region", "icon", "toc_note", "tob_note")
        version_fields = ("label", "used_for_training", "training_status", "opt_out",
                          "deidentified", "data_retention", "risk_level")
        for slim in bundle["policies"]:
            source = source_by_id[slim["id"]]
            for field in top_fields:
                self.assertEqual(slim.get(field), source.get(field))
            for tier in ("toc", "tob"):
                source_version = (source.get("versions") or {}).get(tier) or {}
                slim_version = (slim.get("versions") or {}).get(tier) or {}
                if not source_version and not slim_version:
                    continue
                for field in version_fields:
                    expected = source_version.get(field)
                    if field == "training_status":
                        expected = policy_logic.infer_training_status(source_version)
                    self.assertEqual(slim_version.get(field), expected)

    def test_docs_do_not_reintroduce_stale_flow_claims(self):
        docs = [
            "AGENTS.md", "README.md", "README.en.md", "CONTRIBUTING.md",
            "docs/architecture.md", "docs/architecture.html",
            "site/docs/data-pipeline.md", "site/docs/update-monitoring.md",
        ]
        for rel in docs:
            with open(os.path.join(BASE_DIR, rel), encoding="utf-8") as f:
                content = f.read()
            self.assertNotRegex(content, r"\b(?:141|150|170) 项", rel)
        with open(os.path.join(BASE_DIR, "site", "docs", "data-pipeline.md"),
                  encoding="utf-8") as f:
            pipeline = f.read()
        self.assertIn("详情页额外读 data/policies/{id}.json + pending_verification.json + monitor_health.json",
                      pipeline)
        self.assertIn("先同步最新 main", pipeline)
        self.assertNotIn("生成后复验，再 `git pull --rebase --autostash origin main`", pipeline)

    def test_published_docs_have_no_stale_wording(self):
        """文档页须反映新流程：提及本地 skill，不得残留 analyze_changes/change_reports/未来功能。"""
        path = os.path.join(SITE_DIR, "docs", "update-monitoring.html")
        with open(path, encoding="utf-8") as f:
            content = f.read()
        self.assertNotIn("未来功能", content)
        self.assertNotIn("analyze_changes", content)
        self.assertNotIn("change_reports", content)
        self.assertIn("policy-change-verify", content)


class TestSecretLeakGuard(unittest.TestCase):
    """隐私泄漏防线（铁律的机器强制层）。

    AGENTS.md §9 与 SECURITY.md「提交与推送的隐私检查」规定：每次 commit/push
    前必须自检提交内容不含个人隐私与凭据密钥。CI 每次 push 都跑全量测试，
    本组用例因此等于推送级强制检查。

    设计原则：只匹配高置信度模式（凭据格式、私人邮箱域名、密钥类文件名），
    不做低置信度泛匹配（如 /Users/ 路径），避免把政策原文中的公开联系方式
    （客服邮箱、热线等）误判为泄漏；低置信度痕迹由 AGENTS.md §9 的人工自查
    命令覆盖。
    """

    # 高置信度凭据格式（公开政策原文中几乎不可能出现）
    SECRET_PATTERNS = [
        ("PEM 私钥块", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
        ("AWS Access Key ID", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
        ("GitHub token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}\b")),
        ("Slack token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b")),
        ("Google API key", re.compile(r"\bAIza[0-9A-Za-z_-]{30,}\b")),
        ("OpenAI key", re.compile(r"\bsk-[A-Za-z0-9]{20,}\b")),
        ("OpenAI project key", re.compile(r"\bsk-proj-[A-Za-z0-9_-]{20,}\b")),
        ("Stripe live key", re.compile(r"\b[sr]k_live_[A-Za-z0-9]{16,}\b")),
    ]
    # 私人邮箱域名：数据里的客服邮箱均为企业/平台域名，出现私人域名即可疑
    PERSONAL_EMAIL = re.compile(
        r"@(?:qq|foxmail|gmail|163|126|outlook|hotmail|icloud)\.(?:com|cn)\b", re.I)
    # 不应入库的密钥/环境文件（按文件名匹配）
    SECRET_FILENAMES = re.compile(
        r"^(?:\.env(?:\.[^./]+)?|id_rsa|id_dsa|id_ed25519|id_ecdsa)(?:\.pub)?$"
        r"|\.(?:pem|p12|pfx|keystore|kdbx)$")
    # 显式白名单：仅限必须展示禁止模式的规范文档，须写明理由；当前为空
    ALLOWLIST = set()

    def _tracked_files(self):
        out = subprocess.run(
            ["git", "ls-files", "-z"], cwd=BASE_DIR,
            capture_output=True, check=True)
        return sorted(p for p in out.stdout.decode("utf-8", "ignore").split("\0") if p)

    def test_no_secret_files_tracked(self):
        """密钥/环境变量文件不得入库。"""
        offenders = [p for p in self._tracked_files()
                     if self.SECRET_FILENAMES.search(os.path.basename(p))]
        self.assertEqual(offenders, [],
                         "以下文件疑似密钥/环境文件，禁止入库：%s" % offenders)

    def test_tracked_files_have_no_credential_patterns(self):
        """全仓库（git track 范围）不得出现高置信度凭据模式。"""
        hits = []
        for rel in self._tracked_files():
            if rel in self.ALLOWLIST:
                continue
            path = os.path.join(BASE_DIR, rel)
            if not os.path.isfile(path):
                continue
            with open(path, "rb") as f:
                raw = f.read()
            if b"\x00" in raw:
                continue  # 二进制文件跳过
            text = raw.decode("utf-8", "ignore")
            for label, pattern in self.SECRET_PATTERNS:
                m = pattern.search(text)
                if m:
                    hits.append(f"{rel}: {label} ({m.group(0)[:8]}…)")
            if self.PERSONAL_EMAIL.search(text):
                m = self.PERSONAL_EMAIL.search(text)
                hits.append(f"{rel}: 私人邮箱域名（{m.group(0)}）")
        self.assertEqual(hits, [],
                         "发现疑似隐私泄漏/凭据入库（处置：凭据立即作废轮换，"
                         "而不是删提交；详见 SECURITY.md）：%s" % hits)


if __name__ == "__main__":
    unittest.main(verbosity=2)
