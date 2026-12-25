# -*- coding: utf-8 -*-
"""
@desc: readme
@author: 1nchaos
@time: 2023/12/4
@log: change log
"""
exchange_suffix = {
    '00': '.SZ',
    '20': '.SZ',
    '30': '.SZ',
    '43': '.BJ',
    '60': '.SH',
    '68': '.SH',
    '81': '.BJ',
    '83': '.BJ',
    '87': '.BJ',
    '90': '.SH',
    '92': '.BJ',
}


def compile_exchange_by_stock_code(stock_code):
    """根据股票代码补全市场后缀"""

    prefix = stock_code[0:2]
    if prefix in exchange_suffix:
        return stock_code + exchange_suffix[prefix]
    return stock_code


def get_exchange_by_stock_code(stock_code):
    """根据股票代码补全市场后缀"""
    return exchange_suffix[stock_code[0:2]][1:]


def get_east_market_id(stock_code):
    """
    东方财富接口 secid 的市场编号：1=沪市，0=深市/北交所。
    沪 B（900xxx）、沪市基金（5xxxxx）等非 6 开头代码也属于沪市，不能只按 6 开头判断。
    :param stock_code: 股票代码
    :return: 市场编号
    """
    code = str(stock_code).strip()
    try:
        exchange = get_exchange_by_stock_code(code)
    except KeyError:
        exchange = None
    if exchange == 'SH':
        return 1
    if exchange in ('SZ', 'BJ'):
        return 0
    # 未收录前缀兜底：沪市代码常见以 5/6/9 开头
    return 1 if code.startswith(('5', '6', '9')) else 0


if __name__ == '__main__':
    print(get_east_market_id('900938'))
    print(compile_exchange_by_stock_code('200039'))
    print(get_exchange_by_stock_code('200039'))
