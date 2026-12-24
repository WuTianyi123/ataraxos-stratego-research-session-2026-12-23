# Phase 11：不用神经网络，只用可解释规则——top2 安全与 2-ply 规则搜索

**日期：** 2026-12-24  
**约束：** 不训练神经网络；程序是可解释的规则/评分，不使用 value head 或对手 policy 来做决策。  
**前作：** Phase 10 的纠错与败局分析。

---

## 1. 起点：Phase 5 的最强纯规则基线

Phase 5 的最佳无网络纯规则是 v1 评分器 + `safety=1.0, defense=0.5`（openbook T2 setup 池）：

- dev10：5 胜 0 平 15 负，score **.250**
- holdout30：13 胜 1 平 46 负，score **.225**

本次先确认：用 v1 `HeuristicAgent` 直接重跑 dev10，结果完全复现 5–0–15（.250）。因此后续规则必须以这个 v1 基线为对照，而不是 v2/v3 的 belief/评分路径。

（附带发现：v2/v3 的 agent 即使 `feature_preset="v1"` 也不是 v1 的逐位等价实现，dev10 只有 .150；因此不能用它来判断一条 v1 规则是否有用。）

---

## 2. 本轮规则试验

### 2.1 规则：top-2 非攻击移动的额外暴露惩罚

解释：对于 GENERAL/MARSHAL 的**非攻击**移动，计算公开信息下目标格下一回合被对手将死的概率（含 hidden belief 和敌方 SCOUT 视线）；如果移动后暴露概率相对出发格上升，就额外扣分。这直接对应 Phase 5/10 的“高子非攻击移动进入危险位置”假设。

实现：`study/agents/heuristic_v5.py` 的 `HeuristicV5Agent`；无网络、无训练，新增两个显式可解释权重 `top2_extra_safety`、`top2_abs_exposure`。

| 变体（均在 v1 safety1_def05 上） | dev10 W–D–L | dev score |
|---|---:|---:|
| v1 基线（safety=1, defense=.5） | 5–0–15 | .250 |
| + top2 extra safety 0.25 | 5–0–15 | .250 |
| + top2 extra safety 0.5 | 5–0–15 | .250 |
| + top2 extra safety 1.0 | 4–0–16 | **.200** |
| + defense=1.0（不加上面的 top2） | 5–0–15 | .250 |

**结果：没有改善。** 0.25/0.5 不改变胜负；1.0 反而变差。这个结果与 Phase 10 的发现一致：单步 teacher value 的“高子非攻击最差步”并不一定是真正的败因；把即时暴露惩罚加大只会让程序变保守。

### 2.2 规则：2-ply 规则搜索（不训练网络）

在 v1 评分基础上，对 top-K 候选扩展一步：用规则模拟对手的“最佳即时物质回应”（可捕获我方旗则按终局），然后用 2-ply 叶值替换原来的 1-ply 物质项。使用 v1 safety1_def05 权重；`SearchAgent` 的 `top_k=8, n_worlds=16, search_weight=1.0`。

| 变体 | dev10 W–D–L | dev score |
|---|---:|---:|
| v1 safety1_def05（1-ply） | 5–0–15 | .250 |
| **2-ply SearchAgent（material-reply opponent model）** | **4–0–16** | **.200** |

**结果：更差。** 这不等于“2-ply 无用”，而是当前离线可得的 **对手回应模型太弱**：它只做“最佳即时物质捕获”，不会模拟 Ataraxos 的旗防/位置/关门策略；叶值仍是物质为主，不能代表真实的长期价值。

---

## 3. 结论

1. **这两条直觉上最合理的 v1 规则都没有超过 .225 的纯规则基线。**  
   top2 额外安全只是把保守性加大；2-ply + 物质贪心对手模型也没有转化成胜率。
2. **纯规则的上限可能就在 .22–.25 附近；要提升需要更强的规则评估/搜索，而不是继续加单步惩罚项。**
3. Phase 10 的修正仍然关键：之前“hidden BOMB 主导”是标签 bug；本轮没有为了那个错误结论继续堆 BOMB 规则。
4. 目前在线最好的程序仍是 Phase 9 的 **.325**，但它是 on-policy 微调后的线性 ranker，使用了公开 value head 作为训练 teacher；纯规则仍是 .225。两者条件不同，不能混为一条“纯程序”结论。

---

## 4. 下一步（仍然不使用神经网络）

可行的可解释路线，按优先级：

1. **2-ply 搜索换成更强的规则对手模型**  
   不用材料贪心，而是显式规则：
   - 能拿旗则拿旗；
   - 否则优先吃我方最高价值/最关键棋子；
   - 否则优先靠近/保护自己的旗；
   - 然后才是物质。  
   这比“材料贪心”更接近 Ataraxos 的关门风格，且完全可解释。

2. **叶评估用完整 v1 位置/安全/旗防评分，而不是只看 material**  
   当前 SearchAgent 的叶值主要是 material；把 v1 的 safety/defense/flag/advance 在叶节点重新计算，搜索才可能学会“高子不能只看眼前物质”。

3. **旗防/关门专项规则**  
   Phase 9 的 39 负局中 10 个 flag capture，且 38/39 最后一步由对手落子。添加显式规则：敌 MINER/跑旗子进入我方旗区时优先处理；优势时不要移动最后旗卫；旗被威胁时用低子挡/换而不是让高子离开。先用 dev10 检验，再 holdout。

4. **规则归纳（非神经网络）**  
   若允许使用非神经网络的规则归纳，可以用 shallow decision tree/case table 从对手动作中提取“何时攻击/何时守旗”的 if-then 规则；但这是规则学习，不是纯手写，需要单列条件。

5. **样本量**  
   dev10 只有 20 局；本轮多次看到 .250→.200 的波动。后续规则筛选至少用 dev20/40 局或 K 折，避免把 20 局噪声当成结论。

---

## 5. 文件

- 规则实现：`study/agents/heuristic_v5.py`
- 运行器：`scripts_new/run_rule_v5.py`、`scripts_new/run_rule_search.py`
- 结果：
  - `experiments/new/rule_v1_dev_safety1def05.jsonl`
  - `experiments/new/rule_v5_dev_base.jsonl`
  - `experiments/new/rule_v5_dev_t2d025.jsonl` / `t2d05` / `t2d1`
  - `experiments/new/rule_v5_dev_def1.jsonl`
  - `experiments/new/rule_search_s1d05_dev.jsonl`
- Phase 10 纠错报告：`phase10/REPORT.md`

*本轮没有训练任何神经网络。所有规则权重是人为设定的；agent 在部署时只用公开状态/公开 setup 池（openbook T2）和 hand-crafted 评分。*
