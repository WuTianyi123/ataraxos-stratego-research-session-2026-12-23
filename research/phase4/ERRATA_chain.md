# Lead 复核更正（phase4，2026-12-23 19:25）

`replay_win_theory.py` 初版把 `streak_atk = actions[s0:s1+1]`（整段双方动作）当成了同一枚子的连续攻击，
因此 THEORY_OF_VICTORY.md 初稿里的“链均长 2.94、杀 1.94、33/33 visible”与 structures.json 的
`streak_kills` / `streak_hidden_targets` 都是 inflated 的错误统计。

用 `streak_len`（它本身是对的：pacts 的尾部连续攻击个数）配合 attacks 的 pid 过滤，从 structures.json 重算：

- 17 局突破链：62 次攻击（含 17 次吃旗），45 次非旗击杀；均长 3.65 次攻击；链长 [1:2, 2:4, 3:5, 5:4, 7:1, 10:1]，最长 10（oracle p0014_A）。
- 62 次中 61 次目标 hidden；45 次非旗击杀中 44 次 hidden。
- 14/17 由 Colonel/General/Marshal 连杀，10/17 为 Colonel 连杀 —— 这两项不受影响。

这是“突破链”更关键的修正：胜局不是打 revealed 的弱子，而是高子在对 hidden 目标的连续成功攻击中形成 momentum
（openbook 拥有 exact belief，因此不是盲；generic 是概率性高风险）。已同步改 THEORY_OF_VICTORY.md 和脚本。
