"""Web 层守卫：Host / Origin / HTTPS / 会话 / 登录限流。

这些检查在本地开发时几乎不会触发——浏览器总是发正常的 Host，也不会有跨站
Origin。但公网部署、反向代理和 DNS rebinding 场景下，它们就是唯一的门禁，
所以必须有测试把它们钉住。

测试不联网：在回环地址上起一个临时端口（端口 0，由内核分配），用
``http.client`` 构造请求。账号库放在临时目录，不碰真实数据。
"""

from __future__ import annotations

import http.client
import json
import os
import shutil
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer

from core import auth, paths
from web import server

PASSWORD = "guard-test-password"
CLIENT = "127.0.0.1"


class ServerGuardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls._saved_env = {
            key: os.environ.get(key)
            for key in ("BUDDYCRON_HOME", "BUDDYCRON_PASSWORD")
        }
        os.environ["BUDDYCRON_HOME"] = cls.tmp
        os.environ["BUDDYCRON_PASSWORD"] = PASSWORD

        # 账号库里放一个带 token 的账号：接口只该返回 public_view，不该带出凭证。
        paths.ensure_private_dir(paths.data_dir())
        paths.accounts_file().write_text(
            json.dumps(
                [
                    {
                        "id": "demo-id",
                        "account": {"uid": "demo", "nickname": "演示账号"},
                        "auth": {
                            "domain": "www.codebuddy.cn",
                            "accessToken": "SECRET-TOKEN-VALUE",
                            "refreshToken": "SECRET-REFRESH-VALUE",
                        },
                    }
                ],
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )

        cls.httpd = ThreadingHTTPServer((CLIENT, 0), server.Handler)
        cls.port = cls.httpd.server_address[1]
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls.thread.join(timeout=5)
        for key, value in cls._saved_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        # 失败计数是进程级的，前一个用例可能把本机 IP 锁住。
        auth.clear_failures(CLIENT)
        self._https = server._REQUIRE_HTTPS
        self._proxy = server._TRUST_PROXY
        server._REQUIRE_HTTPS = False
        server._TRUST_PROXY = False

    def tearDown(self):
        server._REQUIRE_HTTPS = self._https
        server._TRUST_PROXY = self._proxy

    # ------------------------------------------------------------------
    # 请求工具
    # ------------------------------------------------------------------

    def request(self, method, path, *, host=None, headers=None, body=None):
        payload = None
        if body is not None:
            payload = body.encode("utf-8") if isinstance(body, str) else body
        conn = http.client.HTTPConnection(CLIENT, self.port, timeout=5)
        try:
            if host:
                conn.putrequest(method, path, skip_host=True, skip_accept_encoding=True)
                conn.putheader("Host", host)
                for name, value in (headers or {}).items():
                    conn.putheader(name, value)
                if payload is not None:
                    conn.putheader("Content-Length", str(len(payload)))
                conn.endheaders(payload)
            else:
                conn.request(method, path, body=payload, headers=headers or {})
            response = conn.getresponse()
            raw = response.read()
            return response.status, response, raw
        finally:
            conn.close()

    def post_login(self, password, **kwargs):
        headers = {"Content-Type": "application/json"}
        headers.update(kwargs.pop("headers", {}))
        return self.request(
            "POST",
            "/api/login",
            headers=headers,
            body=json.dumps({"password": password}),
            **kwargs,
        )

    def error_message(self, raw):
        return json.loads(raw.decode("utf-8")).get("error", "")

    # ------------------------------------------------------------------
    # Host / Origin / Content-Type
    # ------------------------------------------------------------------

    def test_login_page_is_public(self):
        status, _, raw = self.request("GET", "/login")
        self.assertEqual(status, 200)
        self.assertIn(b"BuddyCron", raw)

    def test_foreign_host_is_rejected(self):
        """DNS rebinding：Host 不是本机名就拒绝，避免 token 被同源策略外的页面读走。"""
        status, _, raw = self.request("GET", "/login", host="evil.example")
        self.assertEqual(status, 403)
        self.assertIn("Host", self.error_message(raw))

    def test_cross_site_post_is_rejected(self):
        status, _, raw = self.post_login(
            PASSWORD, headers={"Origin": "https://evil.example"}
        )
        self.assertEqual(status, 403)
        self.assertIn("跨站", self.error_message(raw))

    def test_post_requires_json_content_type(self):
        """表单提交发不出 application/json，这一条挡住「网页偷偷 POST 到本机」。"""
        status, _, raw = self.request(
            "POST",
            "/api/login",
            headers={"Content-Type": "text/plain"},
            body="password=x",
        )
        self.assertEqual(status, 415)

    # ------------------------------------------------------------------
    # 会话与登录
    # ------------------------------------------------------------------

    def test_api_requires_session(self):
        status, _, raw = self.request("GET", "/api/accounts")
        self.assertEqual(status, 401)
        self.assertIn("未登录", self.error_message(raw))

    def test_login_sets_hardened_cookie(self):
        status, response, _ = self.post_login(PASSWORD)
        self.assertEqual(status, 200)
        cookie = response.getheader("Set-Cookie") or ""
        self.assertIn(f"{auth.COOKIE_NAME}=", cookie)
        self.assertIn("HttpOnly", cookie)
        self.assertIn("SameSite=Strict", cookie)
        self.assertIn("Path=/", cookie)
        # 未开 REQUIRE_HTTPS 时不能加 Secure：否则 http 下浏览器不会回传 cookie。
        self.assertNotIn("Secure", cookie)

    def test_wrong_password_locks_after_repeated_failures(self):
        for _ in range(auth.MAX_FAILS):
            status, _, raw = self.post_login("wrong-password")
            self.assertEqual(status, 401)
            self.assertIn("密码不正确", self.error_message(raw))
        status, _, raw = self.post_login("wrong-password")
        self.assertEqual(status, 429)
        self.assertIn("尝试次数过多", self.error_message(raw))

    def test_https_required_rejects_plain_forwarded_request(self):
        server._REQUIRE_HTTPS = True
        status, _, raw = self.request(
            "GET", "/login", headers={"X-Forwarded-Proto": "http"}
        )
        self.assertEqual(status, 403)
        self.assertIn("HTTPS", self.error_message(raw))

        status, _, _ = self.request(
            "GET", "/login", headers={"X-Forwarded-Proto": "https"}
        )
        self.assertEqual(status, 200)

    def test_https_required_marks_cookie_secure(self):
        server._REQUIRE_HTTPS = True
        status, response, _ = self.post_login(
            PASSWORD, headers={"X-Forwarded-Proto": "https"}
        )
        self.assertEqual(status, 200)
        self.assertIn("Secure", response.getheader("Set-Cookie") or "")

    # ------------------------------------------------------------------
    # 数据暴露面
    # ------------------------------------------------------------------

    def test_accounts_view_never_leaks_tokens(self):
        status, response, _ = self.post_login(PASSWORD)
        self.assertEqual(status, 200)
        cookie = (response.getheader("Set-Cookie") or "").split(";")[0]

        status, _, raw = self.request(
            "GET", "/api/accounts", headers={"Cookie": cookie}
        )
        self.assertEqual(status, 200)
        text = raw.decode("utf-8")
        self.assertIn("demo-id", text)
        self.assertNotIn("SECRET-TOKEN-VALUE", text)
        self.assertNotIn("SECRET-REFRESH-VALUE", text)
