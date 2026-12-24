# -*- coding: utf-8 -*-
"""ETF 当前行情涨跌额/涨跌幅单元测试。"""
import unittest
from unittest.mock import patch

from adata.common.exception.exception_msg import THS_IP_LIMIT_MSG, THS_IP_LIMIT_RES
from adata.fund.market.etf_market_ths import ETFMarketThs


def _today_js(fund_code, price, trade_date='20261222', k_suffix='01', dt='1500'):
    return (
        f'quotebridge_v6_line_hs_{fund_code}_{k_suffix}_today({{"hs_{fund_code}":{{'
        f'"1":"{trade_date}","7":"{price}","8":"{price}","9":"{price}","11":"{price}",'
        f'"13":1000,"19":"1000.000","74":"","1968584":"","66":"","open":0,"dt":"{dt}",'
        f'"name":"ETF","marketType":""}}}})'
    )


def _realhead_js(fund_code, pre_close, update_time=None):
    pre_text = '' if pre_close is None else str(pre_close)
    fields = [f'"5":"{fund_code}"', f'"6":"{pre_text}"', '"10":"1.000"']
    if update_time:
        fields.append(f'"updateTime":"{update_time}"')
    return (
        f'quotebridge_v6_realhead_hs_{fund_code}_last({{"items":{{'
        f'{",".join(fields)}}}}})'
    )


def _last5_js(fund_code, bars, k_suffix='01'):
    data = ';'.join(bars)
    return (
        f'quotebridge_v6_line_hs_{fund_code}_{k_suffix}_last5({{'
        f'"today":"20261222","data":"{data}"}})'
    )


class ETFMarketCurrentTestCase(unittest.TestCase):

    def setUp(self):
        self.ths = ETFMarketThs()

    def _patch_text(self, mapping):
        def _fake_get_text(api_url, code):
            for key, value in mapping.items():
                if key in api_url:
                    return value
            raise AssertionError(f'unexpected url: {api_url}')

        return patch.object(self.ths, '_get_text', side_effect=_fake_get_text)

    def test_daily_change_from_realhead_pre_close(self):
        mapping = {
            'today.js': _today_js('510300', '4.032'),
            'realhead': _realhead_js('510300', '4.065'),
        }
        with self._patch_text(mapping):
            df = self.ths.get_market_etf_current_ths(fund_code='510300')
        self.assertEqual(1, len(df))
        self.assertEqual('510300', df.iloc[0]['fund_code'])
        self.assertAlmostEqual(-0.033, float(df.iloc[0]['change']), places=3)
        self.assertAlmostEqual(-0.812, float(df.iloc[0]['change_pct']), places=3)

    def test_daily_change_other_etf_codes(self):
        cases = [
            ('512880', '0.959', '0.963', -0.004, -0.415),
            ('159841', '0.870', '0.873', -0.003, -0.344),
            ('513800', '1.767', '1.763', 0.004, 0.227),
        ]
        for fund_code, price, pre_close, change, change_pct in cases:
            mapping = {
                'today.js': _today_js(fund_code, price),
                'realhead': _realhead_js(fund_code, pre_close),
            }
            with self._patch_text(mapping):
                df = self.ths.get_market_etf_current_ths(fund_code=fund_code)
            self.assertAlmostEqual(change, float(df.iloc[0]['change']), places=3, msg=fund_code)
            self.assertAlmostEqual(change_pct, float(df.iloc[0]['change_pct']), places=3, msg=fund_code)

    def test_rounding_change_and_change_pct(self):
        mapping = {
            'today.js': _today_js('511010', '140.7994'),
            'realhead': _realhead_js('511010', '140.8144'),
        }
        with self._patch_text(mapping):
            df = self.ths.get_market_etf_current_ths(fund_code='511010')
        self.assertAlmostEqual(-0.015, float(df.iloc[0]['change']), places=3)
        self.assertAlmostEqual(-0.011, float(df.iloc[0]['change_pct']), places=3)

    def test_fallback_to_kline_when_quote_pre_close_missing(self):
        mapping = {
            'today.js': _today_js('510300', '4.032'),
            'realhead': _realhead_js('510300', None),
            'last5.js': _last5_js('510300', [
                '20261218,4.078,4.098,4.051,4.078,1,1',
                '20261221,4.074,4.090,4.063,4.065,1,1',
            ]),
        }
        with self._patch_text(mapping):
            df = self.ths.get_market_etf_current_ths(fund_code='510300')
        self.assertAlmostEqual(-0.033, float(df.iloc[0]['change']), places=3)
        self.assertAlmostEqual(-0.812, float(df.iloc[0]['change_pct']), places=3)

    def test_premarket_realhead_date_mismatch_falls_back_to_kline(self):
        # 盘前 realhead 已切到新交易日，today.js 仍是上一交易日 K 线，不能直接用 realhead 昨收
        mapping = {
            'today.js': _today_js('510300', '4.032', trade_date='20261224'),
            'realhead': _realhead_js('510300', '4.032', update_time='2026-12-25 08:00'),
            'last5.js': _last5_js('510300', [
                '20261222,4.060,4.072,4.027,4.032,1,1',
                '20261223,4.028,4.041,3.993,4.065,1,1',
            ]),
        }
        with self._patch_text(mapping):
            df = self.ths.get_market_etf_current_ths(fund_code='510300')
        self.assertAlmostEqual(-0.033, float(df.iloc[0]['change']), places=3)
        self.assertAlmostEqual(-0.812, float(df.iloc[0]['change_pct']), places=3)

    def test_realhead_same_date_is_used(self):
        mapping = {
            'today.js': _today_js('510300', '4.032', trade_date='20261224'),
            'realhead': _realhead_js('510300', '4.065', update_time='2026-12-24 15:30'),
        }
        with self._patch_text(mapping):
            df = self.ths.get_market_etf_current_ths(fund_code='510300')
        self.assertAlmostEqual(-0.033, float(df.iloc[0]['change']), places=3)

    def test_missing_pre_close_keeps_none(self):
        mapping = {
            'today.js': _today_js('510300', '4.032'),
            'realhead': _realhead_js('510300', ''),
            'last5.js': _last5_js('510300', [
                '20261222,4.060,4.072,4.027,4.032,1,1',
            ]),
        }
        with self._patch_text(mapping):
            df = self.ths.get_market_etf_current_ths(fund_code='510300')
        self.assertIsNone(df.iloc[0]['change'])
        self.assertIsNone(df.iloc[0]['change_pct'])

    def test_zero_pre_close_keeps_none(self):
        mapping = {
            'today.js': _today_js('510300', '4.032'),
            'realhead': _realhead_js('510300', '0'),
            'last5.js': _last5_js('510300', [
                '20261221,4.074,4.090,4.063,0,1,1',
            ]),
        }
        with self._patch_text(mapping):
            df = self.ths.get_market_etf_current_ths(fund_code='510300')
        self.assertIsNone(df.iloc[0]['change'])
        self.assertIsNone(df.iloc[0]['change_pct'])

    def test_weekly_uses_previous_week_close(self):
        mapping = {
            'today.js': _today_js('510300', '4.032', k_suffix='11'),
            'last5.js': _last5_js('510300', [
                '20261211,4.063,4.135,4.025,4.067,1,1',
                '20261218,4.070,4.100,4.038,4.078,1,1',
                '20261221,4.074,4.090,4.063,4.065,1,1',
            ], k_suffix='11'),
        }
        with self._patch_text(mapping):
            df = self.ths.get_market_etf_current_ths(fund_code='510300', k_type=2)
        self.assertAlmostEqual(-0.046, float(df.iloc[0]['change']), places=3)
        self.assertAlmostEqual(-1.128, float(df.iloc[0]['change_pct']), places=3)

    def test_monthly_uses_previous_month_close(self):
        mapping = {
            'today.js': _today_js('510300', '4.032', k_suffix='21'),
            'last5.js': _last5_js('510300', [
                '20261130,4.084,4.216,3.952,4.183,1,1',
                '20261221,4.154,4.175,4.025,4.065,1,1',
            ], k_suffix='21'),
        }
        with self._patch_text(mapping):
            df = self.ths.get_market_etf_current_ths(fund_code='510300', k_type=3)
        self.assertAlmostEqual(-0.151, float(df.iloc[0]['change']), places=3)
        self.assertAlmostEqual(-3.610, float(df.iloc[0]['change_pct']), places=3)

    def test_non_trading_day_uses_last_bar_before_trade_date(self):
        mapping = {
            'today.js': _today_js('512880', '0.959', trade_date='20261221'),
            'realhead': _realhead_js('512880', ''),
            'last5.js': _last5_js('512880', [
                '20261218,0.961,0.962,0.952,0.956,1,1',
                '20261221,0.955,0.966,0.954,0.963,1,1',
            ]),
        }
        with self._patch_text(mapping):
            df = self.ths.get_market_etf_current_ths(fund_code='512880')
        self.assertAlmostEqual(0.003, float(df.iloc[0]['change']), places=3)
        self.assertAlmostEqual(0.314, float(df.iloc[0]['change_pct']), places=3)

    def test_ip_limit_on_today_js_still_returns_exception(self):
        with patch.object(self.ths, '_get_text', return_value=THS_IP_LIMIT_RES):
            result = self.ths.get_market_etf_current_ths(fund_code='510300')
        self.assertIsInstance(result, Exception)
        self.assertEqual(THS_IP_LIMIT_MSG, str(result))

    def test_ip_limit_on_fallback_aborts_chain(self):
        # realhead 触发限流后应立即中止，不能再请求 last5.js
        mapping = {
            'today.js': _today_js('510300', '4.032'),
            'realhead': THS_IP_LIMIT_RES,
        }
        with self._patch_text(mapping):
            result = self.ths.get_market_etf_current_ths(fund_code='510300')
        self.assertIsInstance(result, Exception)
        self.assertEqual(THS_IP_LIMIT_MSG, str(result))

    def test_columns_unchanged(self):
        mapping = {
            'today.js': _today_js('510300', '4.032'),
            'realhead': _realhead_js('510300', '4.065'),
        }
        with self._patch_text(mapping):
            df = self.ths.get_market_etf_current_ths(fund_code='510300')
        self.assertEqual(
            ['fund_code', 'trade_time', 'trade_date', 'open', 'high', 'low', 'price', 'volume',
             'amount', 'change', 'change_pct'],
            list(df.columns)
        )


if __name__ == '__main__':
    unittest.main()
