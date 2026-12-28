# -*- coding: utf-8 -*-
"""东财人气榜 pop_rank_100_east 涨跌额离线单元测试（不依赖真实网络）。"""
import unittest
from unittest import mock

import pandas as pd

from adata.sentiment.hot import Hot

# 2026-12-28 从东财抓取的真实行情（push2 ulist.np，fltt=2），f4 为东财原生涨跌额，f18 为昨收
REAL_QUOTES = [
    {"f2": 9.32, "f3": 10.04, "f4": 0.85, "f12": "002212", "f14": "天融信", "f18": 8.47},
    {"f2": 14.14, "f3": 10.04, "f4": 1.29, "f12": "000555", "f14": "神州信息", "f18": 12.85},
    {"f2": 14.62, "f3": 10.01, "f4": 1.33, "f12": "000837", "f14": "秦川机床", "f18": 13.29},
    {"f2": 5.25, "f3": 10.06, "f4": 0.48, "f12": "600120", "f14": "浙江东方", "f18": 4.77},
    {"f2": 6.35, "f3": -10.06, "f4": -0.71, "f12": "002086", "f14": "东方海洋", "f18": 7.06},
    {"f2": 12.83, "f3": 10.03, "f4": 1.17, "f12": "002045", "f14": "国光电器", "f18": 11.66},
    {"f2": 17.6, "f3": 1.09, "f4": 0.19, "f12": "002439", "f14": "启明星辰", "f18": 17.41},
    {"f2": 20.67, "f3": 10.01, "f4": 1.88, "f12": "600105", "f14": "永鼎股份", "f18": 18.79},
    {"f2": 1528.0, "f3": -0.23, "f4": -3.49, "f12": "600519", "f14": "贵州茅台", "f18": 1531.49},
]


class _FakeResponse(object):
    def __init__(self, payload):
        self.status_code = 200
        self._payload = payload

    def json(self):
        return self._payload


def _market_prefix(code):
    return "SH" if code.startswith("6") else "SZ"


class PopRank100EastChangeTestCase(unittest.TestCase):

    def _run(self, quotes):
        rank_payload = {"data": [{"sc": _market_prefix(q["f12"]) + q["f12"], "rk": i + 1}
                                 for i, q in enumerate(quotes)]}
        quote_payload = {"data": {"diff": quotes}}
        self.quote_params = None

        def fake_request(method="get", url=None, **kwargs):
            if "getAllCurrentList" in url:
                return _FakeResponse(rank_payload)
            self.quote_params = kwargs.get("params")
            return _FakeResponse(quote_payload)

        with mock.patch("adata.sentiment.hot.requests.request", side_effect=fake_request):
            return Hot.pop_rank_100_east()

    def test_request_includes_change_field_f4(self):
        self._run(REAL_QUOTES)
        self.assertIn("f4", self.quote_params["fields"].split(","))

    def test_change_matches_eastmoney_f4_on_real_payload(self):
        df = self._run(REAL_QUOTES)
        self.assertEqual(list(df.columns), ["rank", "stock_code", "short_name", "price", "change", "change_pct"])
        self.assertEqual(len(REAL_QUOTES), len(df))
        for i, q in enumerate(REAL_QUOTES):
            row = df.iloc[i]
            self.assertEqual(q["f12"], row["stock_code"])
            self.assertAlmostEqual(q["f4"], float(row["change"]), places=3, msg=q["f12"])
            self.assertAlmostEqual(round(q["f2"] - q["f18"], 2), float(row["change"]), places=3, msg=q["f12"])

    def test_limit_up_and_limit_down(self):
        df = self._run(REAL_QUOTES).set_index("stock_code")
        # 涨停：旧公式 9.32 * 10.04 / 100 = 0.9357，实际涨跌额 0.85
        self.assertAlmostEqual(0.85, float(df.loc["002212", "change"]), places=3)
        # 跌停：旧公式 6.35 * -10.06 / 100 = -0.6388，实际涨跌额 -0.71
        self.assertAlmostEqual(-0.71, float(df.loc["002086", "change"]), places=3)

    def test_normal_move(self):
        df = self._run(REAL_QUOTES).set_index("stock_code")
        self.assertAlmostEqual(0.19, float(df.loc["002439", "change"]), places=3)
        self.assertAlmostEqual(-3.49, float(df.loc["600519", "change"]), places=3)

    def test_rank_order_and_other_columns_unchanged(self):
        df = self._run(REAL_QUOTES)
        self.assertEqual(list(range(1, len(REAL_QUOTES) + 1)), df["rank"].tolist())
        self.assertEqual("天融信", df.iloc[0]["short_name"])
        self.assertAlmostEqual(9.32, float(df.iloc[0]["price"]), places=3)
        self.assertAlmostEqual(10.04, float(df.iloc[0]["change_pct"]), places=3)

    def test_suspended_placeholder_returns_nan(self):
        quotes = [
            {"f2": 9.32, "f3": 10.04, "f4": 0.85, "f12": "002212", "f14": "天融信"},
            {"f2": "-", "f3": "-", "f4": "-", "f12": "000001", "f14": "平安银行"},
            {"f2": None, "f3": None, "f4": None, "f12": "600000", "f14": "浦发银行"},
        ]
        df = self._run(quotes).set_index("stock_code")
        self.assertAlmostEqual(0.85, float(df.loc["002212", "change"]), places=3)
        self.assertTrue(pd.isna(df.loc["000001", "change"]))
        self.assertTrue(pd.isna(df.loc["000001", "price"]))
        self.assertTrue(pd.isna(df.loc["600000", "change"]))

    def test_missing_f4_falls_back_to_pre_close_formula(self):
        quotes = [
            {"f2": 9.32, "f3": 10.04, "f4": "-", "f12": "002212", "f14": "天融信"},
            {"f2": 6.35, "f3": -10.06, "f12": "002086", "f14": "东方海洋"},
            {"f2": 17.6, "f3": 1.09, "f4": None, "f12": "002439", "f14": "启明星辰"},
        ]
        df = self._run(quotes).set_index("stock_code")
        self.assertAlmostEqual(0.85, float(df.loc["002212", "change"]), places=3)
        self.assertAlmostEqual(-0.71, float(df.loc["002086", "change"]), places=3)
        self.assertAlmostEqual(0.19, float(df.loc["002439", "change"]), places=3)

    def test_f4_column_absent_falls_back(self):
        quotes = [
            {"f2": 9.32, "f3": 10.04, "f12": "002212", "f14": "天融信"},
            {"f2": 6.35, "f3": -10.06, "f12": "002086", "f14": "东方海洋"},
        ]
        df = self._run(quotes).set_index("stock_code")
        self.assertAlmostEqual(0.85, float(df.loc["002212", "change"]), places=3)
        self.assertAlmostEqual(-0.71, float(df.loc["002086", "change"]), places=3)

    def test_fallback_change_pct_minus_100_no_division_by_zero(self):
        quotes = [
            {"f2": 0.0, "f3": -100.0, "f4": "-", "f12": "002212", "f14": "天融信"},
            {"f2": 9.32, "f3": 10.04, "f4": 0.85, "f12": "000555", "f14": "神州信息"},
        ]
        df = self._run(quotes).set_index("stock_code")
        self.assertTrue(pd.isna(df.loc["002212", "change"]))
        self.assertAlmostEqual(0.85, float(df.loc["000555", "change"]), places=3)


if __name__ == "__main__":
    unittest.main()
