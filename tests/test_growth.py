"""成长中心：补登候选、七段判定、任务锁、旅行、token 形状。"""

import unittest

from core import accounts, growth, http


class MakeupCandidateTests(unittest.TestCase):
    """补登选日的边界。这一条错一次就白耗一张不可逆的补登卡。"""

    def _streak(self, made_up=(), launch="2026-06-17", cards=2):
        return {
            "launch_date": launch,
            "streak": {"days": 1, "makeup_dates": list(made_up)},
            "makeup_cards": {"balance": cards},
        }

    def _heatmap(self, today, cells):
        return {"today": {"date": today}, "cells": cells}

    def test_history_is_excluded_from_candidates(self):
        # makeup_dates 是「已补登」历史，不能当待办清单。
        candidates = growth.makeup_candidates(
            self._streak(made_up=["2026-09-28"]),
            self._heatmap("2026-09-30", [{"date": "2026-09-28", "score": 0}, {"date": "2026-09-29", "score": 0}]),
        )
        self.assertEqual(candidates, ["2026-09-29"])

    def test_only_current_month_and_before_today(self):
        candidates = growth.makeup_candidates(
            self._streak(),
            self._heatmap(
                "2026-09-02",
                [
                    {"date": "2026-08-31", "score": 0},  # 上个月，不可补
                    {"date": "2026-09-01", "score": 0},  # 本月历史，可补
                    {"date": "2026-09-02", "score": 0},  # 今天，不算断登
                ],
            ),
        )
        self.assertEqual(candidates, ["2026-09-01"])

    def test_active_days_are_not_candidates(self):
        candidates = growth.makeup_candidates(
            self._streak(),
            self._heatmap("2026-09-10", [{"date": "2026-09-05", "score": 12}]),
        )
        self.assertEqual(candidates, [])

    def test_missing_calendar_entry_is_not_guessed_as_zero(self):
        # 日历没出现的日期不能推测为断登 —— 猜错就是白耗一张卡。
        candidates = growth.makeup_candidates(
            self._streak(),
            self._heatmap("2026-09-10", [{"date": "2026-09-08", "score": 0}]),
        )
        self.assertEqual(candidates, ["2026-09-08"])

    def test_latest_gap_comes_first(self):
        candidates = growth.makeup_candidates(
            self._streak(),
            self._heatmap(
                "2026-09-10",
                [{"date": "2026-09-02", "score": 0}, {"date": "2026-09-08", "score": 0}],
            ),
        )
        self.assertEqual(candidates, ["2026-09-08", "2026-09-02"])

    def test_before_launch_date_is_not_candidate(self):
        candidates = growth.makeup_candidates(
            self._streak(launch="2026-09-05"),
            self._heatmap("2026-09-10", [{"date": "2026-09-02", "score": 0}]),
        )
        self.assertEqual(candidates, [])

    def test_never_started_account_has_no_gap_to_fill(self):
        # 实测形态：账号从未活跃过时，本月所有历史日期都是 score == 0。
        # 那不是「断登」而是「还没开始」，用补登卡去补一个从没开始过的月份
        # 没有意义，而补登卡是不可逆消耗。
        streak = {
            "launch_date": "2026-06-17",
            "streak": {"days": 0, "month_total_days": 0, "makeup_dates": []},
            "makeup_cards": {"balance": 2},
        }
        heatmap = self._heatmap(
            "2026-11-06",
            [{"date": f"2026-11-0{n}", "score": 0} for n in range(1, 6)],
        )
        self.assertEqual(growth.makeup_candidates(streak, heatmap), [])

    def test_started_account_still_finds_gap(self):
        # 有连签历史但中间断了，才是真断登。
        streak = {
            "launch_date": "2026-06-17",
            "streak": {"days": 3, "month_total_days": 5, "makeup_dates": []},
            "makeup_cards": {"balance": 2},
        }
        heatmap = self._heatmap(
            "2026-11-06",
            [
                {"date": "2026-11-02", "score": 0},
                {"date": "2026-11-03", "score": 12},
                {"date": "2026-11-04", "score": 8},
            ],
        )
        self.assertEqual(growth.makeup_candidates(streak, heatmap), ["2026-11-02"])

    def test_bad_shapes_raise_instead_of_guessing(self):
        with self.assertRaises(ValueError):
            growth.makeup_candidates(self._streak(), {"cells": []})  # 缺 today
        with self.assertRaises(ValueError):
            growth.makeup_candidates(self._streak(), self._heatmap("2026-09-10", None))
        with self.assertRaises(ValueError):
            growth.makeup_candidates(
                self._streak(),
                self._heatmap(
                    "2026-09-10",
                    [{"date": "2026-09-05", "score": 0}, {"date": "2026-09-05", "score": 5}],
                ),
            )


class GrowthSectionTests(unittest.TestCase):
    def test_finish_counts_only_hard_failures(self):
        result = {
            "travel": {"state": "skip", "message": "今日未出发"},
            "tasks": {"state": "ok", "message": "领了 2 项", "credit": 200},
            "makeup": {"state": "fail", "message": "补登失败"},
            "redeem": {"state": "skip", "message": "未解锁"},
            "lottery": {"state": "ok", "message": "抽了 1 次", "credit": 10},
            "buddy": {"state": "skip", "message": "能量不足"},
            "depart": {"state": "ok", "message": "派 Buddy"},
            "energy": 4,
            "streakDays": 3,
        }
        out = growth._finish(result, None)
        self.assertFalse(out["ok"])  # 有一段硬失败
        self.assertEqual(out["failed"], 1)
        self.assertEqual(out["acted"], 3)
        self.assertEqual(out["credit"], 210)
        self.assertIn("+210 积分", out["message"])

    def test_finish_all_skip_is_ok(self):
        result = {
            "travel": {"state": "skip"},
            "tasks": {"state": "skip"},
            "makeup": {"state": "skip"},
            "redeem": {"state": "skip"},
            "lottery": {"state": "skip"},
            "buddy": {"state": "skip"},
            "depart": {"state": "skip"},
        }
        out = growth._finish(result, None)
        self.assertTrue(out["ok"])
        self.assertEqual(out["acted"], 0)
        self.assertEqual(out["message"], "成长中心无可领取项")

    def test_skip_with_root_cause_is_surfaced(self):
        # 「16 项接取被拒（需先领养 Buddy）」这类带根因的 skip 必须透出，
        # 否则最终汇报只剩「无可领取项」，用户看不出为什么没领到。
        result = {
            "tasks": {
                "state": "skip",
                "message": "16 项接取被拒（需先领养 Buddy），18 项待体验",
                "pending": [{"code": "a"}],
            },
        }
        out = growth._finish(result, None)
        self.assertIn("需先领养 Buddy", out["message"])
        self.assertTrue(out["ok"])

    def test_plain_skip_stays_quiet(self):
        # 「今日未出发」「没有抽奖次数」是常态，不该写进汇报。
        result = {"travel": {"state": "skip", "message": "今日未出发"}}
        out = growth._finish(result, None)
        self.assertEqual(out["message"], "成长中心无可领取项")


class TaskStatusTests(unittest.TestCase):
    def test_completed_detection(self):
        self.assertTrue(growth._task_done({"accept_status": "completed"}))
        self.assertFalse(growth._task_done({"accept_status": "claimed"}))
        self.assertTrue(
            growth._task_done({"accept_status": "accepted", "progress": {"current": 5, "target": 5}})
        )
        self.assertFalse(
            growth._task_done({"accept_status": "accepted", "progress": {"current": 4, "target": 5}})
        )
        # progress 为 null 时不能判完成
        self.assertFalse(growth._task_done({"accept_status": "not_accepted", "progress": None}))

    def test_pending_view_excludes_settled(self):
        self.assertIsNone(growth._pending_view({"task_code": "a", "accept_status": "claimed"}))
        self.assertIsNone(
            growth._pending_view({"task_code": "a", "progress": {"current": 3, "target": 3}})
        )
        view = growth._pending_view({"task_code": "b", "title": "T", "progress": {"current": 1, "target": 4}})
        self.assertEqual(view["code"], "b")
        self.assertEqual(view["target"], 4)


class LeaderGateTests(unittest.TestCase):
    """first_buddy 门控。它决定要不要接取进阶任务 —— 判错就会白打 16 个请求。"""

    def test_not_started_means_locked(self):
        items = [
            {"task_code": "first_buddy", "accept_status": "not_accepted"},
            {"task_code": "chat_5", "accept_status": "not_accepted"},
        ]
        unlocked, leader = growth._leader_unlocked(items)
        self.assertFalse(unlocked)
        self.assertIsNotNone(leader)

    def test_completed_but_unclaimed_means_unlocked(self):
        items = [
            {
                "task_code": "first_buddy",
                "accept_status": "completed",
                "progress": {"current": 1, "target": 1},
            }
        ]
        unlocked, _ = growth._leader_unlocked(items)
        self.assertTrue(unlocked)

    def test_claimed_means_unlocked(self):
        items = [{"task_code": "first_buddy", "accept_status": "claimed"}]
        unlocked, _ = growth._leader_unlocked(items)
        self.assertTrue(unlocked)

    def test_missing_leader_is_treated_as_locked(self):
        # 接口改版没给这一项时，保守按未打通：宁可少接取，也不白打 16 个被拒请求。
        unlocked, leader = growth._leader_unlocked(
            [{"task_code": "chat_5", "accept_status": "not_accepted"}]
        )
        self.assertFalse(unlocked)
        self.assertIsNone(leader)

    def test_locked_task_reports_unlock_hint_not_rejection(self):
        """未打通时的汇报不能出现「接取被拒」——那不是故障，是还没开始。"""

        def fake_call(account, budget, method, path, payload=None, retry=None):
            if path.endswith("/tasks"):
                return 200, {
                    "code": 0,
                    "data": {
                        "tasks": [
                            {
                                "task_code": "first_buddy",
                                "title": "领取一只 Buddy",
                                "accept_status": "not_accepted",
                                "progress": None,
                            },
                            {
                                "task_code": "chat_5",
                                "title": "聊 5 次",
                                "accept_status": "not_accepted",
                                "progress": None,
                            },
                        ]
                    },
                }, "h"
            raise AssertionError(f"未打通时不该调用 {path}")

        original = growth._call
        growth._call = fake_call
        try:
            result, auth = growth._tasks({"auth": {}}, http.Budget(30))
        finally:
            growth._call = original

        self.assertTrue(result["locked"])
        self.assertIn("待解锁", result["message"])
        self.assertNotIn("被拒", result["message"])
        self.assertEqual(result["accepted"], 0)

    def test_locked_reporting_is_surfaced_in_summary(self):
        result = {"tasks": {"state": "skip", "message": "进阶任务待解锁", "locked": True}}
        out = growth._finish(result, None)
        self.assertIn("待解锁", out["message"])


class ClientTokenTests(unittest.TestCase):
    def test_format_matches_official_frontend(self):
        token = growth.client_token()
        self.assertTrue(token.startswith("u-"))
        self.assertEqual(len(token), 38)  # "u-" + uuid4
        self.assertNotEqual(growth.client_token(), token)


class TravelClaimTests(unittest.TestCase):
    """旅行领奖的容错。官方前端认这两个文案是正常竞争，不是故障。"""

    def _claim(self, status, body, state="arrived"):
        """用 patch 替掉 _call，直接驱动 _travel。"""
        calls = []

        def fake_call(account, budget, method, path, payload=None, retry=None):
            calls.append((method, path, payload))
            if path.endswith("/travel/status"):
                return 200, {"code": 0, "data": {"state": state, "record_id": 7}}, "h"
            if path.endswith("/travel/claim"):
                return status, body, "h"
            return 200, {"code": 0, "data": {}}, "h"

        original = growth._call
        growth._call = fake_call
        try:
            return growth._travel({"auth": {}}, http.Budget(30))
        finally:
            growth._call = original

    def test_not_arrived_is_skip_not_failure(self):
        result, state, _ = self._claim(400, {"code": 400, "msg": "not arrived yet"})
        self.assertEqual(result["state"], "skip")

    def test_no_unclaimed_travel_is_skip_not_failure(self):
        # 已被客户端或另一轮领过 —— 轮询每轮报假错误会把日志淹没。
        result, state, _ = self._claim(400, {"code": 400, "msg": "no unclaimed travel"})
        self.assertEqual(result["state"], "skip")

    def test_real_claim_failure_stays_failure(self):
        result, state, _ = self._claim(500, {"code": 500, "msg": "grant credits failed"})
        self.assertEqual(result["state"], "fail")

    def test_successful_claim_reports_credit(self):
        result, state, _ = self._claim(200, {"code": 0, "data": {"reward_credit": 8}})
        self.assertEqual(result["state"], "ok")
        self.assertEqual(result["credit"], 8)
        # 领成功后旅行记录清空，允许开 Buddy / 派出
        self.assertEqual(state, "idle")

    def test_traveling_state_skips_claim(self):
        result, state, _ = self._claim(200, {"code": 0}, state="traveling")
        self.assertEqual(result["state"], "skip")
        self.assertEqual(state, "traveling")


class ChainDeadTests(unittest.TestCase):
    def test_only_server_revocation_counts(self):
        self.assertTrue(accounts.chain_dead("刷新失败：12153: refresh token is invalid"))
        self.assertTrue(accounts.chain_dead("invalid_grant: Session doesn't have required client"))
        self.assertTrue(accounts.chain_dead("请重新登录"))
        self.assertFalse(accounts.chain_dead("网络异常：error sending request"))
        self.assertFalse(accounts.chain_dead("刷新失败：400 Bad Request"))
