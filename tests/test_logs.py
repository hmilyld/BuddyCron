"""结构化日志：格式、脱敏、轮询空跑与保留策略。"""

import unittest


class LogTests(unittest.TestCase):
    """日志。它是「翻昨天那次为什么失败」的唯一依据，格式不能随便改。"""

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

    def _summary(self, mode="daily", quiet=False, credit=100):
        return {
            "mode": mode,
            "total": 1,
            "succeeded": 1,
            "failed": 0,
            "finishedAt": 1793940000000,
            "accounts": [
                {
                    "label": "测试号",
                    "ok": True,
                    "quiet": quiet,
                    "message": "今日已签过",
                    "checkin": {"result": "ALREADY", "credit": credit, "streakDays": 3},
                    "growth": {
                        "credit": 5,
                        "acted": 1,
                        "failed": 0,
                        "sections": {
                            "travel": {"state": "ok", "message": "领旅行礼物 +5 积分"},
                            "tasks": {"state": "skip", "message": "16 项待体验"},
                        },
                    },
                    "credits": {"ok": True, "remain": 2185.05, "used": 314.95, "plan": "体验版"},
                }
            ],
        }

    def test_structured_fields_survive_round_trip(self):
        from core import logs

        logs.append(self._summary())
        records = logs.tail(1)
        self.assertEqual(len(records), 1)
        record = records[0]
        self.assertEqual(record["mode"], "daily")
        account = record["accounts"][0]
        self.assertEqual(account["checkin"]["credit"], 100)
        self.assertEqual(account["growth"]["credit"], 5)
        # 逐段状态必须保留：出问题时靠它定位是哪一段
        self.assertEqual(account["growth"]["sections"]["travel"]["state"], "ok")
        self.assertEqual(account["credits"]["remain"], 2185.05)

    def test_token_is_redacted(self):
        """日志会被人 cat 或进 journald，token 绝不能落盘。"""
        from core import logs

        summary = self._summary()
        summary["accounts"][0]["message"] = "失败：Bearer abcdefghij" + "x" * 50
        logs.append(summary)
        record = logs.tail(1)[0]
        self.assertIn("[已隐藏]", record["accounts"][0]["message"])
        self.assertNotIn("x" * 50, record["accounts"][0]["message"])

    def test_quiet_poll_is_not_written(self):
        """轮询一天跑 4 次，绝大多数无事。全写进去会淹没真事件。"""
        from core import logs

        logs.append(self._summary(mode="poll", quiet=True))
        self.assertEqual(logs.tail(10), [])
        # 有动作的轮询要写
        logs.append(self._summary(mode="poll", quiet=False))
        self.assertEqual(len(logs.tail(10)), 1)

    def test_latest_first_and_limit(self):
        from core import logs

        for i in range(3):
            summary = self._summary()
            summary["finishedAt"] = 1000 + i
            logs.append(summary)
        records = logs.tail(2)
        self.assertEqual(len(records), 2)
        # 最新的在前
        self.assertEqual(records[0]["ts"], 1002)

    def test_broken_line_is_skipped(self):
        """写到一半断电会留下半行 JSON，不能因此让整个读取失败。"""
        from core import logs

        logs.append(self._summary())
        with open(logs.log_file(), "a", encoding="utf-8") as handle:
            handle.write("{不是合法 JSON\n")
        records = logs.tail(5)
        self.assertEqual(len(records), 1)  # 坏行被跳过，好行还在

    def test_months_sorted_newest_first(self):
        from core import logs
        from core import paths

        paths.ensure_private_dir(paths.logs_dir())
        for month in ("2026-09", "2026-11", "2026-10"):
            (paths.logs_dir() / f"{month}.log").write_text("", encoding="utf-8")
        # 非 YYYY-MM 的文件不该被列进来
        (paths.logs_dir() / "notes.log").write_text("", encoding="utf-8")
        self.assertEqual(logs.months(), ["2026-11", "2026-10", "2026-09"])

    def test_prune_keeps_recent_months(self):
        from core import logs
        from core import paths

        paths.ensure_private_dir(paths.logs_dir())
        months = [f"2026-{m:02d}" for m in range(1, 10)]
        for month in months:
            (paths.logs_dir() / f"{month}.log").write_text("", encoding="utf-8")
        removed = logs.prune()
        self.assertEqual(len(removed), len(months) - logs.KEEP_MONTHS)
        self.assertEqual(len(logs.months()), logs.KEEP_MONTHS)
