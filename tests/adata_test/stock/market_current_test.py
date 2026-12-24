# -*- coding: utf-8 -*-
"""Unit tests for list_market_current on Sina and QQ quote sources."""
import unittest
from unittest.mock import Mock, patch

import pandas as pd

from adata.stock.market.stock_market.stock_market import StockMarket
from adata.stock.market.stock_market.stock_market_qq import StockMarketQQ
from adata.stock.market.stock_market.stock_market_sina import StockMarketSina
from adata.stock.market.stock_market.stock_market_template import (
    convert_market_current_units, is_beijing_stock_code)


CURRENT_COLUMNS = ['stock_code', 'short_name', 'price', 'change', 'change_pct', 'volume', 'amount']

SINA_TEXT = (
    'var hq_str_s_sz000001="平安银行,11.92,0.15,1.27,1436120,169670";\n'
    'var hq_str_s_sh600519="贵州茅台,1530.000,29.070,1.94,37488,568536";\n'
    'var hq_str_s_sz300750="宁德时代,207.76,-1.040,-0.50,396783,832542";\n'
    'var hq_str_s_sh900901="云赛Ｂ股,0.502,-0.008,-1.57,10182,51";\n'
    'var hq_str_s_bj920445="龙竹科技,5.540,-0.010,-0.180,578621,3202650.030";\n'
    'var hq_str_s_bj872925="锦好医疗,31.680,0.000,0.000,12345,67890.120";\n'
    'var hq_str_s_bj430047="诺思兰德,8.170,0.000,0.000,2000,16340.000";\n'
)

# Live Tencent simple quotes append a trailing empty field for SH/SZ names.
QQ_TEXT = (
    'v_s_sz000001="51~平安银行~000001~11.92~0.15~1.27~1436121~169670~~2313.19~GP-A~";\n'
    'v_s_sh600519="1~贵州茅台~600519~1530.00~29.07~1.94~37488~568536~~19126.25~GP-A~";\n'
    'v_s_sz300750="51~宁德时代~300750~207.76~-1.04~-0.50~396783~832543~~9613.57~GP-A-CYB~";\n'
    'v_s_sh900901="1~云赛Ｂ股~900901~0.502~-0.008~-1.57~10183~51~~6.87~GP-B~";\n'
    'v_s_bj920445="62~龙竹科技~920445~5.54~-0.01~-0.18~5786~320.27~~8.21~GP";\n'
    'v_s_bj872925="62~锦好医疗~872925~31.68~0.00~0.00~123~45.67~~31.19~GP";\n'
    'v_s_bj430047="62~诺思兰德~430047~8.17~0.00~0.00~20~1.63~~22.41~GP";\n'
)


def _response(text, status_code=200):
    res = Mock()
    res.text = text
    res.status_code = status_code
    return res


def _row(df, stock_code):
    matched = df[df['stock_code'] == stock_code]
    if matched.empty:
        raise AssertionError('missing stock_code %s in %s' % (stock_code, df))
    return matched.iloc[0]


class MarketCurrentUnitTestCase(unittest.TestCase):

    def test_beijing_code_detection(self):
        self.assertTrue(is_beijing_stock_code('920445'))
        self.assertTrue(is_beijing_stock_code('872925'))
        self.assertTrue(is_beijing_stock_code('430047'))
        self.assertTrue(is_beijing_stock_code('810011'))
        self.assertFalse(is_beijing_stock_code('000001'))
        self.assertFalse(is_beijing_stock_code('600519'))
        self.assertFalse(is_beijing_stock_code('900901'))
        self.assertFalse(is_beijing_stock_code('300750'))

    def test_convert_units_accepts_pandas_string_dtype(self):
        data = [
            ['000001', '平安银行', '11.92', '0.15', '1.27', '1436120', '169670'],
            ['920445', '龙竹科技', '5.540', '-0.010', '-0.180', '578621', '3202650.030'],
            ['872925', '锦好医疗', '31.680', '0.000', '0.000', '12345', '67890.120'],
        ]
        result_df = pd.DataFrame(data=data, columns=CURRENT_COLUMNS).astype('string')
        self.assertTrue(pd.api.types.is_string_dtype(result_df['volume']))

        converted = convert_market_current_units(result_df.copy(), convert_beijing=False)
        sh_row = _row(converted, '000001')
        bj92_row = _row(converted, '920445')
        bj87_row = _row(converted, '872925')
        self.assertEqual(int(sh_row['volume']), 143612000)
        self.assertAlmostEqual(float(sh_row['amount']), 1696700000.0)
        self.assertEqual(int(bj92_row['volume']), 578621)
        self.assertAlmostEqual(float(bj92_row['amount']), 3202650.030)
        self.assertEqual(int(bj87_row['volume']), 12345)
        self.assertAlmostEqual(float(bj87_row['amount']), 67890.120)

        converted_bj = convert_market_current_units(result_df.copy(), convert_beijing=True)
        self.assertEqual(int(_row(converted_bj, '920445')['volume']), 57862100)
        self.assertAlmostEqual(float(_row(converted_bj, '920445')['amount']), 32026500300.0, places=2)
        self.assertEqual(int(_row(converted_bj, '872925')['volume']), 1234500)
        self.assertAlmostEqual(float(_row(converted_bj, '872925')['amount']), 678901200.0, places=2)

    @patch('adata.stock.market.stock_market.stock_market_sina.requests.request')
    def test_sina_list_market_current_sh_sz_bse(self, mock_request):
        mock_request.return_value = _response(SINA_TEXT)
        df = StockMarketSina().list_market_current(
            code_list=['000001', '600519', '300750', '900901', '920445', '872925', '430047'])

        self.assertEqual(list(df.columns), CURRENT_COLUMNS)
        self.assertEqual(len(df), 7)
        self.assertTrue(pd.api.types.is_numeric_dtype(df['volume']))
        self.assertTrue(pd.api.types.is_numeric_dtype(df['amount']))

        self.assertEqual(int(_row(df, '000001')['volume']), 143612000)
        self.assertAlmostEqual(float(_row(df, '000001')['amount']), 1696700000.0)
        self.assertEqual(int(_row(df, '600519')['volume']), 3748800)
        self.assertAlmostEqual(float(_row(df, '600519')['amount']), 5685360000.0)
        self.assertEqual(int(_row(df, '300750')['volume']), 39678300)
        self.assertAlmostEqual(float(_row(df, '300750')['amount']), 8325420000.0)
        self.assertEqual(int(_row(df, '900901')['volume']), 1018200)
        self.assertAlmostEqual(float(_row(df, '900901')['amount']), 510000.0)

        # Sina Beijing quotes are already shares and yuan.
        self.assertEqual(int(_row(df, '920445')['volume']), 578621)
        self.assertAlmostEqual(float(_row(df, '920445')['amount']), 3202650.030)
        self.assertEqual(int(_row(df, '872925')['volume']), 12345)
        self.assertAlmostEqual(float(_row(df, '872925')['amount']), 67890.120)
        self.assertEqual(int(_row(df, '430047')['volume']), 2000)
        self.assertAlmostEqual(float(_row(df, '430047')['amount']), 16340.000)

        requested_url = mock_request.call_args[0][1]
        self.assertIn('s_sz000001', requested_url)
        self.assertIn('s_sh600519', requested_url)
        self.assertIn('s_bj920445', requested_url)
        self.assertIn('s_bj872925', requested_url)

    @patch('adata.stock.market.stock_market.stock_market_qq.requests.request')
    def test_qq_list_market_current_sh_sz_bse(self, mock_request):
        mock_request.return_value = _response(QQ_TEXT)
        df = StockMarketQQ().list_market_current(
            code_list=['000001', '600519', '300750', '900901', '920445', '872925', '430047'])

        self.assertEqual(list(df.columns), CURRENT_COLUMNS)
        self.assertEqual(len(df), 7)
        self.assertTrue(pd.api.types.is_numeric_dtype(df['volume']))
        self.assertTrue(pd.api.types.is_numeric_dtype(df['amount']))

        # Tencent SH/SZ quotes use lots and 万元, including the extra trailing field.
        self.assertEqual(int(_row(df, '000001')['volume']), 143612100)
        self.assertAlmostEqual(float(_row(df, '000001')['amount']), 1696700000.0)
        self.assertEqual(int(_row(df, '600519')['volume']), 3748800)
        self.assertAlmostEqual(float(_row(df, '600519')['amount']), 5685360000.0)
        self.assertEqual(int(_row(df, '300750')['volume']), 39678300)
        self.assertAlmostEqual(float(_row(df, '300750')['amount']), 8325430000.0)
        self.assertEqual(int(_row(df, '900901')['volume']), 1018300)
        self.assertAlmostEqual(float(_row(df, '900901')['amount']), 510000.0)

        # Tencent Beijing quotes also use lots and 万元.
        self.assertEqual(int(_row(df, '920445')['volume']), 578600)
        self.assertAlmostEqual(float(_row(df, '920445')['amount']), 3202700.0)
        self.assertEqual(int(_row(df, '872925')['volume']), 12300)
        self.assertAlmostEqual(float(_row(df, '872925')['amount']), 456700.0)
        self.assertEqual(int(_row(df, '430047')['volume']), 2000)
        self.assertAlmostEqual(float(_row(df, '430047')['amount']), 16300.0)

        requested_url = mock_request.call_args[0][1]
        self.assertIn('s_sz000001', requested_url)
        self.assertIn('s_bj920445', requested_url)
        self.assertIn('s_bj872925', requested_url)

    @patch('adata.stock.market.stock_market.stock_market_qq.requests.request')
    def test_qq_parses_legacy_eleven_field_payload(self, mock_request):
        mock_request.return_value = _response(
            'v_s_sz000936="51~华西股份~000936~12.60~1.15~10.04~69137~8711~~111.64~GP-A";')
        df = StockMarketQQ().list_market_current(code_list=['000936'])
        self.assertEqual(len(df), 1)
        self.assertEqual(_row(df, '000936')['short_name'], '华西股份')
        self.assertEqual(int(_row(df, '000936')['volume']), 6913700)
        self.assertAlmostEqual(float(_row(df, '000936')['amount']), 87110000.0)

    @patch('adata.stock.market.stock_market.stock_market_sina.requests.request')
    def test_facade_falls_back_to_qq_when_sina_empty(self, mock_request):
        # Sina and QQ share the same SunRequests instance, so one patch covers both.
        def _side_effect(method='get', url=None, **kwargs):
            if url and 'sinajs.cn' in url:
                return _response('')
            if url and 'gtimg.cn' in url:
                return _response(QQ_TEXT)
            return _response('', status_code=500)

        mock_request.side_effect = _side_effect
        df = StockMarket().list_market_current(code_list=['000001', '600519', '920445', '872925'])
        self.assertGreaterEqual(len(df), 4)
        self.assertEqual(int(_row(df, '000001')['volume']), 143612100)
        self.assertEqual(int(_row(df, '920445')['volume']), 578600)
        self.assertEqual(int(_row(df, '872925')['volume']), 12300)
        requested_urls = [call.kwargs.get('url') or (call.args[1] if len(call.args) > 1 else None)
                          for call in mock_request.call_args_list]
        self.assertTrue(any(url and 'sinajs.cn' in url for url in requested_urls))
        self.assertTrue(any(url and 'gtimg.cn' in url for url in requested_urls))

    @patch('adata.stock.market.stock_market.stock_market_sina.requests.request')
    def test_sina_empty_payload_keeps_columns(self, mock_request):
        mock_request.return_value = _response('var hq_str_s_bj872925="";\n')
        df = StockMarketSina().list_market_current(code_list=['872925'])
        self.assertTrue(df.empty)
        self.assertEqual(list(df.columns), CURRENT_COLUMNS)


if __name__ == '__main__':
    unittest.main()
