# 卡 9-59 · DeepSeek 联网补证 + 方向倾斜输出（**AI 不改程序判定**，D-A）

- **状态**：✅ 已完成（2026-12-26 实现 + 真网读数 + 证据；用户「批准」＝按本卡 D1–D6 实施，D-A：
  切 `deepseek-flash` + 开 `deepseek_web_search` + 补 packet 数值 + AI 出「方向倾斜/触发结构/建议档位」，**程序 tier 不动**；
  同日二次裁决：**9-59 先只接币圈 `flow` + 全资产类 `fragility`**，非加密 `capital` 另开卡 **9-60**；读数见 §7）
- **前置**：9-31（AI 叙事层）、9-33/9-34（digest AI 段 + 降频）、9-30（packet）、9-17（十层日报行）、9-41（免费资金面/L3.6 输入）
- **预估**：1.5–2.5d（客户端 + packet 喂料 + prompt/schema/校验 + 渲染/审计 + 单测）

## 0. 背景（为什么"配了 key 还是闭卷"）

用户要的是「程序数据 + AI 自己联网补数据（清算地图等）→ 给方向倾斜与结论」。当前链路上有**三处锁死**（2026-12-26 排查）：

1. **客户端没声明 web tools**：`services/sources/deepseek.py` 的 payload 只有 `model/messages/temperature/max_tokens`，
   `DEFAULT_MODEL = "deepseek-chat"`（旧名）。官方文档（api-docs.deepseek.com，2026-12 版）：
   - 当前模型是 **`deepseek-flash`**（DeepSeek-V4.1-Flash-1214）/ `deepseek-v4-pro`；web tools **只支持 `deepseek-flash`**；
   - 工具声明：`tools: [{"type": "deepseek_web_search"}, {"type": "deepseek_read_url"}]`；`thinking: {"type": "enabled"|"disabled"}`
     （关闭 = 普通联网搜索带引用；开启 = 深度搜索，模型自己多步搜 + 读链接）；
   - 响应：`choices[0].message.server_tool_calls` / `choices[0].message.annotations`（引用：url / title / cited_text），
     `usage.server_tool_use.tool_search|tool_fetch|tool_image_search` 计数；
   - **声明 web tools 后服务端会忽略 `temperature/top_p/seed/n/parallel_tool_calls`**（`max_tokens` 仍生效）；
     `tool_choice` 不能点名这两个 server tool（否则 400）；
   - 计费：2026-11-18 起服务端搜索不再单独计费（按 token）；独立 `POST /v1/tools/search` 仍 $0.75/1000 次。
2. **prompt 禁止外部数据**：`services/ai_narrative.SYSTEM_PROMPT` = 「只依据用户给出的 JSON 事实…不编造任何事实里没有的价格或数据。不改变程序结论」；
   `NARRATIVE_NOTES` / `email_digest.AI_NOTES` = 「AI 只在 packet 数据内叙事…程序判定未被改写」。
3. **packet 没喂数值**：`services/market_packet.TEN_LAYER_KEYS` 只有 `reasoning`/`notes` 字符串；
   L4 的 funding 费率/OI/多空比/taker 比、L3.6 的三个分位**都不在 packet 里**（`FlowVerdict.reasons` 里有文字，但没进 packet，也没印进报告）。

后果（2026-12-26 实跑读数）：`data/ai/2026-12-26.json` → `model=deepseek-chat, called=2, focus_items=7`，
7 条 AI 重点**全是「不确定」**、`levels` 全空、trigger 只有「放量突破 X 或跌破 Y」，thesis 只能写「资金冲突、量能不足」。

## 1. 目标

1. **客户端联网**（`services/sources/deepseek.py`）：切 `deepseek-flash`、声明 `deepseek_web_search`、解析 `annotations`/`server_tool_use`；
   既有 `chat() -> str` 契约保持不变（新增 `chat_with_evidence()`）；
2. **packet 喂料**：把 L4 的四个数值 + 缺项、L3.6 的三个分位 + `assessed` 写进 9-17 行 JSON 与 packet（缺值仍 `null`，不猜）；
3. **prompt / 输出 schema / 校验**（`services/ai_narrative.py`）：允许联网引用（**必须带 URL**）；新增
   `bias`（LONG/SHORT/NEUTRAL/UNKNOWN）、`bias_basis`、`trigger_structure`、`suggested_tier`、`evidence[{url,title}]`；
   **程序判定（decision / gate / tier）一字不动**（`suggested_tier` 只是并列展示的建议档位）；
4. **渲染与审计**：AI 产物（`data/ai/<day>.json`）落 `searches` / `citations`；digest 与 AI 报告在字段有值时多打印
   「方向倾斜 / 触发结构 / 建议档位 / 外部证据」——**字段缺省时输出与今天逐字相同**（旧产物、旧金标兼容）；
5. 不做：不改 `engine/**`、`execution/**`、`services/thresholds.py`、`services/evidence.py`；**不改 `tier_of` / decision / gate**；不加依赖。

## 2. 修改范围 (In-Scope)

- [ ] `src/structure_sentinel/services/sources/deepseek.py`：`DEFAULT_MODEL → "deepseek-flash"`；`DeepseekConfig` 增
      `thinking` / `web_search` / `read_url` 开关；新增 `Citation` / `ChatReply` 与 `chat_with_evidence()`（payload 含 `tools` / `thinking`，
      **开 web 搜索时不传 `temperature`**）；解析 `message.annotations` 与 `usage.server_tool_use.tool_search`（缺 → 空 / 0，不崩）
- [ ] `src/structure_sentinel/models/analysis.py`：`DecisionView` 增可选 `fragility: FragilityEvidence | None = None`（新增字段、默认 None，向后兼容）
- [ ] `src/structure_sentinel/app/decision.py`：`run_decision` 把 `engine_input.fragility` 填进 `DecisionView`（**不动 decision / gate**）
- [ ] `src/structure_sentinel/services/watchlist_report.py`：`InstrumentRow` 增可选 `flow` / `fragility`（新 frozen dataclass，含 `missing` / `assessed`）；
      `render_json` 增 `flow` / `fragility` 键（缺 → `null`）；**`flow` 只有币圈**，**`fragility` 全资产类**
- [ ] `scripts/watchlist_report.py`：`DecisionOutcome` 增同名字段；`decide_crypto_proxy` 填 `flow` + `fragility`；
      `decide_live`（非加密 / 加密有 key）只填 `fragility`（**`flow` 留 `null`**）；`build_row` 透传
- [ ] `src/structure_sentinel/services/market_packet.py`：`TEN_LAYER_KEYS` 增 `"flow"` / `"fragility"`
- [ ] `src/structure_sentinel/services/ai_narrative.py`：`PROMPT_VERSION 1 → 2`；`SYSTEM_PROMPT` / `NARRATIVE_NOTES` 更新（联网带 URL、仍不改判定）；
      `validate_focus` 增 5 个字段的解析与降级（非法 `bias` → `UNKNOWN` + problem；`evidence` 非 http(s) 丢弃；
      非法 `suggested_tier` → `null` + problem）；`build_result` / `render_markdown` 增字段（有值才打印）
- [ ] `src/structure_sentinel/services/email_digest.py`：`render_ai_block` 在 focus 条目上增打印新字段（缺省逐字不变）；
      `AI_NOTES` 增一句「AI 可联网补充实时数据（须给出来源 URL）；程序判定未被改写」
- [ ] `scripts/ai_report.py`：`--no-web`（回落 9-34 现状）；产物顶层增 `web_search` / `searches` / `citations`；`model` 照实落
- [ ] 测试：`tests/test_sources_deepseek.py`、`tests/test_services_ai_narrative.py`、`tests/test_services_email_digest.py`（含 AI_NOTES 金标 1 行同步）、
      `tests/test_services_watchlist_report.py`、`tests/test_services_market_packet.py`、`tests/test_ai_report.py`
- [ ] 本卡 + 证据 + README + 真网读数（§7）

> 以上即本轮改动范围（完成情况由 §5 机读 check 判定；strict 规则下 §2 不勾 `[x]`）。

## 3. 非任务范围 — 绝对不要碰

- [ ] 不改 `engine/**`、`execution/**`、`services/thresholds.py`、`services/evidence.py`、`pyproject.toml`、`uv.lock`
- [ ] **不改程序判定**：`tier_of` / `decision` / `gate_status` / `gate_reason` 的语义与取值一字不动；`suggested_tier` 只进 AI 段
- [ ] 不加新依赖、不接付费源（web search 是 DeepSeek API 自带能力，仍只用 `DEEPSEEK_API_KEY`）；`deepseek_read_url` 默认关闭
- [ ] 不改 9-31 的「价位幻觉 / 缺失层声明」两条硬校验（只新增字段校验）；不改 9-34 的每日 ≤2 次预算
- [ ] **非加密品种的 `capital`（ETF 净流入 / Put-Call / GEX flip）不进 packet**（`flow` 对非加密固定 `null`）→ 另开卡 **9-60**
- [ ] 不改 `tier_of` / `decision` / `gate_status` 的值与语义；`suggested_tier` 只进 AI 段
- [ ] 不把 AI 产物写进 `data/state/*.json`（判定侧状态）；不改 `alerting.parse_rows` / `parse_report` 的既有契约

## 4. 裁决（待批准时确认）

- **D1｜AI 不改判定（D-A）**：`bias` / `suggested_tier` 只是**并列展示**；程序 tier / decision / gate 一律不动；
- **D2｜联网只走官方 server tools**：`tools=[{"type": "deepseek_web_search"}]`（`thinking` 默认 `enabled` = 深度搜索）；
  模型 `deepseek-flash`；**开网搜时不传 `temperature`**（服务端忽略，传了只是误导）；`read_url` 默认关；
- **D3｜外部事实必须带 URL**：`evidence` 每项 `{url,title}`，`url` 非 `http(s)` 直接丢弃；产物落 `citations`，digest 只显示条数 + 前 3 条；
- **D4｜packet 喂数值**（2026-12-26 二次裁决：**先只接币圈 `flow` + 全资产类 `fragility`**，非加密 `capital` → 卡 9-60）：
  - `flow`（**仅币圈**）= `{funding_rate, open_interest_change_pct, long_short_ratio, taker_buy_sell_ratio, missing}`；非加密恒 `null`；
  - `fragility`（**全资产类**）= `{compression_percentile, crowding_percentile, deviation_percentile, assessed}`
    （币圈走 `decide_crypto_proxy` 的代理口径，美股/商品/金属走 `decide_live` 的 `engine_input.fragility`）；
  - 缺值 `null`，**不填 0**；
- **D5｜向后兼容**：新字段在旧产物里缺省 → 渲染**逐字不变**；`chat() -> str` 契约不变（`chat_with_evidence()` 是新增）；
- **D6｜失败/拒答回落**：API 失败、`content_filter` 拒答、无 key、`--no-web` → AI 段照旧写状态行，不阻断邮件，程序判定不受影响。

## 5. 验收标准 (Acceptance Criteria)

- [x] 客户端：payload 含 `tools` / `thinking`、开网搜不传 `temperature`、`annotations` → `citations`、`usage.server_tool_use` → `searches` <!-- check: uv run pytest tests/test_sources_deepseek.py -q --no-cov -k "web_search or annotations or thinking or temperature" -->
- [x] 客户端：缺 `annotations` / 缺 `usage` 不崩（空引用、0 次）；`chat()` 仍返回 `str` <!-- check: uv run pytest tests/test_sources_deepseek.py -q --no-cov -k "chat_returns_text or missing_annotations or missing_usage" -->
- [x] AI 输出新字段：`bias` / `bias_basis` / `trigger_structure` / `suggested_tier` / `evidence` 解析 + 非法降级 <!-- check: uv run pytest tests/test_services_ai_narrative.py -q --no-cov -k "bias or evidence or suggested_tier or trigger_structure" -->
- [x] prompt 常量更新（联网带 URL + **仍不改判定**） <!-- check: uv run pytest tests/test_services_ai_narrative.py -q --no-cov -k prompt_constants_are_pinned -->
- [x] digest：新字段有值才打印（缺省 AI 段逐字不变） <!-- check: uv run pytest tests/test_services_email_digest.py -q --no-cov -k ai_block -->
- [x] packet：`flow` / `fragility` 进行 JSON 与 packet（缺 → `null`） <!-- check: uv run pytest tests/test_services_market_packet.py tests/test_services_watchlist_report.py -q --no-cov -k "flow or fragility" -->
- [x] `ai_report`：`--no-web` 生效、产物含 `searches` / `citations` <!-- check: uv run pytest tests/test_ai_report.py -q --no-cov -k "no_web or citations" -->
- [x] 程序判定零改动（`tier_of` / decision / gate 未触碰） <!-- check: uv run python -c "import subprocess,sys; d=subprocess.run(['git','diff','-U0','--','src/structure_sentinel/services/watchlist_report.py','src/structure_sentinel/services/alerting.py','src/structure_sentinel/models/analysis.py','src/structure_sentinel/app/decision.py'],capture_output=True,text=True,encoding='utf-8').stdout; sys.exit(1 if ('def tier_of' in d or 'decision=' in d or 'gate_status=' in d) else 0)" -->
- [x] 引擎 / 执行 / 阈值 / 证据 / 依赖零改动 <!-- check: git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/execution/ src/structure_sentinel/services/thresholds.py src/structure_sentinel/services/evidence.py pyproject.toml uv.lock -->
- [x] Lint 0 error <!-- check: uv run ruff check . -->
- [x] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->

## 6. 回退方案

`git revert` 单提交；`--no-web` 可**运行时**回落到 9-34 现状（不发搜索、AI 段照旧）；程序判定全程未动，回退无判定风险。

## 7. 读数（实现期回填）

### 7.1 真网一轮（2026-12-26 本机；`data/packets` 50 份 → 重点 10 个：8 个币圈 WAIT + LLY/AMZN WAIT）

命令（key 取 User 作用域环境变量，未落盘未打印；产物写 `tmp_ai_59/` 不入库）：

```
uv run python scripts/watchlist_report.py --out-json data/state/latest.json   # 重建行（带 flow/fragility）
uv run python scripts/build_packets.py --watchlist-json data/state/latest.json # 重出 packet
uv run python scripts/ai_report.py --mode focus --out-dir tmp_ai_59/web   --budget-state tmp_ai_59/web.state.json
uv run python scripts/ai_report.py --mode focus --no-web --out-dir tmp_ai_59/noweb --budget-state tmp_ai_59/noweb.state.json
```

| 指标 | 联网（默认） | `--no-web` |
|---|---|---|
| `web_search` | True | False |
| `searches`（`usage.server_tool_use.tool_search` 跨调用累加） | **11** | 0 |
| 有 `evidence` 的品种 | **7 / 10** | 0 / 10 |
| `called` / `problems` | 2 / 0 | 2 / 0 |

- 联网后 `bias` / `trigger_structure` 直接引「清算集群」事实，例：
  - BTCUSDT：`bias=LONG` · `trigger_structure="4h放量收稳50570后回抽不破49907，看51000一线"` ·
    `evidence=[{"title":"…BTC阻力50570-51000（50756约$59M空单清算），支撑49200-48750（48740约$166M多单清算）","url":"https://www.gateweb3.net/…"}]`；
  - ZECUSDT：`bias=LONG` · `evidence=[…"Zcash reclaims $800 as short liquidations hit $14.17m in 24 hours（24h爆仓$18.48M、空头占76%、资金费率0.0078%）"…]`；
  - SOLUSDT：`bias=NEUTRAL`、`suggested_tier=NEED_CONFIRM`、引用 CoinGlass 7 日热图「下方约 62.20 清算带」；
- 喂料生效（`--no-web` 也可见）：`bias_basis` 大量引用新字段 —— `fragility.crowding_percentile=100.0`、`flow.taker_buy_sell_ratio=0.7617`、
  `flow.long_short_ratio=2.1939`、`open_interest_change_pct=-0.3048`；非加密 `flow=MISSING`、`fragility` 证据不全如实写；
- 重建 `latest.json` 的实测：btc `flow={funding_rate 2.219e-05, OI +0.067%, 多空比 1.4195, taker 0.8617, missing []}`、
  `fragility={compression 30.56, crowding 43.48, deviation 12.78, assessed True}`；
  aapl `flow=None`（币圈专用）、`fragility={…, crowding None, assessed False}`（**证据不全 → assessed False**）。

### 7.2 真网暴露的三个实现细节（已落到代码）

1. **`thinking` 的推理 token 也算 `max_tokens`**：`2048` 时出现 `finish_reason=length` 且 `content` 为空（被客户端当空正文报错）；
   默认 `DEFAULT_MAX_TOKENS` 抬到 **8192**（实测 8192 → `stop`、content 6488 字）；
2. **`annotations` 是嵌套形**：实测 `{"type":"url_citation","url_citation":{"url","title","start_index","end_index"}}`
   → `_citations` 同时收嵌套与扁平两种形状；
3. **模型不会自动去搜**：首轮（prompt 未写搜索要求）`searches=0`；在 focus prompt 加「**先用联网搜索**核对清算集群 / 费率 / 24h 消息；
   查不到就把 evidence 留空」后 `searches=11`；JSON 输出下平台级 `annotations` 仍为空（`citations=0`），
   外部来源由模型写在 `evidence` 字段（我们做 http(s) 校验 + 同 url 去重 + 上限 5 条）。

### 7.3 门禁读数（2026-12-26 本机）

- 新增单测 **32 例**：`test_sources_deepseek.py` +18（web tools / thinking / citations 两形状 / searches / 缺字段 / `chat()` 兼容）、
  `test_services_ai_narrative.py` +6（新字段解析与降级 + 四行渲染 + 联网行）、`test_ai_report.py` +3（累加去重 / `--no-web` 两处）、
  `test_services_market_packet.py` +3（投影 / 两转换器）、`test_services_email_digest.py` +1、`test_services_watchlist_report.py` +1；
  既有金标与常量（`SYSTEM_PROMPT` / `NARRATIVE_NOTES` / `TEN_KEYS` / `focus/batch prompt` / `build_(focus_)result` 形状 / `max_tokens`）按新口径同步；
- 全量 **4730 passed / 分支覆盖 99.27%**；逐文件 134 个全 ≥90%；改动行 **98.93%**；ruff / format / mypy（320 文件）/ lint-imports 11·0 全 0；
- 证据：`docs/evidence/card-9-59-deepseek-web-search-bias.md`。

## 8. 修订记录

- 2026-12-26 立项（用户「D-A：切 deepseek-flash + 开 deepseek_web_search + 补 packet 数值 + AI 出方向倾斜/触发结构/建议档位，
  程序 tier 不动」）；开卡待批准。官方文档依据见 §0（`api-docs.deepseek.com`，2026-12 版）。
- 2026-12-26 二次裁决（用户「先只接币圈 flow（其余资产同样接 fragility），另开一张卡补非加密 capital」）：
  D4 拆成「`flow` 仅币圈 / `fragility` 全资产类」；范围加 `models/analysis.py`（`DecisionView.fragility`）与
  `app/decision.py`（`run_decision` 填充）；非加密 `capital` 落卡 9-60。
- 2026-12-26 实现（用户「批准」＋D-A）：客户端切 `deepseek-flash` + `tools=[deepseek_web_search]`（`read_url` 默认关）+
  `thinking` 开关（开 web tools 时不传 `temperature`）；`ChatReply{content, citations, searches}` 与 `chat_with_evidence()`
  （`chat()` 委托之，旧契约不变）；`models/analysis` 增 `FlowEvidence` / `FragilityEvidence` + `flow_evidence()` / `fragility_evidence()`
  （`DecisionView.fragility` 由 `run_decision` 填）；`watchlist_report` 行与 packet 加 `flow` / `fragility`；
  `ai_narrative` 增 `bias` / `bias_basis` / `trigger_structure` / `suggested_tier` / `evidence` 校验 + `focus_item_extra_lines()`
  （digest 与 AI 报告共用一份渲染，缺省不打印、旧金标不变）；`ai_report` 加 `--no-web` 与 `_Evidence` 累加器（跨调用累加搜索次数、同 url 去重）。
- 实现期两处真网修订（见 §7.2）：① `DEFAULT_MAX_TOKENS` 2048 → **8192**（thinking 计费导致 2048 时空正文）；
  ② `annotations` 按实测嵌套形（`url_citation`）解析（同时保留扁平形）；③ focus prompt 增「先用联网搜索核对清算集群/费率/24h 消息」一行
  （模型默认不会主动搜，见 §7.2-3）。

