# Ataraxos 官方引擎编译与 Smoke Test 记录

> 状态：✅ **成功**（2026-12-23，Windows 11 + WSL2 Debian 12，RTX 2060 6GB / sm_75）
> 官方源码**未打任何 patch**；官方 CUDA/pybind 扩展一次编译通过并完成 EMA 权重加载、env step 与完整一局 smoke。

## 0. 结论速览（TL;DR）

| 项目 | 结果 |
|---|---|
| 扩展产物 | `repos/ataraxos/build/pystratego.cpython-311-x86_64-linux-gnu.so`（10,386,008 B，约 9.9 MiB） |
| 编译配置 | CUDA 12.4.99 nvcc + g++ 12.2.0 + torch 2.4.1+cu124 + pybind11 2.14.0 dev1 |
| 耗时 | CMake configure 47.0 s + ninja 编译链接 513.1 s（8m33s，-j4）≈ **9 分 20 秒** |
| 源码 patch | **无**（0 处修改）；编译 log 中 0 个 error |
| import | `from pyengine.utils import get_pystratego; p = get_pystratego()` 成功（NUM_ACTIONS=1800, NUM_BOARD_STATE_CHANNELS=355） |
| EMA 权重 | `model42400.pthm` → `TransformerRL`，14,776,323 参数，全 float32；同时载入 `ema_arrangements42400.pkl`（2 × 1000 条 40 字符 arrangement string） |
| env | `load_env(pthm, num_envs=1)` → full_info=0, move_memory=86, max_num_moves=4000, max_num_moves_between_attacks=200, traj_len_per_player=101；obs (1,441,10,10) float32, action_dim 1800 |
| 最小 smoke | reset → 6 个合法动作 → forward → action=338（合法, src/dst=38/48）→ apply → num_moves 0→1, player 0→1 ✅ |
| batch=1 forward 开销 | 10 次平均 **8.0–12.2 ms**（三次测量），中位 7.5–12.6 ms；**首次** forward ≈ 0.73–0.86 s（CUDA/JIT 预热） |
| 显存 | `torch.cuda.max_memory_allocated` = **70.6 MiB**，reserved 298.0 MiB（6 GB 卡完全够用） |
| 完整一局 | 3117 plies，terminal=True，**flag_capture** 终结，reward_pl0=1.0，66.7 s（≈21 ms/step 含状态提取） |
| 交叉验证 | Lead：`tests.test_pretrained_loading...test_pthw_outputs_match` 通过；arena smoke（random vs EMA，1 pair）random 两局皆负（7.0s / 14.8s，max_mem 173MB） |

最常用的三条命令（在 Windows PowerShell 里）：

```powershell
# 1) 编译（configure + ninja；脚本内部已经设置好 PATH / PYTHONPATH）
wsl -- bash /mnt/e/project/双陆棋研究/scripts/build_ataraxos.sh all

# 2) 最小 smoke + 10 次 forward benchmark
wsl -- bash /mnt/e/project/双陆棋研究/env/run_smoke_test.sh

# 3) 完整一局（sampled policy，最多 4100 步）
wsl -- bash /mnt/e/project/双陆棋研究/env/run_smoke_test.sh --play-game --max-game-steps 4100
```

---

## 1. 实际环境（复用已有环境，没有重装 torch）

- WSL2 Debian 12 (bookworm)，kernel `5.15.167.4-microsoft-standard-WSL2`，16 逻辑 CPU（AMD Ryzen 7 4800H），15.7 GB RAM，`/mnt/e` 剩余 ~159 GB。
- GPU：**NVIDIA GeForce RTX 2060 6144 MiB**，driver 581.57（nvidia-smi 显示 driver-level CUDA 13.0），compute capability **7.5**。
- Python 3.11.9：`/home/wutianyi/micromamba/envs/torch/bin/python`
  - torch 2.4.1+cu124，`torch.cuda.is_available() == True`，`torch._C._GLIBCXX_USE_CXX11_ABI == False`
  - torch.cuda.get_arch_list() 含 sm_75
  - 依赖：numpy 1.26.4（Lead 从 2.2.4 降级修正）、wandb 0.16.1（Lead 后装）、einops 0.8.0、scipy 1.15.2、tabulate 0.10.0、typeguard 4.7.0、pynvml 13.0.1
- CUDA toolkit 12.4：`/usr/local/cuda/bin/nvcc`，V12.4.99；host compiler g++ 12.2.0。
- cmake 3.31.0 来自 torch env（`/home/wutianyi/micromamba/envs/torch/bin/cmake`，在 PATH 中排在 `~/venvs/ataraxos/bin` 之前）；ninja 1.11.1。
- 仓库自带 pybind11 子模块：`repos/ataraxos/pybind11`，版本 v2.14.0 dev1，未改动。
- 完整快照见 `env/logs/system_info.log`。

**与官方 environment.yml 的差异**（官方要求 CUDA 11.8 / torch 2.5.1 / python 3.11）：实际用 CUDA 12.4 + torch 2.4.1，**未做任何源码修改即可编译与运行**；ABI 一致（False），`get_pybind_flags.py` 输出的 `_PYBIND11_*` flags 也与该 Python 匹配（`_gcc / _libstdcpp / _cxxabi1011`）。

---

## 2. 构建（可复现）

### 2.1 脚本

`scripts/build_ataraxos.sh`（完整内容见文件）：

```bash
export PATH=/home/wutianyi/micromamba/envs/torch/bin:/home/wutianyi/venvs/ataraxos/bin:/usr/local/cuda/bin:$PATH
cd /mnt/e/project/双陆棋研究/repos/ataraxos

cmake -S . -B build -G Ninja \
  -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_CUDA_ARCHITECTURES=75 \
  -DCMAKE_CUDA_COMPILER=/usr/local/cuda/bin/nvcc

ninja -C build -j 4   # JOBS 可用环境变量改；16 线程但只有 16GB 内存，建议 <=4 防 OOM
```

- 运行方式：`wsl -- bash /mnt/e/project/双陆棋研究/scripts/build_ataraxos.sh {configure|build|all}`。
- 日志自动 tee 到 `env/logs/cmake_configure.log` / `env/logs/build_ninja.log`。
- 从零重建：`rm -rf repos/ataraxos/build` 后跑 `all`（本次是新建 build 目录直接编的）。

### 2.2 实际耗时 / 内存 / 结果

| 阶段 | 耗时 | 证据 |
|---|---:|---|
| CMake configure | **47.0 s**（+ generate 0.6 s） | `env/logs/cmake_configure.log` 的 `Configuring done (47.0s)` |
| ninja 编译+链接（24 edges） | **513.1 s**（8m33s） | `repos/ataraxos/build/.ninja_log`：min start 106 ms → max end 513159 ms；`env/logs/ninja_timing.log` |
| 合计 | ≈ **9m20s**（15:43 → 15:52:29） | 文件 mtime：cmake_configure.log 15:43:50，.so 15:52:29 |

- 并行度 **-j4**。编译时采样 `free -m`：total 15678 MiB / used 2846 MiB（4 个 g++ ≈0.6 GB 各 + 该时刻 1 个 cicc ≈1.5 GB），未 OOM。16 线程空闲但内存只有 16GB，**不建议 -j8**（没试）。
- 最慢编译单元（n=24，秒）：util.cu 155.8、action_kernels.cu 141.2、stratego.cu 140.2、infostate_kernels.cu 140.1、board_kernels.cu 139.1、game_saver.cu 124.8、chase_state.cu 117.9、env_state.cu 116.9、twosquare_state.cu 116.4、stratego_board.cu 115.5；`pystratego*.so` 链接 18.7 s（pybind11 打开 LTO，lto-wrapper 串行 6 个 LTRANS 警告属正常）。
- `build/` 共 267 MB（含 object / 7 个静态库 / .so）。全仓库只有一个 `pystratego*.so`：`build/pystratego.cpython-311-x86_64-linux-gnu.so`（`get_pystratego()` 用 `rglob` 取第一个命中，稳定）。
- 编译 log：**0 error、0 FAILED**（`grep -ci error` = 0）。警告仅为 torch 头文件里的 `-Wunused-parameter`、源码里的 `-Wsign-compare` / `-Wmaybe-uninitialized`（chase_state 拷贝，官方原样），无碍。
- 无源码 patch（repo 解压后没有 .git，直接用原始文件编译）。

### 2.3 configure 阶段的正常警告 / 关键行

- `-- pybind11 v2.14.0 dev1`，`-- Found CUDA: /usr/local/cuda (found version "12.4")`，`-- Found Torch: .../torch/lib/libtorch.so`
- `-- USE_CUDNN is set to 0. Compiling without cuDNN support`（官方 CMakeLists 写死 `USE_CUDNN 1` 但 torch 2.4 的 caffe2 检测为 0；模型用 torch SDPA，不需 cuDNN，无影响）
- `CMake Warning ... static library kineto_LIBRARY-NOTFOUND not found`（torch 2.4 的 TorchConfig 警告，无害）
- `-- Autodetected CUDA architecture(s): 7.5` / `-- Added CUDA NVCC flags for: -gencode;arch=compute_75,code=sm_75`（TorchConfig 打印的；**注意：这些 flags 随后被官方 CMakeLists 的 `set(CMAKE_CUDA_FLAGS "${COMPILATION_FLAGS}")` 清掉**，见下）

### 2.4 ⚠️ 重要发现：`-DCMAKE_CUDA_ARCHITECTURES=75` 实际未生效（嵌入的是 sm_52 PTX，运行时 JIT）

官方 `CMakeLists.txt` 在 `find_package(Torch)` 之后：

```cmake
set(CUDA_NVCC_FLAGS " ")
set(CMAKE_CUDA_FLAGS "${COMPILATION_FLAGS}")   # 只剩 -fPIC -g -O3 -fopenmp -Wall -Wextra -Wfatal-errors
```

这会丢掉 CMake/TorchConfig 的 `-gencode`。证据：

- `ninja -t commands` 里的 nvcc 命令行**没有任何 `-gencode/-arch` flag**（`env/logs/nvcc_command.log`）。
- `cuobjdump --list-elf/--list-ptx build/pystratego*.so` 全是 **sm_52 cubin + sm_52 PTX**（`env/logs/embedded_arch.log`）。
- 在 sm_75 上运行靠 CUDA 驱动把 sm_52 PTX **JIT 成 sm_75**（这解释了首次 forward 0.73–0.86 s 的预热；之后 8–12 ms）。功能完全正常（smoke、Lead 的 unit test、arena 均通过），CUDA cache 会存 JIT 结果。

**本次未为此重新编译**（避免改变已验证的 .so / 拖延）。若以后想原生 sm_75（去掉首次 JIT、可能略快），二选一（都需重编 ~9 分钟，且需重跑 smoke）：
1. 不改源码：在 `nvcc` 前设 `NVCC_PREPEND_FLAGS='-gencode=arch=compute_75,code=sm_75'`（nvcc 环境变量）后 clean rebuild；或
2. 给官方 CMakeLists 打最小 patch，在 `set(CMAKE_CUDA_FLAGS ...)` 处追加 `-gencode=arch=compute_75,code=sm_75`。

---

## 3. import 验证

脚本：`env/logs/verify_import.sh` + `env/logs/verify_import.py`；log：`env/logs/verify_import.log`。

```bash
export PYTHONPATH=/mnt/e/project/双陆棋研究/repos/ataraxos
export PATH=/home/wutianyi/micromamba/envs/torch/bin:/usr/local/cuda/bin:$PATH
python env/logs/verify_import.py
```

关键输出：

```
pystratego loaded from: /mnt/e/project/双陆棋研究/repos/ataraxos/build/pystratego.cpython-311-x86_64-linux-gnu.so
NUM_ACTIONS: 1800
NUM_PIECE_TYPES: 14
NUM_BOARD_STATE_CHANNELS: 355
has StrategoRolloutBuffer: True
has PieceArrangementGenerator: True
```

- 初次 import 失败点：`pyengine.utils.__init__` → `multi_counter` → `import wandb`，当时 torch env 缺 `wandb`。Lead 随后装了 `wandb==0.16.1` 并把 numpy 固定到 `1.26.4`，之后**无需任何 shim**：`from pyengine.utils import get_pystratego` 直接成功（`env/logs/check_env_after.log`）。
- 我们的 `verify_import.py` / `smoke_test_ataraxos.py` 仍保留“wandb 缺失时注入 no-op 模块”的兜底（有 wandb 时 `wandb_shim_installed=False`，不生效）。
- 没做 `pip install -e .`：统一用 `PYTHONPATH=repos/ataraxos` 即可。

---

## 4. Smoke Test（官方 EMA 权重）

脚本：`env/smoke_test_ataraxos.py`；runner：`env/run_smoke_test.sh`。
日志：`env/logs/smoke_test.log`（最终：含完整一局）、`env/logs/smoke_test_basic.log`（最小 smoke + benchmark）。

### 4.1 载入方式（全部走官方 loader）

```python
PTHM = ".../repos/ataraxos/pretrained/final_run/model42400.pthm"
model, arr = load_rl_model(PTHM)       # 命中 pretrained 分支 -> load_pretrained_rl_model
                                       # pthm => EMA，同时载入 ema_arrangements42400.pkl
env = load_env(PTHM, num_envs=1)       # 读 pretrained/final_run/train.log
env.change_reset_behavior_to_random_initial_arrangement([list(arr[0]), list(arr[1])])
env.reset()
```

- `load_rl_model` 的 pretrained 分支：`TransformerRL`，`PRETRAINED_RL_CONFIG`（depth 8, n_head 8, embed_dim 384, plane_history_len 32, use_* 特征全开），14,776,323 参数，**dtype 全 torch.float32**；加载 0.82 s。`arr == pickle.load(ema_arrangements42400.pkl)` 已 assert 相等（2 个 list × 1000 条 × 40 字符）。
- `load_env` 读 `train.log`：`full_info=0, barrage=0, move_memory=86, max_num_moves=4000, traj_len_per_player=101`；`max_num_moves_between_attacks` 未在 train.log 中出现，Stratego 默认 **200**（与官方 eval 路径一致）。env 创建 0.29 s。
  - `num_row = max(210, 101*2+2) = 210`，buffer = 210+86 = **296 rows × 1 env**；`obs_shape=(441,10,10)` = 355 board channels + 86 src/dst planes；`action_dim=1800`。
- reset 前后：先用 `change_reset_behavior_to_random_initial_arrangement` 把 reset behavior 换成 EMA arrangement 分布（`RANDOM_CUSTOM_INITIAL_ARRANGEMENT`，避免用到默认 JB classic 人写开局），再 `reset()`。
  - `load_env` 构造时默认 `RANDOM_JB_CLASSIC_BOARD`（会生成 89526 个初始化 board，0.12 s），这是官方 `load_env` 的默认行为，之后换成 EMA 1000 条 arrangement（0.004 s）。
- **注意**：`load_rl_model` 返回的 model 仍是 `training=True`（未自动 `.eval()`）；本模型 dropout=0，数值不受影响。正式 eval 建议 `with torch.no_grad(), utils.eval_mode(model):`。

### 4.2 最小闭环（`smoke_test_basic.log`）

```
[smoke] loaded EMA model in 0.82s; arrangements: 2 lists x 1000 strings x len 40
[smoke] model params=14,776,323 dtypes=['torch.float32'] training=True
[smoke] env created in 0.29s: num_envs=1 traj_len_per_player=101 move_memory=86 full_info=0 barrage=0 max_num_moves=4000 max_num_moves_between_attacks=200 obs_shape=(441, 10, 10) action_dim=1800 device=cuda:0
[smoke] reset: step=0 current_player=0 current_acting_player=0 num_moves=[0] ... is_terminal=[False]
[smoke] infostate shape=(1, 441, 10, 10) dtype=torch.float32 device=cuda:0
[smoke] piece_ids shape=(1, 10, 10) dtype=torch.uint8 range=[0,255]
[smoke] legal_action_mask shape=(1, 1800) dtype=torch.bool num_legal=6
[smoke] forward done in 0.7334s; action=[338] value=[[-0.9805217385292053, -1.6031053066253662, -0.8589321970939636]] log_prob=[-0.5599308013916016] logits_shape=(1, 1800)
[smoke] action_is_legal=[True]
[smoke] action abs coordinates (src,dst)=[(38, 48)]
[smoke] applied action: num_moves [0] -> [1] (acting player was 0, now current_player=1); is_terminal=[False] reward_pl0=[0.0]
```

- 合法的 6 个初始动作（红方第一手）；action=338 → src=38,dst=48（`pystratego.util.actions_to_abs_coordinates(action, player)`）。
- `env.apply_actions(action)` 接受 int32 `(num_envs,)`；apply 后 `num_moves` 0→1、`current_player` 0→1、不终局。
- value 形状 (1,3) 是 3-way categorical log-probs（`use_cat_vf`）；`action_log_probs` 是该状态下 1800 维 masked logits（不是 log-prob 标量，名字是官方的）。

### 4.3 性能（batch=1, RTX 2060）

| 测量 | 结果 |
|---|---|
| 第 1 次 forward（含 CUDA 预热 / PTX JIT） | 0.73–0.86 s |
| 之后 10 次 forward，run A（basic） | mean **0.0080 s**, median 0.0075, min 0.0064, max 0.0103 |
| 之后 10 次 forward，run B | mean 0.0103 s, median 0.0097, min 0.0084, max 0.0137 |
| 之后 10 次 forward，run C（最终） | mean **0.0122 s**, median 0.0126, min 0.0078, max 0.0141 |
| `torch.cuda.max_memory_allocated` | **73,979,904 B = 70.6 MiB**（三次一致） |
| `torch.cuda.max_memory_reserved` | 312,475,648 B = 298.0 MiB |
| forward 后 `memory_allocated` | 67.3 MiB |
| nvidia-smi（整卡） | total 6144 MiB；跑前 used ~1254 MiB → 跑后 ~1001 MiB（桌面/其它进程基线波动）；卡很空 |
| 完整一局（含状态提取 + 合法性断言 + forward + apply） | **0.021 s/step**（3117 步 66.7 s） |

（三次 benchmark 波动来自共享 GPU 上其他进程；量级 8–12 ms，可放心用 batch=1 对弈。Lead 的 arena smoke 也报告 max_mem 173MB。）

### 4.4 完整一局（`smoke_test.log`，`--play-game`）

```
[smoke] game step 100: num_moves=[100] since_last_attack=[69] has_legal_movement=[3] is_terminal=False
...
[smoke] game step 3100: num_moves=[3100] since_last_attack=[32] has_legal_movement=[3] is_terminal=False
[smoke] game loop: steps=3117 terminal=True num_moves=[3117] reward_pl0=[1.0] wall=66.7s (0.021s/step incl. feature extraction)
[smoke] termination flags: newly_terminal, gamelen_timeout, battle_timeout, kamikaze, flag_capture, wipe_out = [[True], [False], [False], [False], [1], [0]]
[smoke] OK
```

- 用模型采样策略双方自对弈（seed=0），3117 plies 后 **抢旗（flag_capture）终局**，pl0 胜（reward_pl0 = 1.0）。
- 说明：自对弈可以很长（之前 1500 步截断未见终局），做完整对局应设 `max_num_moves=4000`（官方 config）。按 21 ms/step，极限 4000 步约 85 s，可接受。
- 每一步都 assert 了 `legal_action_mask.gather(...).all()`。

### 4.5 可直接复用的最小调用

```python
import sys, torch
sys.path.insert(0, "/mnt/e/project/双陆棋研究/repos/ataraxos")
from pyengine.utils import get_pystratego
from pyengine.utils.loading import load_env, load_rl_model

pystratego = get_pystratego()
PTHM = "/mnt/e/project/双陆棋研究/repos/ataraxos/pretrained/final_run/model42400.pthm"
model, arr = load_rl_model(PTHM)                 # EMA 权重 + ema_arrangements
env = load_env(PTHM, num_envs=1)
env.change_reset_behavior_to_random_initial_arrangement([list(arr[0]), list(arr[1])])
env.reset()
with torch.no_grad():
    out = model(
        infostate_tensor=env.current_infostate_tensor,      # (N,441,10,10) float32 cuda
        piece_ids=env.current_piece_ids,                    # (N,10,10) uint8 cuda
        legal_action_mask=env.current_legal_action_mask,    # (N,1800) bool cuda
        num_moves=env.current_num_moves,                    # (N,) int32
        acting_player=env.current_acting_player,            # int 0/1 (legacy 模型未用)
    )
actions = out["action"]            # (N,) int32, sampled from legal mask
env.apply_actions(actions)         # 若 terminal，则 env.current_is_terminal 为 True
```

---

## 5. 踩坑 / 限制 / 注意

1. **`wandb` 必需**：`pyengine.utils` 在 import 时就会 `import wandb`（`multi_counter.py`）。初始 torch env 缺 wandb → 直接 `from pyengine.utils import get_pystratego` 就 ModuleNotFoundError。Lead 已装 `wandb==0.16.1` 并将 numpy 降为 1.26.4；现在裸 import 正常。若换环境，可用 `verify_import.py` 里的 no-op shim 或补装。
2. **`actions_to_abs_coordinates` 的 dtype 很苛刻**：要求 1-D `torch.int32` tensor + 普通 int player，传 int64 或 tensor player 会触发 pybind FATAL **abort 整个进程**（`env/logs/smoke_test_unbuffered.log` 记录了这次）：`FATAL [stratego.cu:2096] Action tensor must be of dtype torch.int32`。正确：`pystratego.util.actions_to_abs_coordinates(action.to(torch.int32), int(acting_player))`。`env.apply_actions` 同样要求 int32 `(num_envs,)` CUDA tensor。
3. **`load_rl_model` 返回的 model 仍 training=True**；dropout=0 所以数值一样，但正式 eval 用 `utils.eval_mode(model)` / `torch.no_grad()` 更规范。
4. **架构 flag 失效（见 2.4）**：当前 .so 是 sm_52 cubin + PTX，运行时 JIT（首次 forward 0.7s）。功能/性能均可用；如果要原生 sm_75 要重编。
5. **`-DCMAKE_CUDA_ARCHITECTURES=75` 只是建议值（已传）**；官方 CMakeLists 的 flag 重置是上游行为，未 patch。
6. **不要另装 torch 2.5.1**：环境已固定 torch 2.4.1+cu124；重装会牵动 numpy/ABI，目前组合已验证。
7. **`PYTHONPATH`**：没有 pip install；必须 `PYTHONPATH=/mnt/e/project/双陆棋研究/repos/ataraxos`（或 `sys.path` 加入）。`get_pystratego()` 从 repo root rglob 找 `pystratego*.so`。
8. **构建时 PATH**：`python` 必须解析到 torch env 的 python（CMake 会 execute_process `python get_pybind_flags.py` / `import torch`）；脚本显式 export PATH。
9. **时间**：configure ~47 s，编译 ~8.6 min（-j4）；增量用 ninja 即可。
10. **nvidia-smi 的显存 used 含其他进程**；测量模型显存请用 `torch.cuda.max_memory_allocated`（70.6 MiB）。
11. **完整对局不一定很快结束**：自对弈采样到 3117 plies 才 flag_capture；要留足 max_num_moves。
12. 未改 `study/`、`research/` 等他人文件；只动了 `scripts/build_ataraxos.sh`、`env/`、`repos/ataraxos/build/`。源码零 patch。

---

## 6. 日志与脚本索引（`env/` 下）

| 文件 | 内容 |
|---|---|
| `env/engine_build.md` | 本文件 |
| `env/smoke_test_ataraxos.py` | smoke 主脚本（load EMA → reset → forward → apply → bench → 可选整局） |
| `env/run_smoke_test.sh` | WSL runner（设置 PATH/PYTHONPATH，nvidia-smi before/after，tee 到 `logs/smoke_test.log`） |
| `env/logs/cmake_configure.log` | CMake configure 完整输出（60 行，含 47.0s） |
| `env/logs/build_ninja.log` | ninja 完整输出（10,506 行，24 edges，0 error；含 warning） |
| `env/logs/ninja_timing.log` | 从 .ninja_log 算出的编译耗时 + 最慢编译单元 |
| `env/logs/nvcc_command.log` / `embedded_arch.log` | 证明 nvcc 无 arch flag、.so 内是 sm_52 cubin+PTX |
| `env/logs/smoke_test.log` | **最终** smoke（含 benchmark + 3117 步完整一局） |
| `env/logs/smoke_test_basic.log` | 最小 smoke + benchmark（不含整局；forward mean 0.0080s） |
| `env/logs/smoke_test_unbuffered.log` | 定位 `actions_to_abs_coordinates` dtype FATAL 的失败 run（负例，不参与成功结论） |
| `env/logs/verify_import.log` | `get_pystratego()` + 常量验证 |
| `env/logs/system_info.log` | OS/CPU/内存/GPU/工具链版本快照 |
| `env/logs/check_env_after.log` | Lead 装好 wandb/numpy 后，无 shim 的裸 import 验证 |
| `env/logs/probe_toolchain.log` | 最初环境探测（版本、PATH、torch arch） |
| `env/logs/inspect_arrangements.log` | ema_arrangements pkl 结构（tuple 2×list[1000]×str[40]） |
| `env/logs/arena_smoke.log` | Lead 的 arena smoke 输出（random vs EMA） |
| 其它 `*.sh/*.py` | 探测/验证辅助：`probe_toolchain.sh`, `verify_import.{sh,py}`, `system_info.sh`, `ninja_timing.sh`, `show_nvcc_command.sh`, `check_embedded_arch.sh`, `check_env_after.sh`, `run_py.sh`, `inspect_arrangements.py`, `check_cmake_arch_logic.sh` |

相关（Lead 的）：`scripts/run_arena_smoke.sh`、`scripts/run_pretrained_unit_test.sh`、`scripts/wsl_install_wandb.sh`、`scripts/wsl_fix_numpy.sh`。
