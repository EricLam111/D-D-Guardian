# D&D Guardian（航运滞期与滞箱费自动预警及申诉代理）

> 面向国际货代（NVOCC）与进出口货主（BCO，即**受票托运方 Billed Party**）的 Service-as-a-Software 全栈工作台：内置「美线 FMC OSRA 2022 / 46 CFR Part 541 & § 545.5 法定强抗辩」与「欧英/亚太服务长协覆盖及履约不能减免」双轨规则引擎。

## 核心架构亮点
- **确定性日历阶梯算费隔离**：独立追踪港内滞期费（Demurrage）、场外滞箱费（Detention）与合并免箱期，支持工作日/自然日双口径与 *Once on Demurrage* 连续跳档，全部由 Python `Decimal` 执行，严禁大模型心算日期或金额。
- **两阶段瀑布式审计 + 三级并发归因**：阶段一核查超 30 天开票永久失权、主体不适格与 13 项要素（含 30 天补正窗口期战术预警）；阶段二按「独立受阻 100% 停表 / 并发扣货灰区 / 纯海关查验商业降档」精准裁决，并拆分「无争议先行核付额」与「三栏责任切分单」。
- **事中 SHA-256 只追加锁证链 + 原单坐标穿透**：SQLite `BEFORE UPDATE / DELETE` 触发器锁死 `evidence_snapshots` 历史锁证快照，支持一键全链验真与 1 字节篡改标红演示；单证与截图提取归一化 `[0..1000]` 物理坐标锚点，点击时间轴日块毫秒级高亮原单区域。
- **人工复核门禁与 Credit Note 核销闭环**：任何对外申诉证据包须经 `<dialog>` 人工复核门禁签字放行，并支持录入船司贷项凭单完成「已落袋节省金额」统计。

---

## 快速启动与验证

### 1. 一键启动前后端（默认端口 `:5174` / `:8001`）
```powershell
.\start.ps1
```
访问工作台：`http://127.0.0.1:5174`，后端 OpenAPI 文档：`http://127.0.0.1:8001/docs`。

### 2. 重置演示库（5 大黄金演示案件）
```powershell
.\reset-demo.ps1
```

### 3. 运行全套自动化测试
```powershell
# 后端 pytest 单元测试与 API 端到端测试
cd backend
.\.venv\Scripts\pytest.exe -v

# 前端 TypeScript + Vite 生产构建
cd ..\frontend
npm run build

# 全栈 Playwright Chromium 端到端验收（隔离临时库）
cd ..
.\run-e2e.ps1
```

---

## 领域与架构文档索引
- 领域统一语言词汇表：[GLOSSARY.md](file:///E:/HACK/dd-guardian/GLOSSARY.md)
- 工程实施总蓝图：[PLAN.md](file:///E:/HACK/dd-guardian/PLAN.md) · [DD_Guardian_工程实施总蓝图.pdf](file:///E:/HACK/dd-guardian/DD_Guardian_工程实施总蓝图.pdf)
- 架构决策记录（ADRs）：[0001](file:///E:/HACK/dd-guardian/docs/adr/0001-deterministic-clock-and-human-gated-dispute.md) · [0002](file:///E:/HACK/dd-guardian/docs/adr/0002-spatial-anchor-pluggable-model-router.md) · [0003](file:///E:/HACK/dd-guardian/docs/adr/0003-waterfall-statutory-audit-and-concurrent-hold-precedence.md)
