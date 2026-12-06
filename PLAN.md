# D&D Guardian 工程实施总蓝图（航运滞期与滞箱费自动预警及申诉代理）

> [!IMPORTANT]
> 本蓝图基于 3 轮领域建模与架构拷问（`Q1`–`Q17`）全部锁定决策编制，严格遵循**“确定性日历算费隔离 + 事中同步锁证哈希链 + 本地物理坐标锚点 + 人工复核门禁”**架构红线。核心领域术语以 [GLOSSARY.md](file:///E:/HACK/dd-guardian/GLOSSARY.md) 为唯一准绳，关键架构权衡详见 [ADR-0001](file:///E:/HACK/dd-guardian/docs/adr/0001-deterministic-clock-and-human-gated-dispute.md)、[ADR-0002](file:///E:/HACK/dd-guardian/docs/adr/0002-spatial-anchor-pluggable-model-router.md) 与 [ADR-0003](file:///E:/HACK/dd-guardian/docs/adr/0003-waterfall-statutory-audit-and-concurrent-hold-precedence.md)。

---

## 一、项目定位与核心架构红线

- **产品定位（Service-as-a-Software）**：面向国际货代（NVOCC）与进出口货主（BCO，统一抽象为**受票托运方 Billed Party**），交付一套端到端可交互的全栈多智能体工作台 MVP——直接替企业完成**在港免箱期预警与事中锁证、D&D 账单合规审计与逐日重算、双端申诉证据包与下游透明分摊单生成**，内置高仿真多源单据与 DCSA 箱动态事件流，无需外部付费航运 EDI 账号即可完整演示。
- **双轨法域抗辩基线**：
  1. **美线法定强合规（US FMC OSRA 2022 / 46 CFR Part 541 & § 545.5）**：内置 30 天开票失权、13 项法定必填要素核验、适格受票主体校验与无提还箱预约号停表规则。
  2. **欧英 / 亚太服务长协抗辩（Service Contract & Commercial Mitigation）**：基于船司公开费率表（Carrier Tariff）、大客户**服务长协（Service Contract）**特批免箱期/阶梯单价，以及甩柜、港口拥堵、空箱堆场爆满拒收等履约不能抗辩与商业减免策略。
- **三大零幻觉防线**：
  1. **算术与日历 100% 确定性隔离**：所有免费期起算、工作日/假日剔除、*Once on Demurrage* 连续跳档、停表天数顺延与 `Decimal` 阶梯金额累加均由后端确定性状态机执行，严禁 LLM 心算日期或金额。
  2. **原文物理坐标溯源（Spatial Anchors）**：单证与截图入库即提取归一化 `[0..1000]` 物理边界框，支持点击任意争议字段毫秒级高亮穿透回原单区域。
  3. **分级自治与人工复核门禁（Dispute Approval Gate）**：内部预警、跳档提醒与**同步锁证快照**抓取全自动执行；任何发往**实际承运船司（Ocean Carrier）**、**海运码头营运商（Marine Terminal Operator）**或监管机构的正式**申诉证据包（Dispute Dossier）**与拒付函，必须经人工复核门禁签字放行。

---

## 二、统一领域模型与计费边界

严格禁止在代码与界面中使用笼统的“滞箱费”指代全部超期费用，领域边界按如下规则切分：

| 费用/模式 | 计费起止边界 | 默认日历口径 | V1 纳入/排除 |
| :--- | :--- | :--- | :--- |
| **港内滞期费 (Demurrage)** | 卸船/可提柜起 → 重柜提离码头闸口 (`GTOT`) 止 | 免费期按 `Working Days` 或 `Calendar Days`；超期启用 *Once on Demurrage* | **核心纳入**（独立时钟） |
| **场外滞箱费 (Detention)** | 重柜提离码头闸口 (`GTOT`) 起 → 空柜归还指定堆场 (`GTIN`) 止 | 独立计算免费期与阶梯费率；支持长协特批 | **核心纳入**（独立时钟） |
| **合并免箱期 (Combined Free Time)** | 卸船起 → 空柜归还指定堆场止，共享同一总免费天数池 | 连续扣减总池天数后进入合并阶梯计费 | **核心纳入**（长协开关） |
| **干柜与冻柜箱型阶梯** | `20GP`、`40GP`、`40HQ` 干柜与 `40RF` 冷藏柜差异化免箱期与多阶梯单价 | 按箱型分别配置 Tier 1 / Tier 2 / Tier 3 单日费率 | **核心纳入** |
| **排除杂费边界** | 内陆拖车行压车费（Trucker Detention）、北美车架日租费（Chassis Per Diem）、码头冻柜冷插供电费（Reefer Plug-in / Power Fee） | 不计入箱使费时钟 | **V1 明确排除** |

---

## 三、端到端系统架构与多智能体闭环流水线

```mermaid
flowchart TD
    E1["DCSA 箱动态流 (ARRI/DISC/AVAI/GTOT/GTIN)"] --> L1["实时免箱期雷达与门户巡检器"]
    E2["多源单证上传 (提单/长协/D&D账单/受阻截图)"] --> R1["pypdfium2 栅格化 + SHA-256 指纹固化"]
    L1 -->|"触发无预约/堆场拒收"| S1["同步锁证快照 (只追加 SHA-256 哈希链)"]
    R1 --> A1["本地物理坐标锚点提取 [0..1000]"]
    A1 --> M1["可插拔模型路由 (Gemini / OpenAI兼容 / 6秒超时离线兜底)"]
    M1 -->|"结构化抽取 + Anchor ID"| D1["确定性日历与阶梯算费引擎 (Python Decimal)"]
    S1 --> D1
    D1 --> W1["阶段一: FMC 46 CFR Part 541 形式审查 + 30天补正窗口提示"]
    D1 --> W2["阶段二: 长协覆盖重算 + 三级并发归因裁决矩阵"]
    W1 --> SP["单箱/行项目无争议先行核付切分 + 三栏责任切分单"]
    W2 --> SP
    SP --> GT["人工复核门禁 (Dispute Approval Gate)"]
    GT -->|"授权签字放行"| OUT1["上游原币种申诉证据包 (Dispute Dossier)"]
    GT -->|"授权签字放行"| OUT2["下游货主透明分摊对账单"]
    OUT1 --> CN["贷项凭单 (Credit Note) 核销 & 落袋节省看板"]
```

### 核心技术栈选型（与 `auditgrade-esg` 端口隔离）
- **后端（`e:\HACK\dd-guardian\backend\`，默认端口 `:8001`）**：Python 3.12 + FastAPI + SQLite（WAL 模式 + 只追加防篡改 Trigger）+ `pypdfium2` + Python `Decimal` + `google-genai` + `openai`（兼容通用 OpenAI / 国产大模型 / 本地 vLLM / Ollama）+ `reportlab` / Playwright 演示单据生成。
- **前端（`e:\HACK\dd-guardian\frontend\`，默认端口 `:5174`）**：React 19 + TypeScript + Vite + Tailwind CSS + `lucide-react` + `@playwright/test`。

---

## 四、四大确定性核心引擎与法务算法规约

### 4.1 日历与阶梯状态机（`domain/clock_engine.py`）
- **起算触发点配置**：按「船司 + 港口 + 服务长协」配置起算基准（卸船当日 `DISC`、`DISC` 次日 `00:00` 或可提柜 `AVAI` 时点）。
- **双口径日历与超期连续计费**：免费期内支持 `Calendar Days` 与 `Working Days`（自动剔除周末及内置港口法定假日，如美国 LA/LB/NY 联邦与码头假日、荷兰鹿特丹与香港公众假期）；一旦越过**最后免费日（Last Free Day）**，默认启用 **Once on Demurrage（超期连续计费原则）**，后续自然日（含周末假日）连续纳入累进阶梯（除非当日存在已确认的**免箱期停表事件**或长协另有特批）。
- **服务长协优先覆盖（Service Contract Override）**：只要提单关联有效期内**服务长协（Service Contract）**，引擎强制以长协约定免箱期与特批阶梯单价重算，并将船司系统漏挂长协而按公开费率表开票产生的差额单独列为合同违约超收项。

### 4.2 美线 FMC 46 CFR Part 541 阶段一形式审查与 30 天补正窗口博弈（`domain/fmc_audit.py`）
无论阶段一是否命中形式瑕疵，系统**始终同步执行阶段二实质逐日重算**，防止船司在补正重开后我方缺乏抗辩底稿：
1. **逾 30 天开票永久失权**：`invoice_issue_date - last_billing_date > 30 calendar days` → 判定为永久性**法定免付瑕疵（Statutory Invalidation Defect）**，直接生成 `$0` 法定拒付函。
2. **受票主体不适格退票**：核验账单 `Billed Party` 是否为提单签约货主或适格 NVOCC；若误开给非签约通知方（Notify Party）或内陆拖车行，直接触发主体不适格拒付。
3. **13 项法定必填要素核查 + 补正窗口期（Cure Window）战术预警**：检查免费期起止日、最后免费日、费率表引证、逐日明细、争议联系渠道等 13 项法定要素。若存在缺失且 `days_since_last_billing <= 30`，系统亮起**「补正窗口期战术提示」**（实时显示距第 31 天船司失权日剩余天数），由人工决定暂缓指出形式漏洞或直接转入实质核减谈判。

### 4.3 并发扣货与海关查验三级归因裁决矩阵（`domain/attribution_matrix.py`）
严格遵循美国 **FMC 46 CFR § 545.5 激励原则（Incentive Principle）**，对超期时段按逐日多事件叠加执行三级裁决：
1. **一级：独立外部受阻 → 100% 停表全免（Stop-Clock Waiver）**：货主已完成清关放行，纯因码头系统无提箱预约号（No Appointment Available）、原指定空箱堆场爆满拒收且无免费**替代归还堆场**、或船司错扣单/甩柜所致 → 强制剔除对应计费天数并顺延最后免费日。
2. **二级：并发扣货重叠 → 切入并发扣货灰区（Concurrent Hold Zone）**：同一自然日同时存在非承运人侧阻断（如海关查验 Customs Hold / 未清关）与码头/船司侧阻断（如无提箱预约号）。因货柜客观上本就不可提离，**默认不计入法定强制免除额**，单独标记为灰区金额供人工在门禁中决定是否作为谈判筹码主张。
3. **三级：纯海关查验 → 商业降档减免（Commercial Tier Mitigation）**：针对纯海关查验超期天数，不硬碰硬主张 `$0` 全免，而是自动切换生成**「豁免 Tier 2 / Tier 3+ 惩罚性跳档溢价，仅按 Tier 1 基础成本档结算」**的商业减免方案。

### 4.4 事前主动止损：提柜暂存套利（Pre-Pull Arbitrage）与双因子锁证（`domain/prepull_arbitrage.py`）
- **Pre-Pull 成本套利公式**：当在港重柜距最后免费日 `<= 1 天` 或次日即将跳入 Tier 2/3 高阶单价时，引擎测算未来 `N` 天留港滞期成本与港外预提暂存成本的差额：
  $$\text{NetSavings} = \text{ProjectedDemurrage}_{\text{stay}} - \left(\text{PrePullDrayage} + \text{YardStorageDaily} \times N + \text{ExcessDetention}_{\text{afterFreeTime}}\right)$$
  当 `NetSavings > 0` 时，实时雷达自动推送「立即预提暂存」调度建议及预计净省金额。
- **替代空箱堆场双因子锁证**：在还空受阻场景下，门户巡检锁证强制同时捕获并固化 **① 原指定堆场满载拒收快照** + **② 船司空箱归还矩阵无可用免费替代归还堆场（Alternate Return Depot）快照**，满足 FMC 举证闭环。

---

## 五、项目工程目录结构（`e:\HACK\dd-guardian\`）

```text
dd-guardian/
├── GLOSSARY.md
├── PLAN.md
├── DD_Guardian_工程实施总蓝图.pdf
├── start.ps1                           # 一键拉起后端 (:8001) 与前端 (:5174)
├── reset-demo.ps1                      # 一键重置 SQLite 演示库与 5 大黄金案卷
├── run-e2e.ps1                         # 全栈 Playwright 自动化端到端验收脚本
├── docs/
│   └── adr/
│       ├── 0001-deterministic-clock-and-human-gated-dispute.md
│       ├── 0002-spatial-anchor-pluggable-model-router.md
│       └── 0003-waterfall-statutory-audit-and-concurrent-hold-precedence.md
├── backend/
│   ├── pyproject.toml
│   ├── .env.example
│   ├── app/
│   │   ├── main.py                     # FastAPI 入口、CORS、静态单证与锁证图挂载 (:8001)
│   │   ├── config.py                   # 可插拔模型路由配置与默认端口/汇率参数
│   │   ├── db/
│   │   │   ├── connection.py           # SQLite WAL 连接与事务管理
│   │   │   ├── schema.sql              # 全量表结构与只追加防篡改 Trigger
│   │   │   └── seed.py                 # 5 大黄金案件、港假日历、费率长协与演示单据初始化
│   │   ├── extraction/
│   │   │   ├── rasterizer.py           # pypdfium2 栅格化 + SHA-256 指纹
│   │   │   ├── ocr_anchors.py          # 提取归一化 [0..1000] 物理坐标锚点
│   │   │   ├── router.py               # 多模型调度（6 秒超时自动切换离线兜底）
│   │   │   └── providers/              # Gemini / OpenAI 兼容 / OfflineFallback 适配器
│   │   ├── domain/
│   │   │   ├── clock_engine.py         # 确定性日历（Demurrage/Detention/Combined & Once on Demurrage）
│   │   │   ├── fmc_audit.py            # 46 CFR Part 541 13项要素、30天失权与补正窗口预警
│   │   │   ├── attribution_matrix.py   # 三级并发归因裁决与商业降档
│   │   │   ├── liability_split.py      # 无争议先行核付切分 + 三栏责任切分单 + 原币/USD双汇总
│   │   │   ├── prepull_arbitrage.py    # 港外提柜暂存套利测算
│   │   │   ├── evidence_locker.py      # 门户巡检双因子锁证 + SHA-256 链构建与防篡改验真
│   │   │   └── dossier_generator.py    # 上游申诉证据包与下游透明分摊对账单组装
│   │   └── api/
│   │       ├── radar.py                # 实时免箱期雷达、Pre-Pull 建议与一键门户巡检锁证
│   │       ├── audit.py                # 瀑布审计执行、双时间轴差异明细与单证坐标查询
│   │       ├── gate.py                 # 人工复核门禁签字放行、红字/灰区开关、Credit Note 核销
│   │       ├── evidence.py             # 哈希链完整性验真与沙盒模拟篡改对比
│   │       └── settings.py             # 多模型路由动态切换与连接测试
│   ├── data/
│   │   ├── port_holidays_2026.json     # LA/LB、NY/NJ、Rotterdam、Hong Kong/Yantian 港口假日
│   │   ├── pinned_fx_2026.json         # USD / EUR / GBP / HKD 锁定基准汇率
│   │   └── generate_demo_docs.py       # 生成 5 大黄金案卷配套提单/长协/账单 PDF 与门户截图
│   └── tests/                          # 确定性算费、FMC 30天规则、并发切割、哈希链防篡改 pytest
└── frontend/
    ├── package.json                    # Vite (:5174) + React 19 + TypeScript + Tailwind
    ├── src/
    │   ├── api/client.ts
    │   ├── components/
    │   │   ├── TopNavBar.tsx           # 三大视图切换 + 多模型路由指示器 + 总挽回看板 KPI
    │   │   ├── SpatialDocViewer.tsx    # 原单 PDF/截图展示 + 归一化 SVG 高亮穿透框
    │   │   ├── DualTimelineDiff.tsx    # 上下并排：船司主张计费轴 vs. 确定性重算差异轴
    │   │   ├── LiabilitySplitCard.tsx  # 行项目无争议先行核付 + 三栏责任切分卡片
    │   │   └── TamperCheckModal.tsx    # SHA-256 锁证链全量验真 + 模拟篡改 1 字节实时报警
    │   └── pages/
    │       ├── RadarLockerPage.tsx     # ① 实时免箱期雷达与事中锁证台
    │       ├── WaterfallAuditPage.tsx  # ② 账单瀑布审计与双时间轴比对台
    │       └── GateDossierPage.tsx     # ③ 人工复核门禁、双端文书与 Credit Note 核销中心
    └── e2e/
        └── golden_cases.spec.ts        # Playwright 端到端验收 5 大黄金案件闭环
```

---

## 六、SQLite 数据库表结构与防篡改约束（WAL 模式）

| 核心表名 | 关键字段与业务职责 | 约束与防篡改机制 |
| :--- | :--- | :--- |
| `shipments` & `containers` | 提单号、起运港/目的港、法域（`US_FMC` / `EU_UK` / `APAC`）、受票托运方、箱号、箱型（`20GP`/`40GP`/`40HQ`/`40RF`）、当前生命周期状态 | 单箱独立绑定计费时钟 |
| `service_contracts` & `tariff_tiers` | 船司代码、长协号、生效期、免箱期类型（独立/合并）、起算基准、日历口径、*Once on Demurrage* 开关、各阶梯天数与单日费率 | `Decimal` 字符串存储，禁止浮点误差 |
| `dcsa_events` | 箱号、DCSA 标准事件码（`ARRI`/`DISC`/`AVAI`/`GTOT`/`GTIN`/`HOLD_CUSTOMS`/`HOLD_CARRIER`）、发生时间、事件来源 | 按时间序驱动时钟状态机 |
| `evidence_snapshots` | 锁证类型（无预约/堆场满载拒收+无替代点/扣货）、目标 URL/门户快照路径、`sha256_hash`、`prev_hash`、`entry_hash`、`captured_at` | **SQLite `BEFORE UPDATE` 与 `BEFORE DELETE` Trigger 拒绝修改/删除** |
| `spatial_anchors` | 文档 ID、页码、`anchor_id`、文本内容、归一化坐标 `[ymin, xmin, ymax, xmax]`（`0..1000`） | 与前端 SVG 高亮框 1:1 映射 |
| `carrier_invoices` & `invoice_line_items` | 账单号、开票日、最后计费日、受票主体、币种、13 项 FMC 要素完整性标记、各箱型行项目主张天数与金额 | 记录原始币种与形式合规状态 |
| `audit_runs` & `daily_clock_ledgers` | 阶段一形式审查结论（失权/补正窗口剩余天数）、阶段二逐日对比明细（船司主张 vs. 确定性重算、独立停表/并发灰区/商业降档标记）、三栏责任切分金额 | 保留完整可审计逐日计算依据 |
| `dispute_dossiers` & `credit_notes` | 上游申诉函正文（含确定性金额占位注入）、下游透明分摊单、人工门禁签字人与放行时间、Credit Note 编号与实际核销落袋金额 | 未经门禁放行严禁标记为已发送 |
| `pinned_fx_rates` | 基准日期、`EUR`/`GBP`/`HKD` 对 `USD` 锁定汇率 | 仅用于跨币种管理看板汇总 |

---

## 七、REST API 核心契约与三大业务工作台

### 7.1 核心 REST API 端点（`:8001`）

| 所属模块 | 方法与路径 | 核心功能 |
| :--- | :--- | :--- |
| **实时雷达与锁证** | `GET /api/radar/containers` | 返回在途/在港集装箱倒计时、次日跳档预警与 Pre-Pull 套利净省测算 |
| **门户巡检锁证** | `POST /api/radar/containers/{id}/lock-evidence` | 触发模拟港区预约/空箱堆场双因子巡检，实时写入防篡改 `evidence_snapshots` |
| **单证抽取与审计** | `POST /api/audit/invoices/upload` | 上传账单/提单/长协 PDF，执行坐标锚点抽取、两阶段瀑布审计与逐日时钟重算 |
| **双时间轴详情** | `GET /api/audit/cases/{case_id}/timeline` | 返回船司主张 vs. 确定性重算逐日数组、行项目核付切分、三栏责任切分及关联原单坐标 |
| **人工复核门禁** | `POST /api/gate/cases/{case_id}/approve` | 授权人选择策略（法定拒付 / 长协核减 / 并发灰区主张 / 商业降档），签字放行并生成双端证据包 |
| **Credit Note 核销** | `POST /api/gate/cases/{case_id}/resolve` | 录入船司贷项凭单或重开账单，更新「已核销落袋节省金额」与闭环状态 |
| **锁证防篡改验真** | `GET /api/evidence/verify-chain`、`POST /api/evidence/tamper-sim` | 校验全库锁证哈希链完整性，或执行内存沙盒 1 字节篡改标红演示 |
| **模型路由设置** | `GET / POST /api/settings/model` | 动态切换 Gemini / OpenAI 兼容接口 / 离线确定性规则兜底 |

### 7.2 三大核心业务工作台（`:5174`）
1. **视图 ① — 实时免箱期雷达与事中锁证台（`RadarLockerPage`）**：按风险等级（24h 内越过 LFD / 明日费率跳档 / 已触发受阻锁证）监控在港重柜与场外空箱；展示 Pre-Pull 提柜暂存套利计算卡片，并支持一键触发门户巡检生成 SHA-256 锁证快照。
2. **视图 ② — 账单瀑布审计与双时间轴比对台（`WaterfallAuditPage`）**：上方展示两阶段瀑布结论（FMC 30 天失权红牌或补正窗口倒计时提示 + 行项目无争议先行核付切分 + 三栏责任切分）；下方左右/上下并排展示「船司账单主张轴 vs. 确定性重算轴」逐日方格与右侧原单 `SpatialDocViewer` 坐标高亮。
3. **视图 ③ — 人工复核门禁与双端文书核销中心（`GateDossierPage`）**：展示上游原币种**申诉证据包**（支持切换 FMC 法定驳回 / 长协核减 / 商业降档模板）与下游透明分摊对账单；强制人工点击签字放行后方可流转至 `Disputed`，并支持录入 Credit Note 完成核销落袋与触发全库哈希链防篡改验真弹窗。

---

## 八、预置 5 大高仿真黄金演示案件矩阵

| 编号 | 航线与箱型 | 账单原额 & 币种 | 命中核心规则与审计裁决 | 预计输出与核心演示点 |
| :--- | :--- | :--- | :--- | :--- |
| **#1** | 盐田 → 洛杉矶 (`40HQ`) | `$4,950` (`USD`) | **46 CFR Part 541 超 30 天开票永久失权**（停费后第 38 天开票且漏列免费期说明） | 上游法定拒付 `$4,950`（应缴 `$0`），生成 FMC 法定驳回证据包 |
| **#2** | 香港 → 纽约 (`40HQ`) | `$6,200` (`USD`) | **18 天补正窗口预警** + 前 2 天**并发扣货灰区**（海关查验∩无预约）+ 后 4 天独立无预约 **100% 停表** + 货主/内部延误 | 上游争议 `$3,400`（含并发降档策略）、下游客户分摊 `$2,000`、内部损耗 `$800` |
| **#3** | 南沙 → 鹿特丹 (`2×40HQ`) | `€5,600` (`EUR`) | **漏挂服务长协纠偏** + 1 柜合规、1 柜遇指定空箱堆场爆满拒收且无免费**替代归还堆场** | 行项目切分：**无争议先行核付 `€1,200`**，挂起争议申诉 `€4,400`（原币种 EUR） |
| **#4** | 蛇口 → 长滩 (`40HQ`) | 尚未出账（在港预警） | 次日即将跳入 Tier 2 高价档，触发 **Pre-Pull 提柜暂存套利** + 现场一键巡检锁证 | 推荐立即预提暂存净省 **`$1,420`**；现场点击巡检实时生成 SHA-256 锁证快照 |
| **#5** | 曼谷 → 香港葵青 (`40RF` 冻柜) | `HK$14,400` (`HKD`) | 船司计费与长协 100% 合规（排除冷插电费），无任何停表事由，纯下游冷库延误 | 上游争议 `$0`（**绝不滥诉**），直接生成 `HK$14,400` 下游透明分摊对账单 |

---

## 九、6 阶段实施路线图与验收防坑清单

### 分阶段实施里程碑
1. **阶段 1 — 数据库底座与确定性日历引擎**：初始化 `e:\HACK\dd-guardian\backend\`，落地 `schema.sql`（含 `evidence_snapshots` 禁改删 Trigger）、端口假日/锁定汇率种子与 `clock_engine.py`。
2. **阶段 2 — 瀑布审计、三级归因与套利锁证引擎**：完成 `fmc_audit.py`、`attribution_matrix.py`、`liability_split.py`、`prepull_arbitrage.py` 与 `evidence_locker.py`，并补齐全套 `pytest` 单元测试。
3. **阶段 3 — 物理坐标锚点抽取、可插拔模型路由与 5 大演示案卷生成**：完成 `rasterizer.py`、`ocr_anchors.py`、多模型 `router.py`（含 6 秒超时离线兜底）及 `generate_demo_docs.py`（自动生成 5 案配套 PDF 与截图）。
4. **阶段 4 — FastAPI 业务接口与端到端 API 联调**：实现 `radar`、`audit`、`gate`、`evidence`、`settings` 五组 REST 接口与 `reset-demo.ps1`。
5. **阶段 5 — 前端三大业务工作台与可信交互组件**：初始化 `frontend/`（`:5174`），构建三大视图与 `SpatialDocViewer`、`DualTimelineDiff`、`LiabilitySplitCard`、`TamperCheckModal`。
6. **阶段 6 — 全链路自动化验收与路演脚本**：运行 `pytest`、`tsc -b && vite build` 及 Playwright `golden_cases.spec.ts` 完整跑通 5 大黄金案卷。

### 验收防坑清单（Verification & Pitfalls）
- **零算术幻觉断言**：校验全部大模型 Prompt 与 Provider 代码，确保 LLM 绝不输出任何金额或天数算术结果，所有计算经 `Decimal` 引擎完成。
- **Once on Demurrage 与并发切割断言**：单元测试显式断言越过 LFD 后的周末连续计费，以及“海关查验 ∩ 无预约号”并发日不自动计入法定全免额而归入灰区。
- **部分核付保护与防滥诉断言**：验证多柜账单不因单一争议柜阻断无争议行项目核付（案件 #3），且完全合规账单不错误生成上游拒付函（案件 #5）。
- **锁证不可篡改断言**：单元测试直接对 SQLite 执行 `UPDATE evidence_snapshots SET sha256_hash = 'fake'` 必须触发数据库 `Abort` 异常；沙盒验真在不污染真实库的前提下展示标红告警。
