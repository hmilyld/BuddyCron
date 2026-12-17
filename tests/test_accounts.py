"""账号凭证刷新：不能自锁、必须落盘、失败要释放锁。"""

import os
import shutil
import tempfile
import threading
import unittest
from unittest import mock

from core import accounts, checkin, http, paths


class RefreshAccountTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        os.environ["BUDDYCRON_HOME"] = self.tmp
        self.account = {
            "id": "uid:test",
            "auth": {
                "accessToken": "old-access",
                "refreshToken": "old-refresh",
                "endpoint": "https://www.codebuddy.cn",
            },
        }
        accounts.save_accounts([self.account])

    def tearDown(self):
        os.environ.pop("BUDDYCRON_HOME", None)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_refresh_does_not_deadlock_on_nested_lock(self):
        """回归：refresh_account 持锁后又调用加锁的 _write_auth 会自锁。

        flock 对同一进程的不同 fd 不重入，旧实现会永久卡在第二次 flock，
        systemd 每次跑满 TimeoutStartSec 再被杀。这里限时等待，自锁即失败。
        """
        box = {}

        def run():
            with mock.patch.object(
                accounts,
                "_do_refresh",
                return_value={
                    "accessToken": "new-access",
                    "refreshToken": "new-refresh",
                },
            ):
                box["patch"] = accounts.refresh_account(
                    self.account, http.Budget(10)
                )

        worker = threading.Thread(target=run, daemon=True)
        worker.start()
        worker.join(2)
        self.assertFalse(worker.is_alive(), "refresh_account 自锁了")

        self.assertEqual(box["patch"]["accessToken"], "new-access")
        stored = accounts.find_account("uid:test")
        self.assertEqual(stored["auth"]["accessToken"], "new-access")
        self.assertEqual(stored["auth"]["refreshToken"], "new-refresh")

    def test_refresh_failure_releases_lock(self):
        with mock.patch.object(
            accounts, "_do_refresh", side_effect=RuntimeError("12153: invalid")
        ):
            with self.assertRaises(RuntimeError):
                accounts.refresh_account(self.account, http.Budget(10))
        # 失败后锁必须已经释放，否则下一次运行还会卡住
        with accounts.file_lock(paths.lock_file(), blocking=False):
            pass

    def test_dead_chain_marks_relogin(self):
        with mock.patch.object(
            accounts, "refresh_account", side_effect=RuntimeError("12153: invalid")
        ), mock.patch.object(accounts, "mark_relogin") as marked:
            self.assertIsNone(checkin._refresh(self.account, http.Budget(10), None))
        marked.assert_called_once_with("uid:test", "12153: invalid")
