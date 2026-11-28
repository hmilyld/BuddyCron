"""HTTP 层：双码校验、鉴权判定、信封穿透、时间预算。"""

import unittest

from core import http


class ApiSuccessTests(unittest.TestCase):
    def test_http_200_with_business_failure_is_not_success(self):
        # 这是整个项目最容易踩的坑：只看 HTTP 码会把业务失败当成功。
        self.assertFalse(http.api_success(200, {"code": 10001, "msg": "今天已签到"}))
        self.assertTrue(http.api_success(200, {"code": 0, "data": {}}))
        self.assertTrue(http.api_success(200, {}))
        self.assertFalse(http.api_success(500, {"code": 0}))
        self.assertFalse(http.api_success(400, {"code": 0}))

    def test_string_code_is_not_treated_as_success(self):
        # 服务端只会给 int。字符串 "0" 属于畸形数据，按「不成功」处理：
        # 误判成功会让一次失败的写操作被当成已完成，而误判失败最坏只是多查一次。
        self.assertFalse(http.api_success(200, {"code": "0"}))
        self.assertFalse(http.api_success(200, {"code": 10001}))


class UnauthorizedTests(unittest.TestCase):
    def test_explicit_auth_semantics(self):
        self.assertTrue(http.is_unauthorized(401, {}))
        self.assertTrue(http.is_unauthorized(403, {}))
        self.assertTrue(http.is_unauthorized(200, {"msg": "invalid_token"}))
        self.assertTrue(http.is_unauthorized(200, {"msg": "登录已失效，请重新登录"}))
        self.assertTrue(http.is_unauthorized(200, {"msg": "凭证已过期"}))

    def test_business_copy_does_not_trigger_refresh(self):
        # 旧实现用 message.contains("token") 兜底，这几种都会误触发刷新，
        # 而刷新失败又整轮中止 —— 一次无关报错就把当天签到弄没了。
        self.assertFalse(http.is_unauthorized(200, {"msg": "token 兑换活动已结束"}))
        self.assertFalse(http.is_unauthorized(200, {"msg": "登录即送 100 额度"}))
        self.assertFalse(http.is_unauthorized(200, {"msg": "请登录后查看活动列表"}))
        self.assertFalse(http.is_unauthorized(200, {"msg": "请求不合法"}))

    def test_network_failure_is_not_auth_failure(self):
        self.assertFalse(http.is_unauthorized(http.CODE_NO_NETWORK, {"error": "timeout"}))


class DigTests(unittest.TestCase):
    def test_penetrates_wrappers(self):
        self.assertEqual(http.dig({"data": {"today_checked_in": True}}, "today_checked_in"), True)
        self.assertEqual(
            http.dig({"result": {"resp": {"streak": {"days": 3}}}}, "streak"), {"days": 3}
        )
        self.assertIsNone(http.dig({"data": {}}, "missing"))

    def test_array_items_are_searched(self):
        self.assertEqual(http.dig({"data": [{"name": "a"}, {"name": "b"}]}, "name"), "a")

    def test_null_is_treated_as_absent(self):
        self.assertIsNone(http.dig({"a": None}, "a"))


class AsIntTests(unittest.TestCase):
    def test_handles_strings_and_garbage(self):
        self.assertEqual(http.as_int("12"), 12)
        self.assertEqual(http.as_int(12.7), 12)
        self.assertEqual(http.as_int("abc", 5), 5)
        self.assertEqual(http.as_int(None, 7), 7)
        # bool 是 int 的子类，必须排除，否则 True 会变成 1
        self.assertEqual(http.as_int(True, 9), 9)


class BudgetTests(unittest.TestCase):
    def test_child_is_capped_by_remaining(self):
        parent = http.Budget(10)
        child = parent.child(100)
        self.assertLessEqual(child.left(), parent.left() + 0.01)

    def test_expired_budget_short_circuits(self):
        budget = http.Budget(0)
        self.assertTrue(budget.expired())
        self.assertEqual(budget.child(50).seconds, 0)
