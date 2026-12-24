# -*- coding: utf-8 -*-
"""
@desc: 腾讯股票行情中心
https://stockapp.finance.qq.com/mstats/#

@author: 1nchaos
@time: 2023/6/19
@log: change log
"""
import ast

import pandas as pd

from adata._logger import get_logger
from adata.common.exception.handler import handler_null

from adata.common import requests
from adata.common.utils.code_utils import get_exchange_by_stock_code
from adata.stock.market.stock_market.stock_market_template import (
    StockMarketTemplate, convert_market_current_units)

logger = get_logger(__name__)


class StockMarketQQ(StockMarketTemplate):
    """
    腾讯股票行情
    """

    def __init__(self) -> None:
        super().__init__()

    @handler_null
    def list_market_current(self, code_list=None):
        """
        获取多个股票最新行情信息
        https://qt.gtimg.cn/r=0.5979076524724433&q=s_sh600011,s_r_hk00902,s_sh600012,s_r_hk00995,s_sh600016,whHKDCNY
        :param code_list: 股票代码
        :return: 当前最新的行情价格信息
        """
        api_url = self._build_list_url("https://qt.gtimg.cn/r=0.5979076524724433&q=", code_list)

        # 1.请求接口
        res = requests.request('get', api_url, headers={})

        # 2. 判断结果是否正确
        if not self._is_res_ok(res):
            return self._empty_df(self._MARKET_CURRENT_COLUMNS)
        # 3.解析数据

        # 正常解析数据 v_s_sz000936="51~华西股份~000936~12.60~1.15~10.04~69137~8711~~111.64~GP-A~";
        # 字段数至少为 8 即可取出简称到成交额；沪深末尾可能多一个空字段。
        data_list = res.text.split(';')
        data = []
        for data_str in data_list:
            if len(data_str) < 8:
                continue
            fields = data_str.split('~')
            stock_code = str(fields[2]).strip() if len(fields) > 2 else ''
            # 股票代码必须是 6 位数字，过滤无效代码返回的占位内容
            if len(fields) >= 8 and len(stock_code) == 6 and stock_code.isdigit():
                data.append(fields[1:8])

        # 4. 封装数据
        data_columns = ['short_name', 'stock_code', 'price', 'change', 'change_pct', 'volume', 'amount']
        result_df = pd.DataFrame(data=data, columns=data_columns)
        # 腾讯简要行情成交量单位为手、成交额单位为万元，北交所同样需要换算。
        result_df = convert_market_current_units(result_df, convert_beijing=True)
        return result_df[self._MARKET_CURRENT_COLUMNS]

    @handler_null
    def get_market_five(self, stock_code: str = '000001'):
        """
         https://web.sqt.gtimg.cn/q=sh601666,sh600691
        :param stock_code: 股票代码
        :return:
        """
        return self.list_market_five([stock_code])

    @handler_null
    def list_market_five(self, code_list=None):
        """
         https://web.sqt.gtimg.cn/q=sh601666,sh600691
        :param code_list: 股票代码列表
        :return:
        """
        if code_list is None or len(code_list) == 0:
            return self._empty_df(self._MARKET_FIVE_COLUMNS)
        api_url = self._build_list_url("https://web.sqt.gtimg.cn/q=", code_list, prefix='')

        # 1.请求接口
        res = requests.request('get', api_url, headers={})

        # 2. 判断结果是否正确
        if not self._is_res_ok(res):
            return self._empty_df(self._MARKET_FIVE_COLUMNS)
        # 3.解析数据

        # 正常解析数据 _sh601666="1~平煤股份~601666~10.13~9.82~9.82~545608~302942~242666~10.12~1000~10.11~471~10.10~2083~10.09
        # ~989~10.08~632~10.13~2544~10.14~2794~10.15~3149~10.16~2103~10.17~1430~~20230913155915~0.31~3.16~10.23~9.82
        # ~10.13/545608/551678149~545608~55168~2.37~5.10~~10.23~9.82~4.18~233.15~234.39~1.08~10.80~8.84~1.05~-6845~10
        # .11~5.25~4.09~~~1.16~55167.8149~0.0000~0~
        # ~GP-A~1.91~1.81~8.59~19.02~6.34~13.52~7.21~19.60~31.56~34.53~2301581075~2313866675~-39.81~-4.70~2301581075
        # ~~~-22.43~0.10~~CNY~0~___D__F__N";
        data_list = res.text.split(';')
        data = []
        for data_str in data_list:
            if len(data_str) < 8:
                continue
            code = data_str.split('~')

            if len(code) >= 85:
                row = code[2:3]
                row.append(code[1])
                row.extend(code[27:29])
                row.extend(code[25:27])
                row.extend(code[23:25])
                row.extend(code[21:23])
                row.extend(code[19:21])
                row.extend(code[9:19])
                data.append(row)

        # 4. 封装数据
        result_df = pd.DataFrame(data=data, columns=self._MARKET_FIVE_COLUMNS)
        columns_to_multiply = ['sv5', 'sv4', 'sv3', 'sv2', 'sv1', 'bv1', 'bv2', 'bv3', 'bv4', 'bv5']
        result_df[columns_to_multiply] = result_df[columns_to_multiply].astype(int) * 100
        return result_df

    @handler_null
    def get_market_bar(self, stock_code: str = '000001'):
        """
        https://gu.qq.com/sh601857/gp/detail
        :param stock_code: 股票代码
        :return:
        """
        # 1. 参数处理
        code = get_exchange_by_stock_code(stock_code).lower()+stock_code
        res_df = pd.DataFrame()

        # 2. 请求接口
        for page in range(0, 10000):
            url = "http://stock.gtimg.cn/data/index.php"
            params = {
                "appn": "detail",
                "action": "data",
                "c": code,
                "p": page,
            }
            try:
                text = requests.request(method='get', url=url, params=params).text
                df = self.__parse_bar_text(text)
                if df.empty:
                    break
            except (ValueError, SyntaxError, IndexError, AttributeError):
                # 翻页到无数据时接口返回非预期内容，正常结束；开启 adata 日志后可追溯
                logger.debug("腾讯分时成交第 %s 页解析结束", page, exc_info=True)
                break
            res_df = pd.concat([res_df, df], ignore_index=True)
        if res_df.empty:
            return self._empty_df(self._MARKET_BAR_COLUMNS)

        # 3. 数据etl
        # big_df = res_df.iloc[:, 1:].copy()
        res_df.reset_index(drop=True, inplace=True)
        res_df.columns = ['no', "trade_time", "price", "1", "volume", "2", "bs_type"]

        res_df["stock_code"] = stock_code
        res_df = res_df.astype({"trade_time": str, "price": float, "volume": int, "bs_type": str, })
        return res_df[self._MARKET_BAR_COLUMNS]

    @staticmethod
    def __parse_bar_text(text):
        """
        解析腾讯分时成交接口返回内容
        返回体为 JS 字面量数组，先截取配平的数组片段，再用 ast.literal_eval 解析，
        避免远端内容被当作代码执行
        """
        start = text.find("[")
        if start < 0:
            raise ValueError("返回内容中未找到数组结构")
        depth = 0
        end = -1
        for idx in range(start, len(text)):
            if text[idx] == "[":
                depth += 1
            elif text[idx] == "]":
                depth -= 1
                if depth == 0:
                    end = idx + 1
                    break
        if end < 0:
            raise ValueError("返回内容中的数组结构不完整")
        payload = ast.literal_eval(text[start:end])
        if not isinstance(payload, (list, tuple)) or len(payload) < 2 or not isinstance(payload[1], str):
            raise ValueError("返回内容结构与预期不符")
        return pd.DataFrame(payload[1].split("|")).iloc[:, 0].str.split("/", expand=True)


if __name__ == '__main__':
    print(StockMarketQQ().list_market_current(code_list=['000001', '600001', '000795', '920445']))
    print(StockMarketQQ().get_market_five(stock_code='000001'))
    print(StockMarketQQ().get_market_bar(stock_code='000001'))
    print(StockMarketQQ().list_market_five(code_list=['000001', '872925', '920445']))
    # 退出
    exit()
