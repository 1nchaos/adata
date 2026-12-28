# -*- coding: utf-8 -*-
"""同花顺概念当前行情涨跌额/涨跌幅单元测试。"""
import unittest
from unittest.mock import patch

from adata.common.exception.exception_msg import THS_IP_LIMIT_MSG, THS_IP_LIMIT_RES
from adata.stock.market.concepth_market.concept_market_ths import ConceptMarketThs


def _today_js(index_code, price, trade_date='20261228', k_suffix='01', dt='1500'):
    return (
        f'quotebridge_v6_line_48_{index_code}_{k_suffix}_today({{"48_{index_code}":{{'
        f'"1":"{trade_date}","7":"{price}","8":"{price}","9":"{price}","11":"{price}",'
        f'"13":1000,"19":"1000.000","74":"","1968584":"","66":"","open":0,"dt":"{dt}",'
        f'"name":"概念","marketType":""}}}})'
    )


def _realhead_js(index_code, pre_close, update_time=None):
    pre_text = '' if pre_close is None else str(pre_close)
    fields = [f'"5":"{index_code}"', f'"6":"{pre_text}"', '"10":"1.000"']
    if update_time:
        fields.append(f'"updateTime":"{update_time}"')
    return (
        f'quotebridge_v6_realhead_48_{index_code}_last({{"items":{{'
        f'{",".join(fields)}}}}})'
    )


def _last5_js(index_code, bars, k_suffix='01'):
    data = ';'.join(bars)
    return (
        f'quotebridge_v6_line_48_{index_code}_{k_suffix}_last5({{'
        f'"today":"20261228","data":"{data}"}})'
    )


class ConceptMarketCurrentTestCase(unittest.TestCase):

    def setUp(self):
        self.ths = ConceptMarketThs()

    def _patch_text(self, mapping):
        def _fake_get_text(api_url, code):
            for key, value in mapping.items():
                if key in api_url:
                    return value
            raise AssertionError(f'unexpected url: {api_url}')

        return patch.object(self.ths, '_get_text', side_effect=_fake_get_text)

    def test_daily_change_from_realhead_pre_close(self):
        mapping = {
            'today.js': _today_js('886011', '770.071'),
            'realhead': _realhead_js('886011', '765.941', update_time='2026-12-28 15:00'),
        }
        with self._patch_text(mapping):
            df = self.ths.get_market_concept_current_ths(index_code='886011')
        self.assertEqual(1, len(df))
        self.assertEqual('886011', df.iloc[0]['index_code'])
        self.assertAlmostEqual(4.13, float(df.iloc[0]['change']), places=2)
        self.assertAlmostEqual(0.54, float(df.iloc[0]['change_pct']), places=2)

    def test_daily_change_other_concept_codes(self):
        cases = [
            ('885431', '3662.747', '3684.912', -22.16, -0.60),
            ('886041', '998.337', '1006.150', -7.81, -0.78),
        ]
        for index_code, price, pre_close, change, change_pct in cases:
            mapping = {
                'today.js': _today_js(index_code, price),
                'realhead': _realhead_js(index_code, pre_close),
            }
            with self._patch_text(mapping):
                df = self.ths.get_market_concept_current_ths(index_code=index_code)
            self.assertAlmostEqual(change, float(df.iloc[0]['change']), places=2, msg=index_code)
            self.assertAlmostEqual(change_pct, float(df.iloc[0]['change_pct']), places=2, msg=index_code)

    def test_fallback_to_kline_when_realhead_pre_close_missing(self):
        mapping = {
            'today.js': _today_js('886011', '770.071'),
            'realhead': _realhead_js('886011', None),
            'last5.js': _last5_js('886011', [
                '20261224,787.885,794.465,783.055,789.050,1,1',
                '20261225,787.080,788.126,765.932,765.941,1,1',
                '20261228,761.288,778.580,760.780,770.071,1,1',
            ]),
        }
        with self._patch_text(mapping):
            df = self.ths.get_market_concept_current_ths(index_code='886011')
        self.assertAlmostEqual(4.13, float(df.iloc[0]['change']), places=2)
        self.assertAlmostEqual(0.54, float(df.iloc[0]['change_pct']), places=2)

    def test_realhead_request_failure_falls_back_to_kline(self):
        def _fake_get_text(api_url, code):
            if 'today.js' in api_url:
                return _today_js('886011', '770.071')
            if 'realhead' in api_url:
                raise ConnectionError('boom')
            if 'last5.js' in api_url:
                return _last5_js('886011', [
                    '20261225,787.080,788.126,765.932,765.941,1,1',
                    '20261228,761.288,778.580,760.780,770.071,1,1',
                ])
            raise AssertionError(f'unexpected url: {api_url}')

        with patch.object(self.ths, '_get_text', side_effect=_fake_get_text):
            df = self.ths.get_market_concept_current_ths(index_code='886011')
        self.assertAlmostEqual(4.13, float(df.iloc[0]['change']), places=2)
        self.assertAlmostEqual(0.54, float(df.iloc[0]['change_pct']), places=2)

    def test_premarket_realhead_date_mismatch_falls_back_to_kline(self):
        # 盘前 realhead 已切到新交易日，today.js 仍是上一交易日 K 线，不能直接用 realhead 昨收
        mapping = {
            'today.js': _today_js('886011', '765.941', trade_date='20261225'),
            'realhead': _realhead_js('886011', '765.941', update_time='2026-12-28 08:00'),
            'last5.js': _last5_js('886011', [
                '20261224,787.885,794.465,783.055,789.050,1,1',
                '20261225,787.080,788.126,765.932,765.941,1,1',
            ]),
        }
        with self._patch_text(mapping):
            df = self.ths.get_market_concept_current_ths(index_code='886011')
        self.assertAlmostEqual(-23.11, float(df.iloc[0]['change']), places=2)
        self.assertAlmostEqual(-2.93, float(df.iloc[0]['change_pct']), places=2)

    def test_missing_pre_close_keeps_none(self):
        mapping = {
            'today.js': _today_js('886011', '770.071'),
            'realhead': _realhead_js('886011', ''),
            'last5.js': _last5_js('886011', [
                '20261228,761.288,778.580,760.780,770.071,1,1',
            ]),
        }
        with self._patch_text(mapping):
            df = self.ths.get_market_concept_current_ths(index_code='886011')
        self.assertIsNone(df.iloc[0]['change'])
        self.assertIsNone(df.iloc[0]['change_pct'])

    def test_zero_pre_close_keeps_none(self):
        mapping = {
            'today.js': _today_js('886011', '770.071'),
            'realhead': _realhead_js('886011', '0'),
            'last5.js': _last5_js('886011', [
                '20261225,787.080,788.126,765.932,0,1,1',
            ]),
        }
        with self._patch_text(mapping):
            df = self.ths.get_market_concept_current_ths(index_code='886011')
        self.assertIsNone(df.iloc[0]['change'])
        self.assertIsNone(df.iloc[0]['change_pct'])

    def test_weekly_uses_previous_week_close(self):
        # 2026-12-28 为周一，本周起始日为 20261228，上一周收盘为 765.941
        mapping = {
            'today.js': _today_js('886011', '770.071', k_suffix='11'),
            'last5.js': _last5_js('886011', [
                '20261218,821.144,833.952,804.217,810.780,1,1',
                '20261225,807.566,823.410,765.932,765.941,1,1',
                '20261228,761.288,778.580,760.780,770.071,1,1',
            ], k_suffix='11'),
        }
        with self._patch_text(mapping):
            df = self.ths.get_market_concept_current_ths(index_code='886011', k_type=2)
        self.assertAlmostEqual(4.13, float(df.iloc[0]['change']), places=2)
        self.assertAlmostEqual(0.54, float(df.iloc[0]['change_pct']), places=2)

    def test_monthly_uses_previous_month_close(self):
        mapping = {
            'today.js': _today_js('886011', '770.071', k_suffix='21'),
            'last5.js': _last5_js('886011', [
                '20261030,964.975,979.084,850.654,850.650,1,1',
                '20261130,855.186,919.568,742.560,820.310,1,1',
                '20261228,816.901,841.301,760.780,770.071,1,1',
            ], k_suffix='21'),
        }
        with self._patch_text(mapping):
            df = self.ths.get_market_concept_current_ths(index_code='886011', k_type=3)
        self.assertAlmostEqual(-50.24, float(df.iloc[0]['change']), places=2)
        self.assertAlmostEqual(-6.12, float(df.iloc[0]['change_pct']), places=2)

    def test_ip_limit_on_today_js_still_returns_exception(self):
        with patch.object(self.ths, '_get_text', return_value=THS_IP_LIMIT_RES):
            result = self.ths.get_market_concept_current_ths(index_code='886011')
        self.assertIsInstance(result, Exception)
        self.assertEqual(THS_IP_LIMIT_MSG, str(result))

    def test_ip_limit_on_fallback_aborts_chain(self):
        # realhead 触发限流后应立即中止，不能再请求 last5.js
        mapping = {
            'today.js': _today_js('886011', '770.071'),
            'realhead': THS_IP_LIMIT_RES,
        }
        with self._patch_text(mapping):
            result = self.ths.get_market_concept_current_ths(index_code='886011')
        self.assertIsInstance(result, Exception)
        self.assertEqual(THS_IP_LIMIT_MSG, str(result))

    def test_columns_unchanged(self):
        mapping = {
            'today.js': _today_js('886011', '770.071'),
            'realhead': _realhead_js('886011', '765.941'),
        }
        with self._patch_text(mapping):
            df = self.ths.get_market_concept_current_ths(index_code='886011')
        self.assertEqual(
            ['index_code', 'trade_time', 'trade_date', 'open', 'high', 'low', 'price', 'volume',
             'amount', 'change', 'change_pct'],
            list(df.columns)
        )


if __name__ == '__main__':
    unittest.main()
