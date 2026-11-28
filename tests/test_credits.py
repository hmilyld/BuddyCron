"""积分：字段解析与到期计算。"""

import unittest

from core import http


class CreditsParseTests(unittest.TestCase):
    def test_num_handles_string_and_garbage(self):
        from core import credits

        self.assertEqual(credits._num("223.92000018"), 223.92000018)
        self.assertEqual(credits._num(None), 0.0)
        self.assertEqual(credits._num("abc"), 0.0)
        self.assertEqual(credits._num(True), 0.0)


class ExpiryTests(unittest.TestCase):
    """到期时间。积分会过期，算错就等于让人白白看着额度作废。"""

    def test_date_accepts_datetime_string_and_timestamp(self):
        from core import credits

        # packages 接口给的是这种形态
        self.assertEqual(credits._date("2026-12-03 16:57:04"), "2026-12-03")
        self.assertEqual(credits._date("2026-12-03"), "2026-12-03")
        # 毫秒时间戳
        self.assertEqual(credits._date(1796288224000), "2026-12-03")
        self.assertEqual(credits._date(None), "")
        self.assertEqual(credits._date(""), "")
        self.assertEqual(credits._date("garbage"), "")

    def test_days_left_counts_from_today(self):
        import datetime as dt
        from core import credits

        today = dt.date.today()
        self.assertEqual(credits._days_left(today.isoformat()), 0)
        self.assertEqual(
            credits._days_left((today + dt.timedelta(days=7)).isoformat()), 7
        )
        self.assertEqual(
            credits._days_left((today - dt.timedelta(days=1)).isoformat()), -1
        )
        self.assertIsNone(credits._days_left(""))

    def test_nearest_expiry_skips_expired(self):
        """已过期的包不该当「最近到期」——它已经没有「还剩几天」的意义了。"""
        from core import credits

        packages = [
            {"expiresAt": "2020-01-01", "daysLeft": -300, "remain": 999, "name": "旧包"},
            {"expiresAt": "2026-12-03", "daysLeft": 27, "remain": 1500, "name": "近的"},
            {"expiresAt": "2027-01-01", "daysLeft": 420, "remain": 100, "name": "远的"},
        ]
        nearest = credits._nearest_expiry(packages)
        self.assertEqual(nearest["name"], "近的")

    def test_nearest_expiry_none_when_all_expired(self):
        from core import credits

        self.assertIsNone(credits._nearest_expiry([{"expiresAt": "", "daysLeft": None}]))

    def test_packages_sort_by_expiry_and_drop_empty(self):
        """空包（剩余和总量都是 0）不该占版面。"""
        from core import credits

        def fake_post(url, headers, body, budget=None, **kwargs):
            return 200, {
                "code": 0,
                "data": {
                    "Accounts": [
                        {
                            "PackageCode": "A",
                            "SubProductName": "晚的",
                            "CycleCapacitySizePrecise": "100",
                            "CycleCapacityRemainPrecise": "100",
                            "CycleEndTime": "2027-01-01 00:00:00",
                        },
                        {
                            "PackageCode": "B",
                            "SubProductName": "早的",
                            "CycleCapacitySizePrecise": "500",
                            "CycleCapacityRemainPrecise": "200",
                            "CycleEndTime": "2026-12-01 00:00:00",
                        },
                        {
                            "PackageCode": "C",
                            "SubProductName": "空的",
                            "CycleCapacitySizePrecise": "0",
                            "CycleCapacityRemainPrecise": "0",
                            "CycleEndTime": "2026-12-01 00:00:00",
                        },
                    ]
                },
            }

        original = credits.http.post_retry
        credits.http.post_retry = fake_post
        try:
            packages = credits._packages(
                {"auth": {"endpoint": "https://www.codebuddy.cn"}},
                http.Budget(30),
                "/billing/meter/get-user-resource-free-packages",
                credits.FREE_CODES,
            )
        finally:
            credits.http.post_retry = original

        self.assertEqual([p["name"] for p in packages], ["早的", "晚的"])
        self.assertEqual(packages[0]["remain"], 200.0)
        self.assertEqual(packages[0]["expiresAt"], "2026-12-01")
