"""界面结构与产物：资源、账号行、主题、截图。"""

import unittest


class AssetTests(unittest.TestCase):
    """界面产物。CI 会检查它们和源码同步，这里检查它们本身有效。"""

    def test_favicon_is_valid_svg(self):
        from pathlib import Path

        root = Path(__file__).resolve().parent.parent
        for name in ("web/src/favicon.svg", "web/dist/favicon.svg"):
            path = root / name
            self.assertTrue(path.exists(), f"缺少 {name}")
            text = path.read_text(encoding="utf-8")
            self.assertIn("<svg", text)
            self.assertIn('xmlns="http://www.w3.org/2000/svg"', text)
            # 标签要闭合，否则某些浏览器会整块丢弃
            self.assertEqual(text.count("<svg"), text.count("</svg>"))

    def test_favicon_is_linked_in_both_pages(self):
        from pathlib import Path

        root = Path(__file__).resolve().parent.parent
        for name in ("web/src/index.html", "web/src/login.html"):
            text = (root / name).read_text(encoding="utf-8")
            self.assertIn('rel="icon"', text, f"{name} 缺少 favicon 链接")
            self.assertIn("/favicon.svg", text)

    def test_favicon_has_no_background_plate(self):
        """图标不能铺底色。

        之前垫了一层深色纸底，结果在浅色标签栏上看起来就是一圈黑边。
        朱红本身在两种标签栏上都够醒目，不需要衬底。
        """
        from pathlib import Path

        root = Path(__file__).resolve().parent.parent
        text = (root / "web/src/favicon.svg").read_text(encoding="utf-8")
        # 不允许铺满整个 viewBox 的 32×32 底块
        self.assertNotIn('width="32" height="32" rx="7"', text)
        self.assertNotIn('fill="#14120f"', text)

    def test_favicon_keeps_safe_margin(self):
        """图标本体要留一点边距，否则圆角会被裁掉。"""
        import re
        from pathlib import Path

        root = Path(__file__).resolve().parent.parent
        text = (root / "web/src/favicon.svg").read_text(encoding="utf-8")
        match = re.search(r'<rect x="(\d+)" y="(\d+)" width="(\d+)" height="(\d+)"', text)
        self.assertIsNotNone(match, "找不到图标本体的 rect")
        x, y, w, h = (int(g) for g in match.groups())
        # 不能贴到 0，也不能超出 32
        self.assertGreater(x, 0)
        self.assertGreater(y, 0)
        self.assertLessEqual(x + w, 32)
        self.assertLessEqual(y + h, 32)

    def test_no_stray_text_in_heading(self):
        """副标题不该带调试残留（曾经出现过「盖一个章 v2」）。"""
        from pathlib import Path

        root = Path(__file__).resolve().parent.parent
        text = (root / "web/src/index.html").read_text(encoding="utf-8")
        self.assertIn("每个账号每天盖一个章", text)
        self.assertNotIn("盖一个章 v", text)


class MergedAccountRowTests(unittest.TestCase):
    """账号与积分合并在一行。同一个账号出现在两处会让人来回对照，
    账号一多两个列表各自滚动更找不到东西。"""

    def test_no_separate_credits_section(self):
        from pathlib import Path

        root = Path(__file__).resolve().parent.parent
        text = (root / "web/src/index.html").read_text(encoding="utf-8")
        # 独立的「各账号积分」区块应已删除
        self.assertNotIn('id="credits-accounts"', text)
        self.assertNotIn('id="cred-list"', text)
        # 合计区块保留
        self.assertIn('id="credits-summary"', text)

    def test_delete_button_inside_summary(self):
        """删除按钮必须在 summary 内部。

        details 折叠时会隐藏 summary 之外的所有子元素 —— 放外面就点不到了，
        而且这个问题在展开状态下看不出来，只有折叠时才暴露。
        """
        from pathlib import Path

        root = Path(__file__).resolve().parent.parent
        text = (root / "web/src/index.html").read_text(encoding="utf-8")
        self.assertIn('data-del=', text)
        head_start = text.index("const head = ")
        summary_start = text.index('<summary class="acct-summary">${head}${actions}</summary>')
        self.assertLess(head_start, summary_start)

    def test_delete_click_does_not_toggle_details(self):
        """点删除不该顺带折叠。"""
        from pathlib import Path

        root = Path(__file__).resolve().parent.parent
        text = (root / "web/src/index.html").read_text(encoding="utf-8")
        self.assertIn("event.preventDefault()", text)
        self.assertIn("event.stopPropagation()", text)

    def test_actions_are_siblings_not_absolute(self):
        """删除与展开箭头必须在同一个 flex 操作区里。

        之前两个都用绝对定位、各算各的 top，永远对不齐 —— 视觉上就是「错位」。
        放进同一个 flex 容器后，垂直对齐由布局保证，不靠手调像素。
        """
        from pathlib import Path

        root = Path(__file__).resolve().parent.parent
        text = (root / "web/src/index.html").read_text(encoding="utf-8")

        # 两者都在 acct-actions 里
        self.assertIn('class="acct-actions"', text)
        actions_idx = text.index('class="acct-actions"')
        self.assertIn("data-del=", text[actions_idx:actions_idx + 400])
        self.assertIn("acct-caret", text[actions_idx:actions_idx + 400])

        # 不该再有绝对定位的删除按钮 / ::after 箭头
        css = text[text.index("<style>") : text.index("</style>")]
        block = css.split(".acct-summary {")[1].split(".acct-name")[0]
        self.assertNotIn("position: absolute", block)

    def test_padding_on_row_not_container(self):
        """留白必须在 summary 上，不是外层容器。

        放外层的话 hover 背景只盖内容区、不含上下留白，看起来像浮在半空；
        而且元素会贴到行边。
        """
        import re
        from pathlib import Path

        root = Path(__file__).resolve().parent.parent
        text = (root / "web/src/index.html").read_text(encoding="utf-8")
        # 只取 <style> 块，避开 head 里的主题脚本和底部的页面脚本
        css = text[text.index("<style>") : text.index("</style>")]

        # .acct 本身不该有 padding（留白交给 summary / acct-plain）
        block = re.search(r"\.acct \{(.*?)\}", css, re.S)
        self.assertIsNotNone(block, "找不到 .acct 规则")
        self.assertNotIn("padding", block.group(1))

        # summary 与 plain 共享一段带 padding 的规则
        shared = re.search(r"\.acct-summary,\s*\.acct-plain \{(.*?)\}", css, re.S)
        self.assertIsNotNone(shared, "找不到 summary/plain 共享的留白规则")
        self.assertIn("padding", shared.group(1))


class ThemeTests(unittest.TestCase):
    """明暗切换。两套配色都在 CSS 变量里，切换只改 data-theme。"""

    def test_both_themes_defined(self):
        from pathlib import Path

        root = Path(__file__).resolve().parent.parent
        css = (root / "web/src/input.css").read_text(encoding="utf-8")
        # 浅色在 @theme，深色在 [data-theme="dark"]
        self.assertIn("--color-paper:", css)
        self.assertIn(':root[data-theme="dark"]', css)
        # 关键变量两套都要有，漏一个会让某个元素在深色下「消失」
        for var in ("--color-paper", "--color-ink", "--color-seal", "--color-rule"):
            self.assertGreaterEqual(
                css.count(f"{var}:"), 2, f"{var} 只定义了一套配色"
            )

    def test_theme_set_before_css_loads(self):
        """主题必须在 head 里同步设置，否则刷新时会先闪一下另一套配色。"""
        from pathlib import Path

        root = Path(__file__).resolve().parent.parent
        for name in ("web/src/index.html", "web/src/login.html"):
            text = (root / name).read_text(encoding="utf-8")
            head = text[:text.index("</head>")]
            self.assertIn("data-theme", head, f"{name} 没在 head 里设主题")
            # 要在 CSS 之前执行
            css_pos = head.index('href="/assets/app.css"')
            script_pos = head.index("data-theme")
            self.assertLess(script_pos, css_pos, f"{name} 的主题脚本在 CSS 之后执行")

    def test_theme_choice_persists(self):
        from pathlib import Path

        root = Path(__file__).resolve().parent.parent
        for name in ("web/src/index.html", "web/src/login.html"):
            text = (root / name).read_text(encoding="utf-8")
            self.assertIn("buddycron-theme", text, f"{name} 没持久化主题选择")

    def test_both_pages_share_theme_key(self):
        """两页共用同一个 localStorage 键，否则登录前后配色会跳。"""
        from pathlib import Path

        root = Path(__file__).resolve().parent.parent
        keys = set()
        for name in ("web/src/index.html", "web/src/login.html"):
            text = (root / name).read_text(encoding="utf-8")
            import re
            keys.update(re.findall(r"localStorage\.(?:getItem|setItem)\('([^']+)'", text))
        self.assertEqual(keys, {"buddycron-theme"})


class ScreenshotTests(unittest.TestCase):
    """README 里引用的截图必须真实存在。

    图片链接失效不会让任何测试失败，但会让首页看起来像半成品。
    """

    def test_all_referenced_screenshots_exist(self):
        import re
        from pathlib import Path

        root = Path(__file__).resolve().parent.parent
        text = (root / "README.md").read_text(encoding="utf-8")
        refs = re.findall(r"!\[[^\]]*\]\(([^)]+)\)", text)
        self.assertTrue(refs, "README 里没有任何截图引用")
        missing = [ref for ref in refs if not (root / ref).exists()]
        self.assertEqual(missing, [], f"引用了不存在的截图：{missing}")

    def test_screenshots_are_reasonably_sized(self):
        """截图要控制体积。仓库里放几张几 MB 的 PNG 会让 clone 变慢。"""
        from pathlib import Path

        root = Path(__file__).resolve().parent.parent
        shots = list((root / "docs/screenshots").glob("*"))
        self.assertGreater(len(shots), 0, "截图目录为空")
        for path in shots:
            size = path.stat().st_size
            self.assertLess(size, 400_000, f"{path.name} 体积 {size} 字节，超过 400KB")
