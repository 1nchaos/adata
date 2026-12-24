# -*- coding: utf-8 -*-
"""
@desc: readme
@author: 1nchaos
@time: 2023/3/29
@log: change log
"""
import pandas as pd

from adata.common.utils.code_utils import get_exchange_by_stock_code


def is_beijing_stock_code(stock_code):
    """判断股票代码是否属于北交所（含 43/81/83/87/92 等未收录前缀的兜底）。"""
    code = str(stock_code).strip()
    try:
        return get_exchange_by_stock_code(code) == 'BJ'
    except KeyError:
        return code.startswith(('43', '81', '83', '87', '92'))


def convert_market_current_units(result_df, convert_beijing=False):
    """
    将最新行情的成交量、成交额转为数值并统一单位。

    pandas 3 会把文本列推断为 StringDtype，不能通过 .loc 向文本列写入数值，
    因此这里先把列转为数值列再回写。
    沪深行情单位为手、万元；新浪北交所行情已是股、元，腾讯北交所仍为手、万元。
    """
    if result_df is None or result_df.empty:
        return result_df

    volume = pd.to_numeric(result_df['volume'], errors='coerce')
    amount = pd.to_numeric(result_df['amount'], errors='coerce').astype(float)
    if convert_beijing:
        scale_mask = pd.Series(True, index=result_df.index)
    else:
        scale_mask = ~result_df['stock_code'].map(is_beijing_stock_code).astype(bool)

    volume = volume.astype(float)
    volume.loc[scale_mask] = volume.loc[scale_mask] * 100
    amount.loc[scale_mask] = amount.loc[scale_mask] * 10000

    if volume.notna().all():
        result_df['volume'] = volume.round().astype('int64')
    else:
        result_df['volume'] = volume
    result_df['amount'] = amount
    return result_df


class StockMarketTemplate(object):
    """
    股票行情
    """
    _MARKET_COLUMNS = ['trade_time', 'open', 'close', 'volume', 'high', 'low', 'amount', 'change', 'change_pct',
                       'turnover_ratio', 'pre_close']
    _MARKET_MIN_COLUMNS = ['stock_code', 'trade_time', 'price', 'change', 'change_pct', 'volume', 'avg_price', 'amount']
    _MARKET_CURRENT_COLUMNS = ['stock_code', 'short_name', 'price', 'change', 'change_pct', 'volume', 'amount']
    _MARKET_FIVE_COLUMNS = ['stock_code', 'short_name', 's5', 'sv5', 's4', 'sv4', 's3', 'sv3', 's2', 'sv2', 's1', 'sv1',
                            'b1', 'bv1', 'b2', 'bv2', 'b3', 'bv3', 'b4', 'bv4', 'b5', 'bv5']
    _MARKET_BAR_COLUMNS = ['stock_code', 'trade_time', 'price', 'volume', 'bs_type']

    @staticmethod
    def _empty_df(columns=None):
        """
        构造带列名的空 DataFrame，统一各数据源的兜底返回
        :param columns: 列名列表
        :return: 空 DataFrame
        """
        return pd.DataFrame(data=[], columns=columns or [])

    @staticmethod
    def _is_res_ok(res):
        """
        判断数据源响应是否可用：有响应体且状态码为 200
        :param res: requests 响应对象
        :return: bool
        """
        return res is not None and res.status_code == 200 and len(res.text) > 0

    @staticmethod
    def _build_list_url(base_url, code_list, prefix='s_'):
        """
        拼接批量行情请求地址，格式：{base_url}{prefix}{exchange}{code},...
        :param base_url: 数据源地址前缀
        :param code_list: 股票代码列表
        :param prefix: 代码前缀，如新浪、腾讯最新行情需带 s_，五档行情不需要
        :return: 完整 url
        """
        return base_url + ''.join(
            f'{prefix}{get_exchange_by_stock_code(code).lower()}{code},' for code in code_list or [])

    def get_market(self, stock_code: str = '000001', start_date='1990-01-01', end_date=None, k_type=1,
                   adjust_type: int = 1):
        """
        获取单个股票的行情
        :param stock_code: 股票代码
        :param start_date: 开始时间
        :param end_date: 结束日期
        :param k_type: k线类型：1.日；2.周；3.月 默认：1 日k
        :param adjust_type: k线复权类型：0.不复权；1.前复权；2.后复权 默认：1 前复权 （目前：只有前复权,作为股票交易已经可用）
        :return: k线行情数据
        _MARKET_COLUMNS
        """
        pass

    def get_market_min(self, stock_code: str = '000001'):
        """
        获取单个股票的今日分时行情
        :param stock_code: 股票代码
        :return: 当日分钟行情数据
        _MARKET_MIN_COLUMNS
        """
        pass

    def list_market_current(self, code_list=None):
        """
        获取多个股票最新行情信息
        :param code_list: 股票代码
        :return: 当前最新的行情价格信息
        _MARKET_CURRENT_COLUMNS
        """
        pass

    def get_market_five(self, stock_code: str = '000001'):
        """
        获取单个股票的5档行情
        :param stock_code: 股票代码
        :return: 最新的五档行情
        """
        pass

    def list_market_five(self, code_list=None):
        """
         https://web.sqt.gtimg.cn/q=sh601666,sh600691
        :param code_list: 股票代码列表
        :return:
        """
        pass

    def get_market_bar(self, stock_code: str = '000001'):
        """
        获取单个股票的分时成交
        :param stock_code: 股票代码
        :return: 最新当天的分时成交
        """
        pass
