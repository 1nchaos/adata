# GitHub Open Issues 梳理记录（2026-12-25）

- 数据来源：GitHub API `1nchaos/adata` 当前全部 open issues（不含 PR），共 **29 个**。
- 处理分支：`dev`（基于 2.9.6 之后的最新 dev）。
- 说明：本机网络访问东财、百度、同花顺 `d.10jqka.com.cn` 均被限流/不可达，部分修复只能依据 issue 反馈与离线单测验证，无法联网实测的地方已在对应条目注明。

---

## 一、本次已修复（代码可改且已落地）

| Issue | 标题 | 修复内容 | 修改文件 |
|---|---|---|---|
| #186 | 频繁出现 `Connection aborted / RemoteDisconnected` | `SunRequests.request` 之前只对非 200 状态码重试，网络异常（`RequestException`，含 `RemoteDisconnected`）直接抛出。现在会在 `times` 次数内重试并记录 warning，全部失败后再抛出最后一次异常（保留原有调用方行为）。 | `adata/common/utils/sunrequests.py` |
| #158 | `get_market` 取 `900938`（沪 B）等返回空 | 东财 `secid` 用 `1 if stock_code.startswith('6') else 0` 判断市场，沪 B（900xxx）、沪市基金（5xxxxx）被错判为深市 `0.900938`。新增 `get_east_market_id()`：优先 `get_exchange_by_stock_code`，再按 5/6/9 前缀兜底，沪市返回 1。`stock_market_east` 与 `stock_capital_flow_east` 共 4 处调用已替换。 | `adata/common/utils/code_utils.py`、`adata/stock/market/stock_market/stock_market_east.py`、`adata/stock/market/capital_flow/stock_capital_flow_east.py` |
| #157 / #177 | `adata.info.all_code()` 只返回 ~994 条，股票代码不全 | 三个远程源（百度/东财/新浪）被限流返回部分数据（< 5000 条）时，旧逻辑不会兜底，且原兜底读取 `code.csv` 缺少 `exchange` 列会直接 KeyError。现在远程结果不全时读取随包分发的 `adata/stock/info/cache/all_code.csv`（5736 条，含 exchange、list_date）兜底，并把 `stock_code` 统一 `zfill(6)`。另外百度翻页连续异常 3 次即中止，避免限流时长时间空转。 | `adata/stock/info/stock_code.py` |
| #173 | 同花顺概念行情最近一天 `open/high/low/amount` 为 None、`volume=0` | 同花顺 `last1800.js` 偶尔在末尾追加一条未开市/无效占位行（`--,--,--,close,0,--`）。解析时过滤这类占位行；同时把 `replace(..., inplace=True)` 改为非 inplace 赋值，避免 pandas 3 链式赋值隐患。 | `adata/stock/market/concepth_market/concept_market_ths.py` |
| #185 | 2.9.5 版本三个问题 | (1) 东财封 requests：属于第三方风控，非代码可修，见下文记录；<br>(2) `all_concept_code_east.csv` 缺失：已核实 PyPI 上 **2.9.5 的 wheel 确实漏打了 `adata/stock/info/cache/*.csv`**（只有 `__init__.py`），2.9.6 wheel 已包含；本次在 `setup.py` 增加显式 `package_data`，避免依赖 MANIFEST/VCS 插件再次漏打；<br>(3) 百度请求失败：删除 `baidu_headers.py` 中写死的 2024 年历史 Cookie（BAIDUID/ab_sr 等），过期 Cookie 会导致百度返回 403。本机访问百度也被 403，此项依据 issue 反馈修复，未联网复测。 | `setup.py`、`adata/common/headers/baidu_headers.py` |
| #165 | 建议将 `py-mini-racer` 0.6.0 更换为 `mini-racer` | `base_ths.py` 仍使用旧式 `from py_mini_racer import py_mini_racer` / `py_mini_racer.MiniRacer()`。两版包均顶层导出 `MiniRacer`，现已统一为 `from py_mini_racer import MiniRacer`（与 `cookie.py` 一致），兼容两种依赖，消除旧式调用及旧版 pkg_resources 警告。**依赖默认切换**建议后续评估：`requirements.txt` 已含 `mini-racer>=0.12.0`，`setup.py` 仍为 `py_mini_racer>=0.6.0`；二者同装会写同一个 `py_mini_racer` 包目录，建议后续版本改为仅依赖 `mini-racer`（或给出 extras）。 | `adata/common/base/base_ths.py` |

### 验证情况

- 新增离线单元测试 `tests/adata_test/issue_fix_test.py`（mock 网络），覆盖：请求异常重试/重试耗尽抛出、东财市场编号（含 900938/510300）、`all_code` 本地缓存兜底、概念行情占位行过滤、百度请求头无 Cookie。
- 运行 `python -m unittest tests.adata_test.issue_fix_test tests.adata_test.fund.etf_market_current_test`：20 个用例全部 OK。
- `python -m compileall -q adata` 通过；全模块导入检查输出「失败模块: 0 个」。
- 联网复测受限：本机 IP 访问百度/东财返回 403，同花顺 `d.10jqka.com.cn` 请求超时，故上述数据源相关修复未做真实接口回归。

---

## 二、历史版本已修复 / 已确认无需改代码

| Issue | 标题 | 结论 |
|---|---|---|
| #169 | `hot_rank_100_ths()` 新股无 `tag` 报错 | 当前代码已做了 `"tag" in d` 判断与异常捕获（`adata/sentiment/hot.py`），作者已回复解决，无需再改。 |
| #146 | `get_stock_shares` 只返回最近 20 条 | 当前代码 `pageSize=200`（旧版为 20），2.9.2 起已修复，无需再改。 |
| #178 | `stock_board_industry_summary_ths` 分页重复/丢失 | 仓库中不存在该方法名，属于 akshare 接口而非 adata API，建议在 issue 中说明并关闭。 |
| #153 | 网页请求接口与代码请求接口不一致 | 东财 PC 网页与手机端接口本就不同，作者已解释。非 bug。 |
| #112 | 获取上证指数、深证成指日线分时线 | 作者已答复：只有分钟 K 线，无 3s 数据。非 bug。 |
| #105 | 同花顺概念板块拉不下来 | 实为同花顺 IP 封禁（返回 `Nginx forbidden`），作者已答复，非代码 bug。 |
| #144 | 如何获取 LOF 场内基金数据 | 作者已答复：数据源覆盖有限，能取到就有。非 bug。 |
| #131 | 如何使用代理 | 使用咨询；建议补充 `adata.proxy()` 文档与示例（当前代码已提供代理能力），见下文。 |
| #175 | 数据获取方式是否和另一个项目一样 | 咨询类，非 bug，建议直接回复。 |
| #183 | kun.pro 和这个数据是否同一家 | 咨询类，非 bug，建议直接回复（与本项目无关）。 |

---

## 三、非代码问题：数据源风控 / IP 限流（无法通过代码根治）

以下 issue 均表现为东方财富、百度、同花顺等第三方站点对高频请求返回 403、空数据或断开连接，属于外部接口风控。代码侧只能降低频率、加重试（本次 #186 已补重试）、引导用户配置代理与降频，无法保证不再触发。

| Issue | 标题 | 建议处理 |
|---|---|---|
| #185（第 1 点） | 东方财富所有接口封 requests 库 | 东财风控，建议低频访问 + 使用代理；issue 回复说明。 |
| #186 | 频繁 RemoteDisconnected | 代码已加网络异常重试，但高频仍会被封，需提示使用代理与降频。 |
| #174 | 第二次运行出现空 DataFrame、所有接口不返回 | IP 被数据源拉黑，需更换 IP/代理、降低频率。 |
| #168 | 关于调用频率的咨询 | 无固定公开上限，各数据源侧风控；建议使用 `adata.proxy()` 或代理池。 |
| #163 | `__market_rank_east` 请求报错 | `82.push2.eastmoney.com` 连接失败，作者已答复需要使用代理。 |
| #149 | `get_market` 接口获取数据为空 | 东财高频限制，作者已答复降低频率或使用代理。 |
| #105 | 同花顺概念拉取返回 Nginx forbidden | 同花顺 IP 封禁，重启路由/换 IP 或使用代理。 |
| #131 | 求助如何使用代理 | 咨询，建议整理代理配置文档（`adata.proxy()`）。 |
| #122 | 与 akshare 依赖冲突（macOS M1/M2） | 本机环境依赖冲突：`py_mini_racer` 0.6.0 无 arm64 支持，与 `mini-racer` 同装会互相覆盖。与 #165 合并处理：代码已兼容新调用方式，后续版本建议评估仅依赖 `mini-racer`。 |

---

## 四、网站 / 仓库外问题（仅记录，代码无法修复）

| Issue | 标题 | 记录 |
|---|---|---|
| #180 | 项目官网 `<adata.30006124.xyz>` 访问不了了 | 网站/域名/服务器问题，与 SDK 无关。需要检查域名解析、证书、服务器状态或备案；建议回复用户暂时通过 GitHub 查看文档。 |

---

## 五、功能需求 / 增强建议（记录待排期）

| Issue | 标题 | 说明 |
|---|---|---|
| #171 | 30 分钟、15 分钟数据能否给 1 年 | K 线分钟数据长度受东财等数据源限制，需评估数据源上限与接口文档。 |
| #166 | 是否增加公募基金数据 | 目前仅支持 ETF，公募基金全量数据需要新数据源，工作量较大，待评估。 |
| #148 | ETF 历史 K 线增加分钟级数据 | ETF 目前无分钟 K 线接口，需寻找可用数据源。 |
| #141 | 概念行情 K 线增加 5/10/30/60 分钟 bar、起止日期参数 | 同花顺概念接口目前只有日/周/月，分钟 K 需换数据源；起止日期参数可作为后续增强（注意公开方法新增参数必须带默认值）。 |
| #124 | 是否提供 MySQL 入库脚本 | 作者已答复群内；可考虑后续在 docs 提供示例建表脚本。 |
| #88 | 增加股票截止某日是否退市的接口 | 数据源没有直接接口（需借助退市清单等第三方来源），暂不做，待找到稳定数据源再评估。 |
| #175 / #183 | 咨询类 | 非功能需求，直接回复即可。 |

---

## 六、后续建议

1. **issue 回复模板**：对第三节的数据源风控类 issue，统一说明“第三方数据源 IP 限流，需降低频率/配置代理”，可附 `adata.proxy()` 示例。
2. **代理文档**：补充 `docs/` 代理使用说明，减少 #131/#168/#174 类重复提问。
3. **依赖收口**：下个版本考虑将 `setup.py` 依赖由 `py_mini_racer>=0.6.0` 切换为 `mini-racer>=0.12.0`，同步清理 `requirements.txt` 中并存的两个包（先确认 Python 3.6/3.7 兼容策略）。
4. **数据源回归**：本次 #158/#173/#185(3) 的修复需在可访问外网的机器/代理环境跑一次真实接口回归。
