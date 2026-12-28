# -*- coding: utf-8 -*-
"""
@summary: 股票概念 行情
同花顺概念更及时和完整，所以目前暂只基于同花顺的股票概念抓取,网页数据中心和手机概念板块
http://d.10jqka.com.cn/v6/line/48_885772/01/last1800.js
http://search.10jqka.com.cn/gateway/urp/v7/landing/getDataList?query=%E6%89%80%E6%9C%89%E6%A6%82%E5%BF%B5&condition=%5B%7B%22indexName%22%3A%22%E6%8C%87%E6%95%B0%40%E5%90%8C%E8%8A%B1%E9%A1%BA%E6%A6%82%E5%BF%B5%E6%8C%87%E6%95%B0%22%2C%22indexProperties%22%3A%5B%5D%2C%22source%22%3A%22new_parser%22%2C%22type%22%3A%22index%22%2C%22indexPropertiesMap%22%3A%7B%7D%2C%22reportType%22%3A%22null%22%2C%22chunkedResult%22%3A%22%E6%89%80%E6%9C%89%E6%A6%82%E5%BF%B5%22%2C%22valueType%22%3A%22_%E6%8C%87%E6%95%B0%E7%B1%BB%E5%9E%8B%22%2C%22domain%22%3A%22abs_a%E6%8C%87%E9%A2%86%E5%9F%9F%22%2C%22uiText%22%3A%22%E5%90%8C%E8%8A%B1%E9%A1%BA%E6%A6%82%E5%BF%B5%E6%8C%87%E6%95%B0%22%2C%22sonSize%22%3A0%2C%22queryText%22%3A%22%E5%90%8C%E8%8A%B1%E9%A1%BA%E6%A6%82%E5%BF%B5%E6%8C%87%E6%95%B0%22%2C%22relatedSize%22%3A0%7D%5D&urp_sort_index=%E6%8C%87%E6%95%B0%E4%BB%A3%E7%A0%81&source=Ths_iwencai_Xuangu&perpage=500&page=1&urp_sort_way=desc&codelist=&page_id=&logid=35df00ee5ae706d0dfcd0dbfdb846e0c&ret=json_all&sessionid=35df00ee5ae706d0dfcd0dbfdb846e0c&iwc_token=0ac9667016801698001765831&user_id=Ths_iwencai_Xuangu_7fahywzhbkrh4lwwkwfw936njqbjzsly&uuids%5B0%5D=23119&query_type=zhishu&comp_id=6367801&business_cat=soniu&uuid=23119
885772 表示同花顺的概念指数的代码
@author: 1nchaos
@date: 2023/3/30 16:17
"""
import json

import numpy as np
import pandas as pd

from adata._logger import get_logger
from adata.common.base.base_ths import BaseThs
from adata.common.exception.exception_msg import *
from adata.stock.market.concepth_market.concept_market_template import ConceptMarketTemplate

logger = get_logger(__name__)


class _ThsIpLimitError(Exception):
    """同花顺接口触发 IP 限流，需要立即中止后续兜底请求。"""


class ConceptMarketThs(BaseThs, ConceptMarketTemplate):
    """
    股票概念 行情
    """

    def get_market_concept_ths(self, index_code: str = '886013', k_type: int = 1, adjust_type: int = 1):
        """
        获取同花顺的概念的行情
        web: http://q.10jqka.com.cn/gn/
        pc: http://d.10jqka.com.cn/v4/line/bk_885772/21/last.js
        app: http://d.10jqka.com.cn/v6/line/48_886013/01/last1800.js
        00 日k不复权；01日k前复权；02日k后复权；11周k前复权；21月k前复权
        :param index_code: 同花顺概念指数代码
        :param k_type: k线类型：1.日；2.周；3.月 默认：1 日k
        :param adjust_type: k线复权类型：0.不复权；1.前复权；2.后复权 默认：1 前复权
        :return: k线行情数据 [日期，开，高，低，收,成交量，成交额]
        ;20230419,958.901,981.118,958.449,961.107,521143220,20442229000.000
        成交量：股 820953530  821万手
        成交额：元 16959251000.000 169.6亿
        """
        # 0.参数校验
        if not index_code.startswith('8'):
            raise RuntimeError('index_code错误，是8开头的指数代码,')
        # 1.接口 url
        api_url = f"http://d.10jqka.com.cn/v6/line/48_{index_code}/{k_type - 1}{adjust_type}/last1800.js"
        # 同花顺可能ip限制，降低请求次数
        text = self._get_text(api_url, index_code)
        if THS_IP_LIMIT_RES in text:
            return Exception(THS_IP_LIMIT_MSG)
        result_text = text[text.index('{'):-1]
        data_list = json.loads(result_text)['data'].split(';')
        data = []
        for d in data_list:
            data.append(str(d).split(',')[0:7])
        result_df = pd.DataFrame(data=data, columns=['trade_date', 'open', 'high', 'low', 'close', 'volume', 'amount'])
        result_df['index_code'] = index_code
        result_df['trade_time'] = pd.to_datetime(result_df['trade_date']).dt.strftime('%Y-%m-%d %H:%M:%S')
        result_df['trade_date'] = pd.to_datetime(result_df['trade_date'], format='%Y%m%d').dt.strftime('%Y-%m-%d')
        result_df['close'] = result_df['close'].astype(float)
        result_df['change'] = result_df['close'] - result_df['close'].shift(1)
        result_df['change_pct'] = result_df['change'] / result_df['close'].shift(1) * 100

        # 3. 清洗数据
        result_df = result_df.round(2)
        result_df['close'] = result_df['close'].apply(lambda x: format(x, '.2f'))
        result_df = result_df.replace('--', None)
        result_df = result_df.replace('', None)
        result_df = result_df.replace(np.nan, None)
        # 同花顺偶尔在末尾追加一条未开市/无效占位数据（开高低、成交额均为空且成交量为 0），直接过滤
        invalid_mask = result_df[['open', 'high', 'low', 'amount']].isna().all(axis=1) & \
            (pd.to_numeric(result_df['volume'], errors='coerce').fillna(0) == 0)
        if invalid_mask.any():
            result_df = result_df[~invalid_mask].reset_index(drop=True)
        return result_df[self._MARKET_COLUMNS]

    def get_market_concept_min_ths(self, index_code='886041'):
        """
        获取概念行情当日分时
        web： http://d.10jqka.com.cn/v6/time/48_886013/last.js
        0930,958.901,74456973,36.807,2022925;  "pre": "960.374",
        :param index_code: 概念指数代码
        :return 时间，现价，成交额（元），均价，成交量（股） 涨跌额，涨跌幅
        'index_code', 'trade_time', 'price', 'change', 'change_pct', 'volume', 'pre_close', 'amount'
        """
        # 0.参数校验
        if not index_code.startswith('8'):
            raise RuntimeError('index_code错误，是8开头的指数代码,')
        # 1.接口 url
        api_url = f"http://d.10jqka.com.cn/v6/time/48_{index_code}/last.js"
        text = self._get_text(api_url, index_code)
        if THS_IP_LIMIT_RES in text:
            return Exception(THS_IP_LIMIT_MSG)
        # 2. 解析数据
        result_json = json.loads(text[text.index('{'):-1])[f"48_{index_code}"]
        pre_price = result_json['pre']
        trade_date = result_json['date']
        data_list = result_json['data'].split(';')
        data = []
        for d in data_list:
            data.append(str(d).split(','))
        # 3. 封装数据
        result_df = pd.DataFrame(data=data, columns=['trade_time', 'price', 'amount', 'xx', 'volume'])
        result_df['index_code'] = index_code
        result_df['trade_time'] = trade_date + result_df['trade_time']
        result_df['trade_date'] = pd.to_datetime(trade_date, format='%Y%m%d').strftime('%Y-%m-%d')
        result_df['trade_time'] = pd.to_datetime(result_df['trade_time'], format='%Y%m%d%H%M').dt.strftime(
            '%Y-%m-%d %H:%M:%S')
        result_df['price'] = result_df['price']
        result_df['avg_price'] = None
        result_df['change'] = result_df['price'].astype(float) - float(pre_price)
        result_df['change_pct'] = result_df['change'] / float(pre_price) * 100
        result_df.replace('--', None, inplace=True)
        result_df.replace('', None, inplace=True)
        result_df.replace(np.nan, None, inplace=True)
        return result_df[self._MARKET_CONCEPT_MIN_COLUMNS]

    @staticmethod
    def _parse_ths_json(text):
        """解析同花顺 jsonp 文本，失败时返回 None。"""
        if not text or '{' not in text:
            return None
        try:
            return json.loads(text[text.index('{'):-1])
        except (TypeError, ValueError, json.JSONDecodeError):
            logger.warning("同花顺返回内容解析失败", exc_info=True)
            return None

    @staticmethod
    def _to_float(value):
        """将行情字段转为 float，空值或非法值返回 None。"""
        if value is None:
            return None
        if isinstance(value, str):
            value = value.strip()
            if value in ('', '--', 'None', 'null'):
                return None
        try:
            number = float(value)
        except (TypeError, ValueError):
            return None
        if pd.isna(number):
            return None
        return number

    @classmethod
    def _to_positive_float(cls, value):
        """昨收等必须为正数的字段。"""
        number = cls._to_float(value)
        if number is None or number <= 0:
            return None
        return number

    @staticmethod
    def _period_start_yyyymmdd(trade_date, k_type):
        """当前K线周期起始日，用于从历史K线中定位上一周期收盘价。"""
        date_text = str(trade_date).replace('-', '')
        dt = pd.to_datetime(date_text, format='%Y%m%d')
        try:
            k_type = int(k_type)
        except (TypeError, ValueError):
            k_type = 1
        if k_type == 2:
            dt = dt - pd.Timedelta(days=int(dt.weekday()))
        elif k_type == 3:
            dt = dt.replace(day=1)
        return dt.strftime('%Y%m%d')

    def _get_text_or_none(self, api_url, index_code):
        """
        请求辅助行情（昨收）数据。
        请求异常或内容为空时返回 None 并记录日志；遇到同花顺 IP 限流时
        直接抛出 _ThsIpLimitError，由上层中止后续兜底请求，避免被限流后继续放大请求量。
        """
        try:
            text = self._get_text(api_url, index_code)
        except Exception:  # pylint: disable=broad-except
            # 辅助行情失败不影响主行情，但要保留日志便于排查
            logger.warning("同花顺辅助行情请求异常：%s", api_url, exc_info=True)
            return None
        if not text:
            logger.warning("同花顺辅助行情返回为空：%s", api_url)
            return None
        if THS_IP_LIMIT_RES in text:
            logger.warning("同花顺辅助行情触发 IP 限流，中止后续兜底请求：%s", api_url)
            raise _ThsIpLimitError(api_url)
        return text

    def _get_concept_pre_close_from_realhead(self, index_code, trade_date):
        """
        同花顺实时盘口昨收。
        realhead 字段 6 为昨收。
        盘前 realhead 可能已切到新交易日（昨收为新交易日的昨收），而 today.js
        仍是上一交易日的 K 线，两者日期不一致时不能直接相减，返回 None 交给 K 线兜底。
        """
        api_url = f"http://d.10jqka.com.cn/v6/realhead/48_{index_code}/last.js"
        data = self._parse_ths_json(self._get_text_or_none(api_url, index_code))
        if not data:
            return None
        items = data.get('items') or {}
        update_time = str(items.get('updateTime') or items.get('time') or '').strip()
        update_date = update_time[:10].replace('-', '')
        quote_date = str(trade_date).replace('-', '')
        if update_date and quote_date and update_date != quote_date:
            logger.warning("同花顺 realhead 日期(%s)与行情日期(%s)不一致，改用 K 线兜底：%s",
                           update_date, quote_date, index_code)
            return None
        return self._to_positive_float(items.get('6'))

    def _get_concept_pre_close_from_kline(self, index_code, k_type, trade_date):
        """
        从前复权K线取上一周期收盘价。
        last5.js 不一定包含当前周期，因此按周期起始日筛选，而不是简单取倒数第二根。
        """
        try:
            k_type = int(k_type)
        except (TypeError, ValueError):
            k_type = 1
        api_url = f"http://d.10jqka.com.cn/v6/line/48_{index_code}/{k_type - 1}1/last5.js"
        data = self._parse_ths_json(self._get_text_or_none(api_url, index_code))
        if not data or not data.get('data'):
            return None
        try:
            period_start = self._period_start_yyyymmdd(trade_date, k_type)
        except (TypeError, ValueError):
            return None
        pre_close = None
        for bar in str(data.get('data')).split(';'):
            parts = str(bar).split(',')
            if len(parts) < 5:
                continue
            if parts[0] and parts[0] < period_start:
                pre_close = parts[4]
        return self._to_positive_float(pre_close)

    def _resolve_concept_pre_close(self, index_code, k_type, trade_date):
        """
        获取计算涨跌所需的前收盘价。
        日行情优先官方昨收（日期需与行情一致），否则兜底用上一周期前复权收盘价；
        周/月行情直接使用上一周期前复权收盘价。
        """
        try:
            k_type = int(k_type)
        except (TypeError, ValueError):
            k_type = 1
        if k_type == 1:
            pre_close = self._get_concept_pre_close_from_realhead(index_code, trade_date)
            if pre_close:
                return pre_close
        return self._get_concept_pre_close_from_kline(index_code, k_type, trade_date)

    def _fill_concept_current_change(self, result_df, index_code, k_type):
        """根据当前价和前收盘价填充涨跌额、涨跌幅；无法计算时保持 None。精度与概念K线行情一致（2 位小数）。"""
        result_df['change'] = None
        result_df['change_pct'] = None
        if result_df.empty:
            return result_df
        price = self._to_float(result_df.iloc[0]['price'])
        pre_close = self._resolve_concept_pre_close(index_code, k_type, result_df.iloc[0]['trade_date'])
        if price is None or pre_close is None:
            return result_df
        change = price - pre_close
        result_df['change'] = round(change, 2)
        result_df['change_pct'] = round(change / pre_close * 100, 2)
        return result_df

    def get_market_concept_current_ths(self, index_code: str = '886013', k_type: int = 1):
        """
        获取同花顺当前的概念行情
        web: http://q.10jqka.com.cn/gn/
        pc: http://d.10jqka.com.cn/v6/line/48_886042/01/today.js
        quotebridge_v6_line_48_886042_01_today({"48_886042":{"1":"20230425","7":"891.344","8":"892.350","9":"853.800",
        "11":"860.076","13":491708080,"19":"17647511000.000","74":"","1968584":"","66":"","open":1,"dt":"2244",
        "name":"\u5b58\u50a8\u82af\u7247","marketType":""}})

        :param index_code: 同花顺概念指数代码
        :param k_type: k线类型：1.日；2.周；3.月 默认：1 日k
        :return: k线行情数据 [概念代码,交易时间，交易日期，开，高，低，当前价格,成交量，成交额,涨跌额,涨跌幅]
        ;20230419,958.901,981.118,958.449,961.107,521143220,20442229000.000,存储芯片
        k:   1,      7,      8,       9,      11,      13,         19,        name
        成交量：股 820953530  821万手
        成交额：元 16959251000.000 169.6亿
        """
        # 0.参数校验
        if not index_code.startswith('8'):
            raise RuntimeError('index_code错误，是8开头的指数代码,')
        # 1.接口 url
        api_url = f"http://d.10jqka.com.cn/v6/line/48_{index_code}/{k_type - 1}1/today.js"
        # 同花顺可能ip限制，降低请求次数
        text = self._get_text(api_url, index_code)
        if THS_IP_LIMIT_RES in text:
            return Exception(THS_IP_LIMIT_MSG)
        result_text = text[text.index('{'):-1]
        data_list = [json.loads(result_text)[f"48_{index_code}"]]
        rename = {'1': 'trade_date', '7': 'open', '8': 'high', '9': 'low', '11': 'price', '13': 'volume',
                  '19': 'amount', 'open': 'status'}
        result_df = pd.DataFrame(data=data_list).rename(columns=rename)
        result_df['trade_time'] = result_df['trade_date'] + result_df['dt']
        result_df['trade_time'] = pd.to_datetime(result_df['trade_time'], format='%Y%m%d%H%M').dt.strftime(
            '%Y-%m-%d %H:%M:%S')
        columns = ['trade_time', 'trade_date', 'open', 'high', 'low', 'price', 'volume', 'amount']
        result_df = result_df[columns]
        result_df['index_code'] = index_code
        result_df['trade_date'] = pd.to_datetime(result_df['trade_date'], format='%Y%m%d').dt.strftime('%Y-%m-%d')
        try:
            result_df = self._fill_concept_current_change(result_df, index_code, k_type)
        except _ThsIpLimitError:
            return Exception(THS_IP_LIMIT_MSG)
        return result_df[self._MARKET_CONCEPT_CURRENT_COLUMNS]


if __name__ == '__main__':
    print(ConceptMarketThs().get_market_concept_ths(index_code='886041'))
    print(ConceptMarketThs().get_market_concept_min_ths(index_code='886041'))
    print(ConceptMarketThs().get_market_concept_current_ths(index_code='886041'))
