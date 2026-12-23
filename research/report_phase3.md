# 后续分析：是对手太强/会变招，还是新策略其实有用？

**问题**（2026-12-23）：phase-2 的两个候选补丁在 fresh final2 上没有超过 baseline 的胜率。有没有可能它们其实有用，只是 Ataraxos 太强、并且“及时换策略”把新策略的收益抵消了？

**一句话回答：** “对手太强”是事实；“对手跨局适应/换策略”在我们本地评测里**不成立**（固定 EMA 策略，无学习、无记忆更新）；新策略也**没有显示为被隐藏的强策略**——safety1 与 v1 的直接对决为 18W4D18L（score .500），只在防守端有效但同时在进攻端变差；search 对 v1_openbook 有 57.5% 的小幅方向性优势，但不显著，且对 Ataraxos 反而不如 v1。另外观察到“领先也守不住”的强对抗性：这可解释为什么局部改进不转化为胜利，但不是“对手因你换策略而换招”。

---

## 1. Ataraxos 有没有“及时换策略”？

**没有跨局学习或对手模型更新；它是有固定权重的策略网络。** 证据来自实际加载与调用的代码：

- [study/arena.py](study/arena.py) `85–118` 的 `AtaraxosPolicyAgent`：`__init__` 只加载一次 EMA `model42400.pthm`；`act(env)` 在 `@torch.inference_mode()` + `eval_mode(self.model)` 下，把 `env.current_infostate_tensor`、`current_piece_ids`、`current_legal_action_mask` 送进 `forward_main`，然后从 Categorical 分布采样。**没有 optimizer、没有 buffer、没有对手模型、没有条件标签、没有按局更新的状态。**
- 所有 final2 对局都使用同一个 checkpoint（records 里 `opponent` 全是 `ataraxos_ema_policy`）；它不知道这一局挑战者是 v1、safety1 还是 search，也不知道候选的“策略名称”。
- 它确实会**按当前局面和动作历史作出不同反应**：infostate 带 `plane_history_len=32`、`move_memory=86`，所以会看到我们最近怎么走，并据此选择不同动作。但这是**正常的每一步条件响应**，不是“挨打后学会了新对手的弱点”。任何固定策略都会如此。
- 若对手真的“越打越会”，应该看到后段胜率下降。按 pair 编号块看 final2（20 对=40 局；pair 顺序不是严格时间序，但足以看趋势）：

| 条件 | 前 10 对 score | 后 10 对 score |
|---|---:|---:|
| v1_openbook | .300 | .275 |
| search_openbook | .200 | .225 |
| v1_generic | .000 | .050 |
| v1_safety1 | .000 | .000 |

没有“后段变差”的迹象。更关键的是：为了让“换策略”解释得通，必须存在一个“对手不变招时能赢”的反事实；我们直接做了下面这种不依赖对手变招的检验。

---

## 2. “对手太强”有多强？

**是，强得多。** 我们的本地对手还只是 policy-only（无搜索、无 57.1M belief 网络、无 test-time search）：

- phase-1 中给 oracle 真实隐藏类型（信息上界）也只有 **7–0–53 = 11.7%**；这是同一个 1-ply 评分规则被信息约束住后的天花板；即使把 oracle-regret 打到 0，也还是 7–53。
- fresh final2 的最好合法条件 v1_openbook 是 11–1–28 = **28.7%**；v1_generic 仅 **2.5%**。
- phase-1 + final2 合计 100 局，v1_openbook 18W3D79L ≈ **19.5%**，v1_generic 4W0D96L = **4.0%**；离 50% 很远。
- 相同启发式 vs random 可到约 96%（phase-1 的 `llm_generic vs random` 56–3–1），说明不是完全不会下，而是 Ataraxos 的强度远高于简单基线。

所以“对手太强”是**总体胜率低**的主要原因；但它不能解释“候选为什么没有超过在同一局面下的 v1 baseline”。两者面对同一个冻结对手、同一组 20 对 setup；这是同场配对的比较。

---

## 3. 新策略到底有没有用：直接让候选 vs v1 打

如果新策略“其实有用，只是被对手化解”，那么在**双方都不再是 Ataraxos、只比较候选与 v1** 的直接对决里，候选应该能赢 v1。我们在同一批 final2 20 对、相同 pairing/种子、同规则下做了 40 局对决（不加载 Ataraxos 模型）：

| 直接对决（40 局：换色配对） | W–D–L | score | pair-bootstrap 95% CI | sign-flip p |
|---|---:|---:|---|---:|
| v1_safety1 vs v1_generic | 18–4–18 | **.500** | [.338, .650] | 1.000 |
| search_openbook vs v1_openbook | 20–6–14 | **.575** | [.388, .750] | .514 |

**读法：**

- **safety1 完全打平**。它没有“被对手隐藏的硬实力”：在同样 1-ply 规则、同样信息下换成 v1 也赢不了一半以上的 pair。它对 Ataraxos 的 0/40 和 v1_generic 的 1/40 的差别不是“对手换招”；就是在同一个强敌面前，双方都输。
- **search_openbook 有 +7.5pp 的方向性优势，但不显著**：40 局中 20W6D14L，pair-bootstrap CI [.388, .750]；p=.514。它可能有一点用，但证据很弱。更重要的是，它在 Ataraxos 上为 8W1D31L = .212 vs v1_openbook .287（−7.5pp，95% CI [−.225,.05]）：**直接对决里的小幅“有用”没有传导到 Ataraxos**。这更像 matchup/方差，不是对手换了策略。
- 两个 95% CI 都很宽：40 局不足以排除“小变化”。但**没有证据支持“大而确定的隐藏收益被对手适应该抵消”**。

---

## 4. 新策略在 final2 里真的生效了吗？机制指标

对 final2 160 局做了逐 ply 重放（真值只做事后统计；脚本 [phase3/final2_replay_metrics.py](phase3/final2_replay_metrics.py)，结果 [summary.json](phase3/final2_metrics/summary.json)），比较候选−baseline 的配对差值（bootstrap 10k，95% CI）：

| 指标（每局 mean，候选 − baseline） | v1_safety1 − v1_generic | search_openbook − v1_openbook |
|---|---:|---:|
| final material diff（越高越好） | **+4.68** [−0.48, +10.0] | −1.89 [−14.1, +10.9] |
| 曾领先 ≥+5 的局数 | −0.075 | −0.025 |
| 领先≥+5 后赢的局数 | −0.025 | −0.075 |
| 对手攻击成功次数/局 | **−2.35** [−3.83, −0.90] | −1.80 [−3.70, +0.13] |
| 对手攻击胜率 | **−7.9pp** [−11.7, −4.7] | −3.6pp [−7.8, +0.7] |
| 我方攻击失败次数/局 | **+1.73** [+0.55, +2.98] | **+2.15** [+1.23, +3.13] |
| 我方攻击胜率 | **−5.7pp** [−8.5, −3.1] | **−10.5pp** [−14.7, −5.9] |
| 高价值损失总数/局 | +0.18 [−0.43, +0.75] | +0.43 [−0.55, +1.35] |

（原始条件均值：v1_generic final diff −34.84、safety1 −30.16、v1_openbook −3.79、search −5.68；对手攻击胜率分别为 70.7%、63.4%、77.2%、73.6%。）

**这里确实有“新策略局部有用”的证据，但要看成对：**

- **safety1 的防守端确实起效**：对手攻击次数 21.05→19.75/局，胜率 70.7%→63.4%，对手攻来的 Major+ 损失 106→82，final material 差 +4.7 分。这不是幻觉。
- **但它同时破坏了自己的进攻**：我方攻击失败 +1.73/局，胜率 47.5%→42.5%，own-attack hidden 高损 101→116、visible 31→47，领先局从 34→31，没换来一场胜利。所以净战力与 v1 完全打平（第 3 节的 .500 对决）。这不是“被对手掐掉的收益”，而是**收益与代价相互抵消**。
- **search 的“改进”更像进攻代偿**：我方攻击成功次数略增，但攻击胜率 −10.5pp（显著）、攻击失败 +2.15/局，hidden 高损 16→30，final diff 反而略差。它没有展示出“更强评估”的净优势。

**“对手太强”可以解释为什么这些 +4.7 material 没有变成胜势**：这些对局的整体最终 material 仍然是 −30（safety1）/−4 到 −35，领先也没有被转化；但**不能把“逐局都没转化成 wins”说成 Ataraxos 对你的新策略做了反制**，因为它的应对是固定的（第 1 节），而且直接对决给出的净强度不支持“新策略更强”。

---

## 5. 还有一个更朴素的解释：转化与方差

- 所有条件都有“领先不保”：final2 中 v1_generic 34/40 曾领先≥5，却只有 1 胜；v1_safety1 31/40 领先，0 胜；v1_openbook 37/40 领先，11 胜；search 36/40 领先，8 胜。这是**得分机会无法变成 flag capture**（phase-1 里 17 胜全是偷旗，81 次被偷旗有 70 次是 MINER），不是“新策略一领先，对手就换招”。
- **样本很小，而且 scenario 方差大**：phase-1 的 v1_openbook 只有 13.3%，final2 同一代码是 28.7%；合并 100 局是 19.5%。把 screen（.20 vs .15）和 final2（.212 vs .287）合起来，search vs v1_openbook 反而是 .208 vs .242。`safety1` 分半验证 3W1D（60 局）→ 0W（40 局）。这更像**小样本回归均值 + setup 抽样方差**，而不是“对手渐渐适应”。
- 所以这轮对“对手太强/会变招”的更新是：**对手固定且强；没有换招的证据。** 若说“策略有用”，最严格的说法只能是“safety1 在防守端有可测的局部改善，但被进攻端代价抵消；search 对 v1 有一个不显著的小优势，对 Ataraxos 未复现。”

---

## 6. 若要真正区分“对手太强”与“新策略没用”

1. 给对手加一个**真正的可适应版本**（例如用我们的对局在线微调，或为每个候选单独做 PPO 小步更新），才能做“对手适应”的因果实验；这已超出当前本地可合法复现的 Ataraxos 环境。
2. 用**直接对决**作为“策略是否有用”的主指标，而不是只看 vs Ataraxos 的胜率；目前 safety1 打平、search 有弱优势。
3. 把 H2（MINER 旗防）实现后再做同一组“直接对决 + vs Ataraxos”双测试，并在更大样本上报告 CI。
4. 如果要检验“新策略在强敌面前也可验证”，可以给双方都加上相同的信息/搜索预算，而不是只做“候选 vs Ataraxos”。

---

## 7. 产物

- [phase3/duel_eval.py](phase3/duel_eval.py)、[phase3/run_duels.sh](phase3/run_duels.sh)、[phase3/duels/report.md](phase3/duels/report.md) — 直接对决，共 80 局（两组各 40 局）。
- [phase3/final2_replay_metrics.py](phase3/final2_replay_metrics.py)、[phase3/final2_metrics/summary.json](phase3/final2_metrics/summary.json)、[games.json](phase3/final2_metrics/games.json) — final2 160 局机制重放。
- 复现：`bash phase3/run_duels.sh`、`bash phase3/run_final2_replay_metrics.sh`。
