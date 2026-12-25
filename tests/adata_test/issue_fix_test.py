# -*- coding: utf-8 -*-
"""
@desc: issue 修复相关的离线单元测试（不依赖真实网络）
@author: 1nchaos
@time: 2026/12/25
@log: change log
"""
import unittest
from unittest import mock

import pandas as pd
import requests

from adata.common.headers import baidu_headers
from adata.common.utils.code_utils import get_east_market_id
from adata.common.utils.sunrequests import SunRequests
from adata.stock.info.stock_code import StockCode
from adata.stock.market.concepth_market.concept_market_ths import ConceptMarketThs


class _FakeResponse(object):
    """模拟 requests.Response"""

    def __init__(self, status_code=200, payload=None):
        self.status_code = status_code
        self._payload = payload

    def json(self):
        return self._payload


class SunRequestsTest(unittest.TestCase):
    """#186 网络异常重试"""

    def test_retry_on_connection_error(self):
        sun = SunRequests()
        side_effect = [requests.exceptions.ConnectionError("Remote end closed connection"), _FakeResponse(200)]
        with mock.patch("adata.common.utils.sunrequests.requests.request", side_effect=side_effect) as req_mock:
            res = sun.request(url="http://example.com", times=3, retry_wait_time=0)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(req_mock.call_count, 2)

    def test_raise_after_retry_exhausted(self):
        sun = SunRequests()
        err = requests.exceptions.ConnectionError("RemoteDisconnected")
        with mock.patch("adata.common.utils.sunrequests.requests.request", side_effect=err) as req_mock:
            with self.assertRaises(requests.exceptions.ConnectionError):
                sun.request(url="http://example.com", times=3, retry_wait_time=0)
        self.assertEqual(req_mock.call_count, 3)


class EastMarketIdTest(unittest.TestCase):
    """#158 沪 B（900xxx）等非 6 开头沪市代码的 secid 市场编号"""

    def test_east_market_id(self):
        self.assertEqual(get_east_market_id("900938"), 1)
        self.assertEqual(get_east_market_id("600519"), 1)
        self.assertEqual(get_east_market_id("510300"), 1)
        self.assertEqual(get_east_market_id("000001"), 0)
        self.assertEqual(get_east_market_id("300059"), 0)
        self.assertEqual(get_east_market_id("872925"), 0)
        self.assertEqual(get_east_market_id("159915"), 0)


class AllCodeFallbackTest(unittest.TestCase):
    """#157/#177 远程代码源被限流返回不全时使用本地全量代码缓存兜底"""

    def test_local_cache_fallback(self):
        partial = pd.DataFrame(
            data=[{"stock_code": "000001", "short_name": "平安银行", "exchange": "SZ", "list_date": None}],
            columns=["stock_code", "short_name", "exchange", "list_date"],
        )
        with mock.patch.object(StockCode, "_StockCode__market_rank_baidu", return_value=partial), \
                mock.patch.object(StockCode, "_StockCode__market_rank_east", return_value=partial), \
                mock.patch.object(StockCode, "market_rank_sina", return_value=partial), \
                mock.patch.object(StockCode, "_StockCode__new_sub_east", return_value=pd.DataFrame()):
            df = StockCode().all_code(wait_time=0)
        self.assertGreater(len(df), 5000)
        self.assertEqual(["stock_code", "short_name", "exchange", "list_date"], list(df.columns))
        self.assertTrue(df["stock_code"].str.len().eq(6).all())
        self.assertIn("000001", set(df["stock_code"]))


class ConceptMarketThsTest(unittest.TestCase):
    """#173 同花顺概念行情末尾无效占位行过滤"""

    def test_filter_invalid_placeholder_row(self):
        fake_text = (
            'quotebridge_v6_line_48_886011({"data":'
            '"20260120,100.1,101.2,99.5,100.8,1000,20000.0;'
            '20260121,101.0,102.0,100.0,101.5,2000,30000.0;'
            '20260122,--,--,--,101.68,0,--","name":"test"})'
        )

        class _FakeConceptMarketThs(ConceptMarketThs):
            def _get_text(self, api_url, code):
                return fake_text

        df = _FakeConceptMarketThs().get_market_concept_ths(index_code="886011")
        self.assertEqual(2, len(df))
        self.assertEqual(["2026-01-20", "2026-01-21"], df["trade_date"].tolist())


class BaiduHeadersTest(unittest.TestCase):
    """#185 去掉写死的历史 Cookie"""

    def test_no_hardcoded_cookie(self):
        self.assertNotIn("Cookie", baidu_headers.json_headers)
        self.assertNotIn("Cookie", baidu_headers.text_headers)


if __name__ == "__main__":
    unittest.main()
