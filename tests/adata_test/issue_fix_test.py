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
from adata.fund.info.fund_info import FundInfo
from adata.stock.info.stock_code import StockCode
from adata.stock.market.capital_flow.stock_capital_flow import StockCapitalFlow
from adata.stock.market.concepth_market.concept_market_ths import ConceptMarketThs
from adata.stock.market.stock_dividend import StockDividend
from adata.stock.market.stock_market.stock_market_baidu import StockMarketBaiDu


class _FakeResponse(object):
    """模拟 requests.Response"""

    def __init__(self, status_code=200, payload=None, text=""):
        self.status_code = status_code
        self._payload = payload
        self.text = text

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

    def test_no_retry_on_too_many_redirects(self):
        """确定性异常（重定向死循环）直接抛出，不重复请求"""
        sun = SunRequests()
        err = requests.exceptions.TooManyRedirects("Exceeded 30 redirects")
        with mock.patch("adata.common.utils.sunrequests.requests.request", side_effect=err) as req_mock:
            with self.assertRaises(requests.exceptions.TooManyRedirects):
                sun.request(url="http://example.com", times=3, retry_wait_time=0)
        self.assertEqual(req_mock.call_count, 1)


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

    def test_no_hardcoded_host(self):
        """手动写死 Host 会在 301 跨域名重定向时导致死循环"""
        self.assertNotIn("Host", baidu_headers.json_headers)
        self.assertNotIn("Host", baidu_headers.text_headers)


class StockDividendTest(unittest.TestCase):
    """分红接口非 200 时返回带列空表"""

    def test_non_200_returns_empty_with_columns(self):
        with mock.patch("adata.stock.market.stock_dividend.requests.request",
                        return_value=_FakeResponse(status_code=403, text="")):
            df = StockDividend().get_dividend(stock_code="000001")
        self.assertTrue(df.empty)
        self.assertEqual(["report_date", "dividend_plan", "ex_dividend_date"], list(df.columns))


class NewSubEastTest(unittest.TestCase):
    """#157 东财新股翻页：某页返回空数据后应立即结束，不能空转到 200 页"""

    def test_stop_on_empty_page(self):
        first_page = {"result": {"data": [{
            "SECURITY_CODE": "301999", "SECURITY_NAME": "测试新股",
            "TRADE_MARKET": "深圳证券交易所", "LISTING_DATE": "2025-01-01",
        }]}}
        empty_page = {"result": {"data": []}}
        side_effect = [_FakeResponse(payload=first_page), _FakeResponse(payload=empty_page)]
        with mock.patch("adata.stock.info.stock_code.requests.request", side_effect=side_effect) as req_mock:
            df = StockCode()._StockCode__new_sub_east(wait_time=0)
        self.assertEqual(2, req_mock.call_count)
        self.assertEqual(["301999"], df["stock_code"].tolist())


class FundInfoTest(unittest.TestCase):
    """ETF 列表请求异常时返回带列空表，不向调用方抛异常"""

    def test_connection_error_returns_empty_df(self):
        err = requests.exceptions.ConnectionError("RemoteDisconnected")
        with mock.patch("adata.fund.info.fund_info.requests.request", side_effect=err):
            df = FundInfo().all_etf_exchange_traded_info(wait_time=0)
        self.assertTrue(df.empty)
        self.assertEqual(["fund_code", "short_name", "net_value"], list(df.columns))


class CapitalFlowFallbackTest(unittest.TestCase):
    """资金流门面：东财返回空时降级到百度"""

    def test_fallback_to_baidu(self):
        empty = pd.DataFrame(data=[], columns=["stock_code", "trade_time"])
        baidu_df = pd.DataFrame(data=[{"stock_code": "000001"}])
        flow = StockCapitalFlow()
        with mock.patch.object(flow.east_capital_flow, "get_capital_flow_min", return_value=empty), \
                mock.patch.object(flow.baidu_capital_flow, "get_capital_flow_min",
                                  return_value=baidu_df) as baidu_mock:
            df = flow.get_capital_flow_min(stock_code="000001")
        self.assertEqual(1, baidu_mock.call_count)
        self.assertEqual(1, len(df))


class StockMarketBaiduBarTest(unittest.TestCase):
    """百度分时成交缺少 detailinfos 时返回带列空表"""

    def test_missing_detailinfos_returns_empty(self):
        payload = {"ResultCode": "0", "Result": {"basicinfos": {"name": "平安银行"}}}
        with mock.patch("adata.stock.market.stock_market.stock_market_baidu.requests.request",
                        return_value=_FakeResponse(payload=payload)):
            df = StockMarketBaiDu().get_market_bar(stock_code="000001")
        self.assertTrue(df.empty)
        self.assertEqual(["stock_code", "trade_time", "price", "volume", "bs_type"], list(df.columns))


if __name__ == "__main__":
    unittest.main()
