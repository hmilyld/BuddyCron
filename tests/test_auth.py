"""登录口令、会话签名、环境变量口令与登录会话持久化。"""

import unittest


class AuthTests(unittest.TestCase):
    """本地口令。它是这个工具唯一的门禁，判错就等于没有。"""

    def setUp(self):
        import tempfile
        import os
        from core import paths

        self.tmp = tempfile.mkdtemp()
        os.environ["BUDDYCRON_HOME"] = self.tmp
        self._orig = paths.home_dir

    def tearDown(self):
        import os
        import shutil
        os.environ.pop("BUDDYCRON_HOME", None)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_first_run_generates_password(self):
        from core import auth

        config = auth.ensure_config()
        self.assertTrue(config.get("created"))
        self.assertTrue(config.get("password_hash"))
        self.assertTrue(config.get("password_salt"))
        # 密码本身只在终端打印一次，配置文件里不该留明文
        self.assertIn("password_hint", config)

    def test_hint_is_cleared_after_first_read(self):
        from core import auth

        auth.ensure_config()
        password = auth.take_new_password()
        self.assertIsNotNone(password)
        self.assertEqual(len(password), 8)
        # 第二次读不到，保证只在终端打印一次
        self.assertIsNone(auth.take_new_password())

    def test_verify_accepts_correct_and_rejects_wrong(self):
        from core import auth

        auth.ensure_config()
        password = auth.take_new_password()
        self.assertTrue(auth.verify(password))
        self.assertFalse(auth.verify("wrongpass"))
        self.assertFalse(auth.verify(""))

    def test_cookie_round_trip(self):
        from core import auth

        auth.ensure_config()
        cookie = auth.issue_cookie()
        self.assertTrue(auth.check_cookie(cookie))
        self.assertFalse(auth.check_cookie(None))
        self.assertFalse(auth.check_cookie(""))
        # 篡改签名必须失败
        self.assertFalse(auth.check_cookie(cookie[:-1] + ("0" if cookie[-1] != "0" else "1")))

    def test_password_change_invalidates_sessions(self):
        from core import auth

        auth.ensure_config()
        old = auth.issue_cookie()
        auth.reset_password()
        # 换密码会换签名密钥，旧会话立刻失效
        self.assertFalse(auth.check_cookie(old))

    def test_lockout_after_repeated_failures(self):
        from core import auth

        client = "127.0.0.1"
        for _ in range(auth.MAX_FAILS):
            auth.note_failure(client)
        self.assertGreater(auth.locked(client), 0)
        auth.clear_failures(client)
        self.assertEqual(auth.locked(client), 0)

    def test_password_alphabet_avoids_ambiguous_chars(self):
        from core import auth

        # 去掉 0/O、1/l/I：口令要在终端里手抄一次，看错的代价是重来一遍。
        for _ in range(40):
            password = auth._random_password()
            self.assertEqual(len(password), 8)
            for ch in password:
                self.assertNotIn(ch, "01loOI")


class PasswordHintTests(unittest.TestCase):
    """明文口令的保留策略。

    散列存储意味着用户忘了就再也看不到，只能重置。而「刚生成还没登录过」
    恰恰是最可能没记下来的时刻，所以明文留到首次登录成功为止。
    """

    def setUp(self):
        import os
        import tempfile

        self.tmp = tempfile.mkdtemp()
        os.environ["BUDDYCRON_HOME"] = self.tmp

    def tearDown(self):
        import os
        import shutil

        os.environ.pop("BUDDYCRON_HOME", None)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_hint_survives_until_first_login(self):
        from core import auth

        auth.ensure_config()
        hint = auth.current_password_hint()
        self.assertIsNotNone(hint)
        # 反复读不会消失（与 take_new_password 不同）
        self.assertEqual(auth.current_password_hint(), hint)
        # 登录成功后清除
        auth.clear_password_hint()
        self.assertIsNone(auth.current_password_hint())

    def test_reset_writes_hint_again(self):
        """重设密码往往正是「我忘了密码」，所以必须重新留下明文。"""
        from core import auth

        auth.ensure_config()
        auth.clear_password_hint()
        password = auth.reset_password()
        self.assertEqual(auth.current_password_hint(), password)
        self.assertTrue(auth.verify(password))

    def test_explicit_password_clears_hint(self):
        """用户自己指定的口令不需要留明文——他知道自己设了什么。"""
        from core import auth

        auth.ensure_config()
        auth.set_password("my-own-password")
        self.assertIsNone(auth.current_password_hint())
        self.assertTrue(auth.verify("my-own-password"))


class EnvPasswordTests(unittest.TestCase):
    """环境变量提供的密码。Docker 部署的主路径 —— 在 compose 里写一次，
    比去翻容器日志找随机串方便得多。"""

    def setUp(self):
        import os
        import tempfile

        self.tmp = tempfile.mkdtemp()
        os.environ["BUDDYCRON_HOME"] = self.tmp
        os.environ.pop("BUDDYCRON_PASSWORD", None)

    def tearDown(self):
        import os
        import shutil

        os.environ.pop("BUDDYCRON_HOME", None)
        os.environ.pop("BUDDYCRON_PASSWORD", None)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_env_password_is_used(self):
        import os
        from core import auth

        os.environ["BUDDYCRON_PASSWORD"] = "mypass123"
        config = auth.ensure_config()
        self.assertTrue(config.get("from_env"))
        self.assertTrue(auth.verify("mypass123"))
        self.assertFalse(auth.verify("wrong"))
        # 环境变量提供了密码，就不该再留明文 hint
        self.assertIsNone(auth.current_password_hint())

    def test_changing_env_overrides_previous(self):
        """改了环境变量就等于改密码 —— 否则「我改了却没生效」更让人困惑。"""
        import os
        from core import auth

        os.environ["BUDDYCRON_PASSWORD"] = "first"
        auth.ensure_config()
        self.assertTrue(auth.verify("first"))

        os.environ["BUDDYCRON_PASSWORD"] = "second"
        auth.ensure_config()
        self.assertTrue(auth.verify("second"))
        self.assertFalse(auth.verify("first"))

    def test_without_env_keeps_last_password(self):
        """去掉环境变量后密码不该丢 —— 沿用上次算出的散列。"""
        import os
        from core import auth

        os.environ["BUDDYCRON_PASSWORD"] = "keepme"
        auth.ensure_config()

        os.environ.pop("BUDDYCRON_PASSWORD", None)
        config = auth.ensure_config()
        self.assertFalse(config.get("from_env"))
        self.assertTrue(auth.verify("keepme"))

    def test_empty_env_falls_back_to_random(self):
        """空字符串等于没设 —— 不该把空密码当有效值。"""
        import os
        from core import auth

        os.environ["BUDDYCRON_PASSWORD"] = "   "
        config = auth.ensure_config()
        self.assertFalse(config.get("from_env"))
        # 回落到随机生成，此时应有明文 hint
        self.assertIsNotNone(auth.current_password_hint())

    def test_passwd_refuses_in_env_mode(self):
        """passwd 在环境变量模式下必须拒绝，而不是产出一个会被覆盖的新口令。"""
        import io
        import os
        from contextlib import redirect_stderr

        import cli

        os.environ["BUDDYCRON_PASSWORD"] = "envpass"
        before = None
        from core import auth

        auth.ensure_config()
        before = auth._config()["password_hash"]

        buffer = io.StringIO()
        with redirect_stderr(buffer):
            code = cli.main(["passwd"])
        self.assertEqual(code, 1)
        self.assertIn("BUDDYCRON_PASSWORD", buffer.getvalue())
        # 散列没被改动
        self.assertEqual(auth._config()["password_hash"], before)

    def test_passwd_show_refuses_in_env_mode(self):
        import io
        import os
        from contextlib import redirect_stderr

        import cli

        os.environ["BUDDYCRON_PASSWORD"] = "envpass"
        buffer = io.StringIO()
        with redirect_stderr(buffer):
            code = cli.main(["passwd", "--show"])
        self.assertEqual(code, 1)
        self.assertIn("环境变量", buffer.getvalue())


class LoginSessionPersistenceTests(unittest.TestCase):
    """登录会话落盘。容器重启（更新镜像、改配置、宿主机重启）会清掉内存，
    而此时用户的浏览器可能还停在登录页上 —— 不落盘就接不住那次授权。"""

    def setUp(self):
        import os
        import tempfile

        self.tmp = tempfile.mkdtemp()
        os.environ["BUDDYCRON_HOME"] = self.tmp

    def tearDown(self):
        import os
        import shutil

        os.environ.pop("BUDDYCRON_HOME", None)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _session(self):
        from core import accounts

        return accounts.LoginSession(
            "state-abc", "https://www.codebuddy.cn/login?state=state-abc", "www.codebuddy.cn"
        )

    def test_round_trip(self):
        from core import accounts

        session = self._session()
        accounts.save_login_session(session)
        restored = accounts.load_login_session()
        self.assertIsNotNone(restored)
        self.assertEqual(restored.state, "state-abc")
        self.assertEqual(restored.auth_url, session.auth_url)
        self.assertEqual(restored.host, "www.codebuddy.cn")

    def test_expired_session_is_dropped(self):
        import time
        from core import accounts

        session = self._session()
        session.created_at = time.time() - accounts.LOGIN_SESSION_TIMEOUT - 1
        accounts.save_login_session(session)
        self.assertIsNone(accounts.load_login_session())
        # 过期的那份应当被清掉，不留在磁盘上
        self.assertFalse(accounts.pending_file().exists())

    def test_corrupt_file_is_ignored(self):
        from core import accounts, paths

        paths.write_private(accounts.pending_file(), "{不是 JSON")
        self.assertIsNone(accounts.load_login_session())

    def test_untrusted_host_is_rejected(self):
        """host 必须在白名单内 —— 篡改落盘文件不该把用户导向别的域名。"""
        import json
        from core import accounts, paths

        paths.write_private(
            accounts.pending_file(),
            json.dumps(
                {
                    "state": "s",
                    "authUrl": "https://evil.example/login",
                    "host": "evil.example",
                    "createdAt": 0,
                }
            ),
        )
        self.assertIsNone(accounts.load_login_session())

    def test_clear_removes_file(self):
        from core import accounts

        accounts.save_login_session(self._session())
        self.assertTrue(accounts.pending_file().exists())
        accounts.clear_login_session()
        self.assertFalse(accounts.pending_file().exists())

    def test_completed_session_is_not_persisted(self):
        """已完成的会话没有恢复价值，落盘只会留个垃圾文件。"""
        from core import accounts

        session = self._session()
        session.done = True
        accounts.save_login_session(session)
        self.assertFalse(accounts.pending_file().exists())
