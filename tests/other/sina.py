#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""新浪行情抓取（修正版，仅用标准库）。

为什么要修：hq.sinajs.cn 现在有两处会让老代码“抓不到行情”：
  1) 强制校验 Referer —— 不带 Referer（或 Referer 不是新浪财经域名）直接
     返回 HTTP 403 Forbidden。加 ``Referer: https://finance.sina.com.cn/`` 即可。
  2) 响应体是 GB18030（GBK）编码，不是 UTF-8；按 UTF-8 解码会乱码或报错。
另外，无效/退市代码不会报错，而是返回 ``var hq_str_s_xxx="";``，需要单独判断。

用法：
  python sina_quote.py 600905 000725 000100 601919
  python sina_quote.py s_sh600905 sh601919 --full
  python sina_quote.py 600905 --json
  python sina_quote.py 600905 --source tencent   # 新浪整体不可用时的备用源
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

SINA_URL = "https://hq.sinajs.cn/list={codes}"
TENCENT_URL = "https://qt.gtimg.cn/q={codes}"

# 新浪只认新浪自己的 Referer，缺了就是 403。
HEADERS = {
    "Referer": "https://finance.sina.com.cn/",
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/126.0 Safari/537.36"
    ),
    "Accept": "*/*",
}

BATCH_SIZE = 50          # 单次请求代码数；新浪上限约 800，取小一点更稳
RETRIES = 3

_CODE_RE = re.compile(r"^(?:(sh|sz|bj)\.?)?(\d{6})(?:\.(?:sh|sz|bj|ss))?$", re.I)


class FetchError(RuntimeError):
    pass


def normalize(code: str) -> tuple[str, str]:
    """'s_sh600905' / 'sh600905' / '600905' / '600905.SH' -> ('sh', '600905')。"""
    raw = code.strip().lower().replace(" ", "")
    if raw.startswith("s_"):
        raw = raw[2:]
    m = _CODE_RE.match(raw)
    if not m:
        raise ValueError(f"无法识别的股票代码: {code!r}")
    market, digits = m.group(1), m.group(2)
    if market is None:
        first = digits[0]
        if first in "6957":
            market = "sh"
        elif first in "0123":
            market = "sz"
        elif first in "48":
            market = "bj"
        else:
            raise ValueError(f"无法判断市场: {code!r}")
    return market.lower(), digits


def _get(url: str, timeout: float = 10.0) -> bytes:
    last_err: Exception | None = None
    for attempt in range(1, RETRIES + 1):
        try:
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except urllib.error.HTTPError as exc:
            # 403 基本都是 Referer 问题，重试也没用
            if exc.code == 403:
                raise FetchError(
                    "HTTP 403：缺少或错误的 Referer，请求头需带 "
                    "Referer: https://finance.sina.com.cn/"
                ) from exc
            last_err = exc
        except Exception as exc:  # 超时 / 连接重置等
            last_err = exc
        if attempt < RETRIES:
            time.sleep(0.6 * attempt)
    raise FetchError(f"请求失败: {last_err}")


def _chunks(seq: list[str], size: int):
    for i in range(0, len(seq), size):
        yield seq[i:i + size]


LINE_RE = re.compile(r'var hq_str_(?P<key>[\w]+)="(?P<body>[^"]*)"')


def _parse_sina_light(key: str, body: str) -> dict:
    """s_ 简版：名称,现价,涨跌额,涨跌幅,成交量(手),成交额(万元)"""
    f = body.split(",")
    if len(f) < 6 or not f[0]:
        return {"code": key, "name": "", "price": None, "error": "无数据（代码无效或已退市）"}
    return {
        "code": key,
        "name": f[0],
        "price": float(f[1]),
        "change": float(f[2]),
        "pct": float(f[3]),
        "volume": float(f[4]),      # 手
        "amount": float(f[5]),      # 万元
    }


def _parse_sina_full(key: str, body: str) -> dict:
    """标准版：名称,今开,昨收,现价,最高,最低,买一,卖一,成交量(股),成交额(元),...,日期,时间"""
    f = body.split(",")
    if len(f) < 32 or not f[0]:
        return {"code": key, "name": "", "price": None, "error": "无数据（代码无效或已退市）"}
    return {
        "code": key,
        "name": f[0],
        "open": float(f[1]),
        "prev_close": float(f[2]),
        "price": float(f[3]),
        "high": float(f[4]),
        "low": float(f[5]),
        "bid": float(f[6]),
        "ask": float(f[7]),
        "volume": float(f[8]),                       # 股
        "amount": float(f[9]),                       # 元
        "change": round(float(f[3]) - float(f[2]), 3),
        "pct": round((float(f[3]) - float(f[2])) / float(f[2]) * 100, 2)
        if float(f[2]) else 0.0,
        "date": f[30],
        "time": f[31],
    }


def fetch_sina(codes: list[str], full: bool = False) -> dict[str, dict]:
    """返回 {('sh','600905'): quote, ...}；无效代码的 quote 里带 error 字段。"""
    pairs = [normalize(c) for c in codes]
    prefix = "" if full else "s_"
    params = ",".join(f"{prefix}{m}{d}" for m, d in pairs)
    out: dict[str, dict] = {}
    for part in _chunks(params.split(","), BATCH_SIZE):
        raw = _get(SINA_URL.format(codes=",".join(part)))
        text = raw.decode("gb18030", errors="replace")   # 关键：GB18030，不是 UTF-8
        parse = _parse_sina_full if full else _parse_sina_light
        for m in LINE_RE.finditer(text):
            key = m.group("key")
            if key.startswith("s_") and not full:
                key = key[2:]
            out[key] = parse(key, m.group("body"))
    return out


def _parse_tencent(key: str, body: str) -> dict:
    f = body.split("~")
    if len(f) < 38 or not f[1]:
        return {"code": key, "name": "", "price": None, "error": "无数据"}
    return {
        "code": key,
        "name": f[1],
        "price": float(f[3] or 0),
        "prev_close": float(f[4] or 0),
        "open": float(f[5] or 0),
        "change": float(f[31] or 0),
        "pct": float(f[32] or 0),
        "high": float(f[33] or 0),
        "low": float(f[34] or 0),
        "volume": float(f[36] or 0) * 100,        # 手 -> 股
        "amount": float(f[37] or 0) * 10000,      # 万元 -> 元
        "date": f[30][:8],
        "time": f[30][8:],
    }


def fetch_tencent(codes: list[str]) -> dict[str, dict]:
    pairs = [normalize(c) for c in codes]
    out: dict[str, dict] = {}
    for part in _chunks([f"{m}{d}" for m, d in pairs], BATCH_SIZE):
        text = _get(TENCENT_URL.format(codes=",".join(part))).decode("gb18030", "replace")
        for line in text.splitlines():
            m = re.match(r'v_(\w+)="([^"]*)"', line.strip())
            if m and m.group(2):
                out[m.group(1)] = _parse_tencent(m.group(1), m.group(2))
    return out


def fetch(codes: list[str], full: bool = False, source: str = "sina") -> list[dict]:
    if source == "tencent":
        got = fetch_tencent(codes)
    else:
        try:
            got = fetch_sina(codes, full=full)
        except FetchError as exc:
            print(f"[warn] 新浪失败({exc})，改用腾讯行情", file=sys.stderr)
            got = fetch_tencent(codes)
    return [got.get(f"{m}{d}", {"code": f"{m}{d}", "name": "", "price": None,
                               "error": "接口未返回该代码"})
            for m, d in (normalize(c) for c in codes)]


def render_table(rows: list[dict], full: bool) -> str:
    cols = ["code", "name", "price", "change", "pct",
            "volume", "amount"] + (["open", "high", "low", "prev_close"] if full else [])
    head = ["代码", "名称", "最新价", "涨跌额", "涨跌幅%",
            "成交量", "成交额"] + (["今开", "最高", "最低", "昨收"] if full else [])
    lines = ["\t".join(head)]
    for r in rows:
        if r.get("error"):
            lines.append(f"{r['code']}\t-\t{r['error']}")
            continue
        cells = [r["code"], r["name"], f"{r['price']:.3f}", f"{r['change']:+.3f}",
                 f"{r['pct']:+.2f}", f"{r['volume']:,.0f}", f"{r['amount']:,.0f}"]
        if full:
            cells += [f"{r[k]:.3f}" for k in ("open", "high", "low", "prev_close")]
        lines.append("\t".join(cells))
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="抓取新浪股票最新行情（含 Referer/GBK 修正）")
    ap.add_argument("codes", nargs="+", help="600905 / sh600905 / s_sh600905 / 000725.SZ")
    ap.add_argument("--full", action="store_true", help="用标准接口，附带今开/最高/最低/昨收")
    ap.add_argument("--json", action="store_true", help="输出 JSON")
    ap.add_argument("--source", choices=["sina", "tencent"], default="sina")
    args = ap.parse_args(argv)

    try:
        rows = fetch(args.codes, full=args.full, source=args.source)
    except (FetchError, ValueError) as exc:
        print(f"错误: {exc}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
    else:
        print(render_table(rows, args.full))
    return 0 if all(not r.get("error") for r in rows) or args.json else 2


if __name__ == "__main__":
    raise SystemExit(main())