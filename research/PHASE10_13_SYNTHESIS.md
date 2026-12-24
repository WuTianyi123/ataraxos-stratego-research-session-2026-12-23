# Phase 10–13 综合（2026-12-24）

**约束：** 新增工作不训练神经网络；程序路线保持可解释规则。  
**对手：** Ataraxos-42400 EMA move network（policy-only）；不是完整 2218 Elo Ataraxos。  
**参照条件：** Phase 9 的线性 ranker 与公开 value-head 1-ply 是 model-access 参照，不是纯规则提交结果。

---

## 总表

| 阶段 | 内容 | 关键结果 |
|---|---|---|
| Phase 10 | 修正 `target_type=-1` 标签 bug；重新做败局与 2-ply 归因 | BOMB 统计作废；修正后最差 25 步 0–1 个真 BOMB；单步 teacher value 归因噪声大（1-ply/2-ply top25 仅重合 4/25） |
| Phase 11 | 纯规则/可解释 2-ply 规则搜索：top2、safety、2-ply 等 | 无规则超过 baseline；v1 safety1_def05 仍是最强纯规则；dev .250 / holdout .225 |
| Phase 12 | 规则 vs Phase9 vs value-head 跨水平对照；旗/领先结构 | 先得到“值加权防守”结论；随后 Phase 13 发现该物质数据被 wipeout 终局旗清理污染 |
| Phase 13 | 重大纠错 + clean 对照 + 新规则实验 | 撤回 Phase 12 的“每次被吃价值”结论；真正差异是我方攻击损失与领先局收尾/旗胜；rescue/safety/领先冲旗均未改善 |

---

## 当前最强结果

| 条件 | 结果 | 条件性质 |
|---|---|---|
| 纯规则 v1 safety1_def05 | dev10 .250；holdout30 **.225** | 无训练、无网络 |
| Phase 9 线性 on-policy ranker | **.325**（18–3–39） | model-access（teacher Q/on-policy） |
| 公开 value head 1-ply | **.583** | model-access |
| 完整 Ataraxos（含 search/belief） | 未本地精确复现 | 不在此结果范围 |

---

## 后续已确认的重点

1. **攻击纪律**：规则自己 −16.3/局，value-head −9.0；减少我方打亏攻击。
2. **收尾/领先转化**：领先 ≥10 后的胜率 30.8% vs value-head 64.4%；规则旗胜 0/5 vs 14/33。
3. **旗/终局结构**：value-head 旗胜均发生在 material≥0；规则 5 胜全为 wipeout。
4. **不要继续**：top2 丢失、静止子/每次被吃价值、全局 safety 或高价值 rescue；这些已被证伪或无区分度。
5. **指标注意**：material 合计会被 wipeout 终局旗清理污染；后续用不含旗值、且最好区分可动子/有效攻击力的指标。

---

## 详细报告

- [Phase 10](phase10/REPORT.md) — 标签纠错、Phase 9 败局结构、对手双视角
- [Phase 11](phase11/REPORT.md) / [Phase 11 深挖](phase11/DEEP_ANALYSIS.md) — top2、2-ply、safety/rescue 等规则实验
- [Phase 12](phase12/REPORT.md) — 跨水平对照（注意顶部纠错 banner）
- [Phase 13](phase13/REPORT.md) — 终局旗清理纠错、clean 数据、领先转化
- [CORRECTIONS.md](CORRECTIONS.md) — 所有撤回/纠错汇总
