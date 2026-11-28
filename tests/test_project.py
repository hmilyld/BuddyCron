"""仓库级约束：版本、端口、预算、环境变量文档、发布与部署文件。"""

import unittest


class PortDefaultsTests(unittest.TestCase):
    def test_single_fixed_port(self):
        """只允许一个默认端口。开发期间开过一堆，散落会让人不知道访问哪个。"""
        import re
        from pathlib import Path

        root = Path(__file__).resolve().parent.parent
        offenders = []
        for path in list(root.glob("**/*.py")) + list(root.glob("**/*.html")):
            if "node_modules" in str(path) or "__pycache__" in str(path):
                continue
            text = path.read_text(encoding="utf-8", errors="ignore")
            for port in re.findall(r"\b87[0-9][0-9]\b", text):
                if port != "8787":
                    offenders.append(f"{path.name}:{port}")
        self.assertEqual(offenders, [], f"发现额外端口：{offenders}")


class VersionTests(unittest.TestCase):
    """版本号。CI 用它校验 tag，页面用它显示，不能有第二个来源。"""

    def test_version_format(self):
        from core import version

        self.assertRegex(version.VERSION, r"^[0-9]+\.[0-9]+\.[0-9]+$")

    def test_display_has_v_prefix(self):
        from core import version

        self.assertEqual(version.display(), f"v{version.VERSION}")

    def test_no_hardcoded_version_elsewhere(self):
        """版本号只该在 core/version.py 里出现一次。

        散落会导致「镜像标着 0.3.0 但代码里是 0.2.9」——这种不一致比没有版本号更糟。
        """
        import re
        from pathlib import Path

        root = Path(__file__).resolve().parent.parent
        offenders = []
        pattern = re.compile(r"""["']v?[0-9]+\.[0-9]+\.[0-9]+["']""")
        for path in root.glob("**/*.py"):
            # 跳过测试与版本文件本身：测试里本来就要写各种版本字面量
            # （"99.99.99" 用来验证「查不到」的分支）。
            if "__pycache__" in str(path) or path.name in ("version.py", "changelog.py"):
                continue
            if "tests" in path.parts:
                continue
            for line_no, line in enumerate(
                path.read_text(encoding="utf-8", errors="ignore").splitlines(), 1
            ):
                if pattern.search(line):
                    offenders.append(f"{path.name}:{line_no}: {line.strip()[:60]}")
        self.assertEqual(offenders, [], f"发现硬编码版本号：{offenders}")


class BudgetSizingTests(unittest.TestCase):
    """预算要撑得住账号数。预算太小会让后面的账号静默跳过。"""

    def test_daily_budget_fits_seven_accounts(self):
        from core import runner

        # 7 个账号 × 每账号配额，必须装得进全局预算
        needed = runner.PER_ACCOUNT_BUDGET * 7
        self.assertGreaterEqual(
            runner.DAILY_BUDGET,
            needed,
            f"每日预算 {runner.DAILY_BUDGET}s 装不下 7 个账号"
            f"（需要 {needed}s），后面的账号会被跳过",
        )

    def test_per_account_budget_is_reasonable(self):
        from core import runner

        # 单账号实测约 20 个请求，正常 20~40 秒；网络抖动时重试会翻倍。
        # 低于 60 秒会让「一次重试就超时」变成常态。
        self.assertGreaterEqual(runner.PER_ACCOUNT_BUDGET, 60)
        self.assertLessEqual(runner.PER_ACCOUNT_BUDGET, 180)

    def test_systemd_timeout_exceeds_budget(self):
        """systemd 的 TimeoutStartSec 必须大于预算，否则进程会被 systemd 杀掉，
        而结果通常最后才落盘 —— 当天记录整条丢失。"""
        import re
        from pathlib import Path
        from core import runner

        root = Path(__file__).resolve().parent.parent
        daily = (root / "deploy/buddycron-daily.service").read_text(encoding="utf-8")
        poll = (root / "deploy/buddycron-poll.service").read_text(encoding="utf-8")

        daily_timeout = int(re.search(r"TimeoutStartSec=(\d+)", daily).group(1))
        poll_timeout = int(re.search(r"TimeoutStartSec=(\d+)", poll).group(1))

        self.assertGreater(daily_timeout, runner.DAILY_BUDGET)
        self.assertGreater(poll_timeout, runner.POLL_BUDGET)


class ScheduleDefaultsTests(unittest.TestCase):
    """定时时间。9 点后跑，不用熬夜等结果。"""

    def test_entrypoint_defaults_to_nine(self):
        import re
        from pathlib import Path

        root = Path(__file__).resolve().parent.parent
        text = (root / "deploy/entrypoint.sh").read_text(encoding="utf-8")
        hour = re.search(r'BUDDYCRON_DAILY_HOUR:-(\d+)', text).group(1)
        self.assertEqual(hour, "9", "默认签到时间应是 9 点")

    def test_systemd_timer_starts_at_nine(self):
        from pathlib import Path

        root = Path(__file__).resolve().parent.parent
        daily = (root / "deploy/buddycron-daily.timer").read_text(encoding="utf-8")
        self.assertIn("09:00", daily)

    def test_poll_timer_does_not_run_before_daily(self):
        """补签在 9 点前跑没有意义 —— 主签到还没跑过，白跑一趟。"""
        from pathlib import Path

        root = Path(__file__).resolve().parent.parent
        poll = (root / "deploy/buddycron-poll.timer").read_text(encoding="utf-8")
        self.assertIn("09,13,17,21", poll)


class EnvVarDocsTests(unittest.TestCase):
    """文档里的环境变量必须和代码一致。

    这类表格最容易腐烂：加了新变量忘了写、删了旧变量忘了删，最后文档
    比没有还误导。所以用测试对着代码扫一遍。
    """

    def _code_env_vars(self) -> set[str]:
        import re
        from pathlib import Path

        root = Path(__file__).resolve().parent.parent
        found: set[str] = set()
        for path in root.glob("**/*.py"):
            if "__pycache__" in str(path) or path.name.startswith("test_"):
                continue
            text = path.read_text(encoding="utf-8", errors="ignore")
            found.update(re.findall(r"BUDDYCRON_[A-Z_]+", text))
        # 容器入口脚本也读环境变量
        entry = root / "deploy/entrypoint.sh"
        if entry.exists():
            found.update(re.findall(r"BUDDYCRON_[A-Z_]+", entry.read_text(encoding="utf-8")))
        return found

    def _documented_env_vars(self) -> set[str]:
        import re
        from pathlib import Path

        root = Path(__file__).resolve().parent.parent
        text = (root / "README.md").read_text(encoding="utf-8")
        return set(re.findall(r"`(BUDDYCRON_[A-Z_]+)`", text))

    def test_readme_documents_every_env_var(self):
        """代码读到的每个变量都要在 README 里出现。"""
        missing = self._code_env_vars() - self._documented_env_vars()
        self.assertEqual(
            missing,
            set(),
            f"README 缺少这些环境变量的说明：{sorted(missing)}",
        )

    def test_readme_has_env_var_table(self):
        from pathlib import Path

        root = Path(__file__).resolve().parent.parent
        text = (root / "README.md").read_text(encoding="utf-8")
        self.assertIn("## 环境变量", text)
        # 至少要有默认值一列 —— 没有默认值的表格等于没说
        self.assertIn("| 变量 | 默认 | 作用 |", text)

    def test_compose_only_vars_are_labelled(self):
        """BUDDYCRON_UID / GID 只在 compose 里用，不该被误当成程序读的变量。"""
        from pathlib import Path

        root = Path(__file__).resolve().parent.parent
        text = (root / "README.md").read_text(encoding="utf-8")
        idx = text.index("### Docker Compose 专用")
        block = text[idx:idx + 400]
        self.assertIn("BUDDYCRON_UID", block)
        self.assertIn("BUDDYCRON_GID", block)

    def test_version_var_marked_as_not_read_at_runtime(self):
        """BUDDYCRON_VERSION 只是镜像 label，运行时不读 —— 别让人以为能覆盖版本号。"""
        from pathlib import Path

        root = Path(__file__).resolve().parent.parent
        text = (root / "README.md").read_text(encoding="utf-8")
        idx = text.index("### 只进镜像元数据")
        block = text[idx:idx + 300]
        self.assertIn("BUDDYCRON_VERSION", block)
        self.assertIn("运行时不读取", block)


class ChangelogTests(unittest.TestCase):
    """CHANGELOG 与版本号。发布时 CI 从这里抽 Release 正文 ——
    段落缺失会让 Release 变成空白页。"""

    def test_current_version_has_changelog_entry(self):
        from core import version
        import scripts.changelog as changelog

        body = changelog.extract(version.VERSION)
        self.assertTrue(
            body, f"CHANGELOG.md 缺少 [{version.VERSION}] 段落"
        )

    def test_versions_are_semver(self):
        import scripts.changelog as changelog

        for v in changelog.versions():
            self.assertRegex(v, r"^[0-9]+\.[0-9]+\.[0-9]+$", f"{v} 不是合法语义化版本")

    def test_versions_newest_first(self):
        """CHANGELOG 约定最新版本在最上面 —— 抽段落时不依赖顺序，但人读的时候依赖。"""
        import scripts.changelog as changelog

        versions = changelog.versions()
        if len(versions) < 2:
            self.skipTest("只有一个版本，无从比较")
        self.assertEqual(versions, sorted(versions, reverse=True))

    def test_missing_version_returns_empty(self):
        """查不到就返回空串，由调用方决定报错 —— 不抛异常，方便 CI 分支判断。"""
        import scripts.changelog as changelog

        self.assertEqual(changelog.extract("99.99.99"), "")


class DeployStackTests(unittest.TestCase):
    """stack.yml 与 Caddyfile。这两个文件错了就是「部署后打不开」，
    而本地开发根本不会跑到这条路径，所以用测试钉住关键约束。"""

    def test_stack_has_required_public_vars(self):
        from pathlib import Path

        root = Path(__file__).resolve().parent.parent
        text = (root / "stack.yml").read_text(encoding="utf-8")
        # 公网部署三项必须存在
        for var in ("BUDDYCRON_REQUIRE_HTTPS", "BUDDYCRON_HOSTS", "BUDDYCRON_TRUST_PROXY"):
            self.assertIn(var, text, f"stack.yml 缺少 {var}")

    def test_both_services_clear_proxy(self):
        """两个服务都要清代理变量。

        Caddy 走代理会导致 Let's Encrypt 证书签不下来，表现为 443 一直连不上，
        而日志里只有一行 acme_client 的失败 —— 很容易误判成域名没解析。
        """
        from pathlib import Path

        root = Path(__file__).resolve().parent.parent
        text = (root / "stack.yml").read_text(encoding="utf-8")

        # 按服务切段，各自都要有 NO_PROXY
        for service in ("buddycron", "caddy"):
            idx = text.index(f"  {service}:")
            next_idx = text.find("\n  # ---", idx + 1)
            block = text[idx:next_idx if next_idx > 0 else len(text)]
            self.assertIn("NO_PROXY", block, f"{service} 没有清代理变量")

    def test_stack_image_tag_matches_version(self):
        """stack.yml 的镜像 tag 必须和 core/version.py 一致。

        这个 tag 是硬编码的默认值，发版时很容易忘改 —— 结果部署的是旧镜像，
        而页面显示的版本号是新的，排查时非常迷惑。
        """
        import re
        from pathlib import Path
        from core import version

        root = Path(__file__).resolve().parent.parent
        text = (root / "stack.yml").read_text(encoding="utf-8")
        # 仓库名要能被 fork 覆盖，否则 fork 会拉到上游镜像
        self.assertIn("${BUDDYCRON_IMAGE:-", text)
        match = re.search(r"\$\{BUDDYCRON_TAG:-([0-9.]+)\}", text)
        self.assertIsNotNone(match, "stack.yml 里找不到镜像 tag 默认值")
        self.assertEqual(
            match.group(1),
            version.VERSION,
            f"stack.yml 的 tag ({match.group(1)}) 与版本号 ({version.VERSION}) 不一致",
        )

    def test_compose_and_stack_agree_on_essentials(self):
        """两份编排文件的关键项必须一致，否则「本地测好了、线上不对」."""
        from pathlib import Path

        root = Path(__file__).resolve().parent.parent
        compose = (root / "docker-compose.yml").read_text(encoding="utf-8")
        stack = (root / "stack.yml").read_text(encoding="utf-8")

        for text, name in ((compose, "docker-compose.yml"), (stack, "stack.yml")):
            # 两份都要有这些，缺一个就是「某条路径上功能不工作」
            self.assertIn("BUDDYCRON_IN_CONTAINER", text, f"{name} 缺 IN_CONTAINER")
            self.assertIn("BUDDYCRON_HOME", text, f"{name} 缺 HOME")
            self.assertIn("NO_PROXY", text, f"{name} 缺代理清理")
            self.assertIn("user:", text, f"{name} 缺非 root 用户")
            self.assertIn("/data", text, f"{name} 缺数据挂载")

    def test_named_volume_permissions(self):
        """数据卷必须能被容器写入。

        两种方式都行：
          - 命名卷（Dockerfile 里 chown 过 /data，卷初始化继承属主）
          - 绑定挂载（宿主机目录由你建，属主天然正确）

        这里只检查「用了命名卷时 Dockerfile 必须有 chown」——
        否则容器以非 root 运行时写不了，报 PermissionError。
        """
        from pathlib import Path

        root = Path(__file__).resolve().parent.parent
        stack = (root / "stack.yml").read_text(encoding="utf-8")
        dockerfile = (root / "Dockerfile").read_text(encoding="utf-8")

        idx = stack.index("  buddycron:")
        block = stack[idx : stack.index("  # ---", idx)]

        if "buddycron-data:/data" in block:
            # 用命名卷时，镜像里必须 chown 过 /data
            self.assertIn("chown", dockerfile, "用命名卷时 Dockerfile 必须 chown /data")
        else:
            # 用绑定挂载时，宿主机目录的属主要和 user: 一致
            self.assertIn("./data:/data", block, "既不是命名卷也不是绑定挂载")

    def test_password_is_required_not_silent(self):
        """缺密码要明确报错，而不是默默生成一个让人找不到的随机串。"""
        from pathlib import Path

        root = Path(__file__).resolve().parent.parent
        text = (root / "stack.yml").read_text(encoding="utf-8")
        # compose 的 `${VAR:?msg}` 语法：缺值时直接报错并显示 msg
        self.assertIn("${BUDDYCRON_PASSWORD:?", text)

    def test_caddyfile_forwards_required_headers(self):
        """两个 header 缺一不可，缺了就是「全部 403」或「锁错人」。"""
        from pathlib import Path

        root = Path(__file__).resolve().parent.parent
        text = (root / "Caddyfile").read_text(encoding="utf-8")
        self.assertIn("X-Forwarded-Proto", text)
        self.assertIn("X-Forwarded-For", text)

    def test_caddyfile_domain_from_env(self):
        """域名从环境变量读，不在 Caddyfile 里写死 —— 否则改域名要改两处。"""
        from pathlib import Path

        root = Path(__file__).resolve().parent.parent
        text = (root / "Caddyfile").read_text(encoding="utf-8")
        self.assertIn("{$DOMAIN}", text)


class DockerfileTests(unittest.TestCase):
    """Dockerfile 的关键约束。这些错了只有部署时才暴露 ——
    本地跑源码永远发现不了。"""

    def test_data_dir_chowned_before_user_switch(self):
        """`/data` 必须在 Dockerfile 里 chown 成 1000。

        命名卷首次挂载到空目录时，Docker 会复制镜像里该目录的**属主**。
        不 chown 的话属主是 root:root，而 `USER 1000` 是运行时才切换的，
        晚于卷初始化 —— 于是容器写不了 /data，报 PermissionError。

        这是「命名卷 + 非 root 用户」能工作的前提。
        """
        from pathlib import Path

        root = Path(__file__).resolve().parent.parent
        text = (root / "Dockerfile").read_text(encoding="utf-8")

        # mkdir 那一 RUN 里必须有 chown
        mkdir_line = next(
            (line for line in text.splitlines() if "mkdir -p /data" in line), None
        )
        self.assertIsNotNone(mkdir_line, "Dockerfile 里没有 mkdir /data")
        # chown 可能在同一行或紧随的续行里
        idx = text.index("mkdir -p /data")
        block = text[idx : idx + 200]
        self.assertIn("chown", block, "/data 没有 chown，命名卷会是 root:root")

    def test_chown_happens_before_user(self):
        """chown 必须在 USER 之前 —— 顺序反了就没用（USER 之后的 RUN 以非 root 执行）。"""
        from pathlib import Path

        root = Path(__file__).resolve().parent.parent
        text = (root / "Dockerfile").read_text(encoding="utf-8")
        chown_pos = text.index("chown")
        user_pos = text.index("USER ")
        self.assertLess(chown_pos, user_pos, "chown 在 USER 之后，属主改不了")

    def test_runs_as_non_root(self):
        """容器不该以 root 运行 —— 这个服务持有所有账号的 token。"""
        from pathlib import Path

        root = Path(__file__).resolve().parent.parent
        text = (root / "Dockerfile").read_text(encoding="utf-8")
        self.assertIn("USER 1000", text)
        self.assertNotIn("USER root", text)
