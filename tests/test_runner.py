"""多账号隔离与结果合并：脱敏、预算、quiet 判定。"""

import unittest

from core import runner


class MultiAccountIsolationTests(unittest.TestCase):
    """多账号下最容易互相污染的两处。"""

    def test_mask_only_removes_own_token(self):
        message = "失败：token abc123 无效"
        self.assertEqual(runner._mask(message, "abc123"), "失败：token [REDACTED] 无效")
        # 别人的 token 不该被动到
        self.assertEqual(runner._mask(message, "other-token"), message)
        self.assertEqual(runner._mask(message, ""), message)

    def test_quiet_judged_per_account(self):
        quiet_item = {
            "checkin": {"result": "ALREADY", "ok": True},
            "growth": {"acted": 0, "failed": 0},
            "extras": {"state": "skip"},
        }
        self.assertTrue(runner._is_quiet(quiet_item))

        acted = dict(quiet_item)
        acted["growth"] = {"acted": 1, "failed": 0}
        self.assertFalse(runner._is_quiet(acted))

        failed_checkin = {"checkin": {"result": "ERROR", "ok": False}}
        self.assertFalse(runner._is_quiet(failed_checkin))


class ComposeTests(unittest.TestCase):
    """汇报拼接。这里错一次，用户就会以为一切正常而实际丢了上千积分。"""

    def test_skip_with_root_cause_reaches_cli_output(self):
        # 实测形态：签到成功，但 16 项任务因「需先领养 Buddy」全部被拒。
        # 只在 acted 时拼汇报的话，用户只看到「今日已签过」，完全不知道
        # 还有 1800 积分拿不到。
        result = {
            "checkin": {"message": "今日已签过"},
            "growth": {
                "message": "任务·16 项接取被拒（需先领养 Buddy），18 项待体验",
                "acted": 0,
                "failed": 0,
            },
            "extras": {"state": "skip"},
        }
        text = runner._compose(result, "daily")
        self.assertIn("今日已签过", text)
        self.assertIn("需先领养 Buddy", text)

    def test_empty_growth_message_is_dropped(self):
        result = {
            "checkin": {"message": "今日已签过"},
            "growth": {"message": "成长中心无可领取项", "acted": 0, "failed": 0},
        }
        text = runner._compose(result, "daily")
        self.assertEqual(text, "今日已签过")

    def test_checkin_only_mode_ignores_growth(self):
        result = {
            "checkin": {"message": "成功领取 100 积分"},
            "growth": {"message": "任务·领了 3 项"},
        }
        text = runner._compose(result, "checkin")
        self.assertEqual(text, "成功领取 100 积分")


class FreshTokenPropagationTests(unittest.TestCase):
    """签到刷新 token 后，成长 / 礼包 / 积分必须用新 token。"""

    def test_refreshed_token_is_used_by_later_sections(self):
        from unittest import mock

        from core import accounts, http

        account = {
            "id": "uid:test",
            "account": {"nickname": "测试号"},
            "auth": {"accessToken": "old-access", "refreshToken": "old-refresh"},
        }
        seen = {}

        def capture(name):
            def fake(acc, budget):
                seen[name] = (acc.get("auth") or {}).get("accessToken")
                return {"ok": True, "message": ""}

            return fake

        with (
            mock.patch.object(
                runner.checkin,
                "run",
                return_value={
                    "ok": True,
                    "result": "CLAIMED",
                    "message": "成功领取 100 积分",
                    "patch": {"accessToken": "new-access", "refreshToken": "new-refresh"},
                },
            ),
            mock.patch.object(runner.growth, "run_auto", side_effect=capture("growth")),
            mock.patch.object(
                runner.extras, "run", side_effect=lambda acc, budget: (capture("extras")(acc, budget), False)
            ),
            mock.patch.object(runner.credits, "fetch", side_effect=capture("credits")),
            mock.patch.object(accounts, "patch_account"),
        ):
            runner.run_one(account, http.Budget(60), "daily")

        self.assertEqual(seen, {"growth": "new-access", "extras": "new-access", "credits": "new-access"})

    def test_second_refresh_partial_patch_keeps_refresh_token(self):
        """后一次刷新只给 accessToken 时，不能把前一次的新 refreshToken 写回旧值。"""
        from unittest import mock

        from core import accounts, http

        account = {
            "id": "uid:test",
            "account": {"nickname": "测试号"},
            "auth": {"accessToken": "old-access", "refreshToken": "old-refresh"},
        }
        saved = {}

        def fake_patch_account(account_id, patch):
            saved.update(patch)

        with (
            mock.patch.object(
                runner.checkin,
                "run",
                return_value={
                    "ok": True,
                    "result": "CLAIMED",
                    "message": "成功领取 100 积分",
                    "patch": {"accessToken": "access-2", "refreshToken": "refresh-2"},
                },
            ),
            mock.patch.object(
                runner.growth,
                "run_auto",
                return_value={
                    "ok": True,
                    "message": "",
                    "patch": {"accessToken": "access-3"},
                },
            ),
            mock.patch.object(
                runner.extras, "run", return_value=({"ok": True, "message": ""}, False)
            ),
            mock.patch.object(runner.credits, "fetch", return_value={"ok": True}),
            mock.patch.object(accounts, "patch_account", side_effect=fake_patch_account),
        ):
            runner.run_one(account, http.Budget(60), "daily")

        self.assertEqual(saved["auth"]["accessToken"], "access-3")
        self.assertEqual(saved["auth"]["refreshToken"], "refresh-2")
