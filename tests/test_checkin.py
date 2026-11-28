"""签到日历：服务器日期与连签反推的合并规则。"""

import unittest
from datetime import date

from core import accounts, runner


class MonthCheckinTests(unittest.TestCase):
    def test_checkin_dates_not_heatmap_scores(self):
        """本月签到用 checkin_dates，不是 heatmap 的 score。

        两者含义不同：checkin_dates 是签到记录，score 是活跃度分数
        （含对话、用技能等行为）。混用会让「本月签到」显示成活跃天数。
        """
        from core import checkin

        body = {
            "data": {
                "checkin_dates": ["2026-11-06", "2026-11-05"],
                "week_progress": [False, False, False, True, True, False, False],
            }
        }
        self.assertEqual(checkin._month_checkins(body), ["2026-11-06", "2026-11-05"])
        self.assertEqual(len(checkin._week_progress(body)), 7)

    def test_null_checkin_dates_fall_back_to_streak(self):
        """服务端返回 checkin_dates: null 时，用连签天数还原日期。

        2026-11 这一版接口把 checkin_dates 置空、week_progress 全 false，
        但 streak_days 仍然准确。只认前者会让连签 23 天的日历显示 0。
        """
        from core import checkin

        body = {
            "data": {
                "checkin_dates": None,
                "today_checked_in": True,
                "streak_days": 3,
            }
        }
        self.assertEqual(
            checkin._month_checkins(body, today=date(2026, 11, 28)),
            ["2026-11-28", "2026-11-27", "2026-11-26"],
        )

    def test_streak_ends_yesterday_when_today_not_checked_in(self):
        from core import checkin

        body = {"data": {"today_checked_in": False, "streak_days": 2}}
        self.assertEqual(
            checkin._month_checkins(body, today=date(2026, 11, 28)),
            ["2026-11-27", "2026-11-26"],
        )

    def test_server_dates_win_over_streak(self):
        from core import checkin

        body = {
            "data": {
                "checkin_dates": ["2026-11-02"],
                "today_checked_in": True,
                "streak_days": 9,
            }
        }
        self.assertEqual(
            checkin._month_checkins(body, today=date(2026, 11, 28)), ["2026-11-02"]
        )

    def test_missing_fields_degrade_quietly(self):
        from core import checkin

        self.assertEqual(checkin._month_checkins({}), [])
        self.assertEqual(checkin._month_checkins({"data": {}}), [])
        self.assertEqual(checkin._month_checkins({"data": {"streak_days": 0}}), [])
        self.assertEqual(checkin._week_progress({"data": {}}), [])


class RecordCheckinDatesTests(unittest.TestCase):
    """落库只增不减：一次空的服务端字段不能把整月记录抹掉。"""

    def _record(self, account, result):
        from unittest import mock

        with mock.patch.object(accounts, "patch_account") as patched:
            runner._record(account, result)
        return patched.call_args[0][1]

    def test_empty_server_dates_keep_existing(self):
        account = {"id": "a", "checkin_dates": ["2026-11-27", "2026-11-26"]}
        patch = self._record(
            account,
            {"checkin": {"result": "ALREADY", "checkinDates": [], "message": ""}},
        )
        dates = patch["checkin_dates"]
        self.assertIn(accounts.today_local(), dates)
        self.assertIn("2026-11-27", dates)
        self.assertIn("2026-11-26", dates)
        self.assertEqual(len(dates), len(set(dates)))

    def test_new_server_dates_are_merged(self):
        account = {"id": "a", "checkin_dates": ["2026-11-27"]}
        patch = self._record(
            account,
            {
                "checkin": {
                    "result": "CLAIMED",
                    "checkinDates": ["2026-11-28", "2026-11-27"],
                    "message": "",
                }
            },
        )
        dates = patch["checkin_dates"]
        self.assertIn(accounts.today_local(), dates)
        self.assertIn("2026-11-27", dates)

    def test_unsuccessful_result_does_not_invent_today(self):
        account = {"id": "a", "checkin_dates": ["2026-11-27"]}
        patch = self._record(
            account,
            {"checkin": {"result": "ERROR", "checkinDates": [], "message": ""}},
        )
        self.assertEqual(patch["checkin_dates"], ["2026-11-27"])
