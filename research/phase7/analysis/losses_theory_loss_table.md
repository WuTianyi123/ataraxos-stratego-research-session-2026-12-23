### theory (Phase 6 pure program)：逐局失败表（39 局）

| game | pair | c | 终局 | plies | v_start | v_min | v_last | 首次<0.5 | 首次<0.25 | top2_loss | mat_last | 失败签名 | 我方最大失分 | 对方回应最大失分 |
|---|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| p0000_B | 0 | 1 | flag_capture | 1179 | 0.52 | 0.00 | 0.00 | 15 | 239 | 363 | -28 | flag_capture / mat- / top2_lost / lt.25_100_300 | p233 COLONEL→13(h) -0.100 | p353 GENERAL→BOMB -0.195 |
| p0002_A | 2 | 0 | wipe_out | 690 | 0.52 | 0.00 | 0.00 | 8 | 86 | 62 | -20 | wipe_out / mat- / top2_lost / lt.25_by100 | p84 COLONEL→MAJOR -0.176 | p34 SCOUT→BOMB -0.050 |
| p0002_B | 2 | 1 | flag_capture | 267 | 0.52 | 0.00 | 0.00 | 5 | 147 | 237 | -18 | flag_capture / mat- / top2_lost / lt.25_100_300 | p115 SPY→BOMB -0.110 | p153 MAJOR→BOMB -0.298 |
| p0005_B | 5 | 1 | wipe_out | 529 | 0.51 | 0.00 | 0.00 | 3 | 497 | 183 | -14 | wipe_out / mat- / top2_lost / lt.25_300_600 | p499 LIEUTENANT→BOMB -0.056 | p165 SCOUT→BOMB -0.354 |
| p0006_A | 6 | 0 | wipe_out | 940 | 0.51 | 0.01 | 0.01 | 4 | 112 | 46 | -38 | wipe_out / mat- / top2_lost / lt.25_100_300 | p44 GENERAL→COLONEL(h) -0.122 | p110 MINER→BOMB -0.098 |
| p0007_A | 7 | 0 | wipe_out | 652 | 0.51 | 0.01 | 0.01 | 4 | 246 | 84 | -12 | wipe_out / mat- / top2_lost / lt.25_100_300 | p386 CAPTAIN→BOMB -0.106 | p584 LIEUTENANT→BOMB -0.328 |
| p0008_A | 8 | 0 | wipe_out | 178 | 0.51 | 0.00 | 0.00 | 6 | 52 | 174 | -34 | wipe_out / mat- / top2_lost / lt.25_by100 | p4 LIEUTENANT→MAJOR(h) -0.044 | p144 SPY→BOMB -0.300 |
| p0008_B | 8 | 1 | flag_capture | 329 | 0.51 | 0.00 | 0.00 | 41 | 101 | 123 | -28 | flag_capture / mat- / top2_lost / lt.25_100_300 | p93 MAJOR→SPY(h) -0.055 | p99 LIEUTENANT→BOMB -0.192 |
| p0009_A | 9 | 0 | wipe_out | 374 | 0.52 | 0.00 | 0.00 | 12 | 156 | 156 | -22 | wipe_out / mat- / top2_lost / lt.25_100_300 | p154 SCOUT→BOMB(h) -0.282 | p206 MARSHAL→BOMB -0.026 |
| p0009_B | 9 | 1 | flag_capture | 711 | 0.52 | 0.00 | 0.00 | 9 | 133 | 89 | -16 | flag_capture / mat- / top2_lost / lt.25_100_300 | p207 CAPTAIN→BOMB -0.110 | p131 CAPTAIN→BOMB -0.581 |
| p0010_A | 10 | 0 | wipe_out | 1208 | 0.53 | 0.00 | 0.00 | 6 | 128 | 888 | -10 | wipe_out / mat- / top2_lost / lt.25_100_300 | p38 LIEUTENANT→BOMB -0.107 | p74 MAJOR→BOMB -0.229 |
| p0011_A | 11 | 0 | wipe_out | 704 | 0.51 | 0.00 | 0.00 | 2 | 290 | 380 | -34 | wipe_out / mat- / top2_lost / lt.25_100_300 | p82 MAJOR→SCOUT(h) -0.131 | p288 SPY→BOMB -0.120 |
| p0011_B | 11 | 1 | flag_capture | 1379 | 0.50 | 0.00 | 0.00 | 1 | 241 | 323 | -29 | flag_capture / mat- / top2_lost / lt.25_100_300 | p133 CAPTAIN→BOMB -0.082 | p239 SPY→BOMB -0.318 |
| p0012_A | 12 | 0 | wipe_out | 690 | 0.54 | 0.00 | 0.00 | 142 | 172 | 220 | -40 | wipe_out / mat- / top2_lost / lt.25_100_300 | p218 MARSHAL→COLONEL -0.088 | p170 COLONEL→BOMB -0.122 |
| p0012_B | 12 | 1 | flag_capture | 1009 | 0.54 | 0.00 | 0.00 | 55 | 95 | 187 | -29 | flag_capture / mat- / top2_lost / lt.25_by100 | p53 LIEUTENANT→BOMB -0.145 | p77 CAPTAIN→BOMB -0.080 |
| p0013_A | 13 | 0 | wipe_out | 538 | 0.52 | 0.00 | 0.00 | 80 | 172 | 156 | -24 | wipe_out / mat- / top2_lost / lt.25_100_300 | p130 MAJOR→SCOUT(h) -0.120 | p260 COLONEL→BOMB -0.146 |
| p0013_B | 13 | 1 | flag_capture | 457 | 0.51 | 0.00 | 0.00 | 17 | 25 | 25 | -24 | flag_capture / mat- / top2_lost / lt.25_by100 | p23 GENERAL→BOMB -0.403 | p15 MINER→BOMB -0.088 |
| p0014_A | 14 | 0 | wipe_out | 758 | 0.53 | 0.00 | 0.00 | 4 | 6 | 8 | -22 | wipe_out / mat- / top2_lost / lt.25_by100 | p4 GENERAL→BOMB -0.244 | p2 SERGEANT→BOMB -0.025 |
| p0014_B | 14 | 1 | flag_capture | 801 | 0.52 | 0.00 | 0.00 | 3 | 5 | 7 | -42 | flag_capture / mat- / top2_lost / lt.25_by100 | p3 GENERAL→BOMB -0.245 | p133 SERGEANT→BOMB -0.031 |
| p0015_A | 15 | 0 | wipe_out | 552 | 0.53 | 0.00 | 0.00 | 4 | 58 | 72 | -24 | wipe_out / mat- / top2_lost / lt.25_by100 | p46 COLONEL→SCOUT(h) -0.204 | p12 MARSHAL→BOMB -0.047 |
| p0015_B | 15 | 1 | wipe_out | 519 | 0.53 | 0.00 | 0.00 | 5 | 233 | 107 | -16 | wipe_out / mat- / top2_lost / lt.25_100_300 | p101 GENERAL→SCOUT(h) -0.314 | p95 GENERAL→BOMB -0.054 |
| p0016_A | 16 | 0 | wipe_out | 754 | 0.53 | 0.00 | 0.00 | 32 | 54 | 54 | -35 | wipe_out / mat- / top2_lost / lt.25_by100 | p52 GENERAL→COLONEL -0.247 | p266 MARSHAL→CAPTAIN(h) -0.233 |
| p0017_A | 17 | 0 | wipe_out | 236 | 0.49 | 0.00 | 0.00 | 0 | 52 | 34 | -34 | wipe_out / mat- / top2_lost / lt.25_by100 | p32 MARSHAL→GENERAL -0.091 | p48 CAPTAIN→BOMB -0.094 |
| p0017_B | 17 | 1 | wipe_out | 1791 | 0.49 | 0.00 | 0.01 | 1 | 123 | 33 | -30 | wipe_out / mat- / top2_lost / lt.25_100_300 | p223 COLONEL→13(h) -0.049 | p55 SCOUT→BOMB(h) -0.116 |
| p0018_A | 18 | 0 | wipe_out | 338 | 0.52 | 0.00 | 0.00 | 44 | 156 | 244 | -27 | wipe_out / mat- / top2_lost / lt.25_100_300 | p42 LIEUTENANT→CAPTAIN(h) -0.084 | p152 SERGEANT→BOMB -0.073 |
| p0019_A | 19 | 0 | wipe_out | 474 | 0.52 | 0.00 | 0.00 | 2 | 10 | 78 | -19 | wipe_out / mat- / top2_lost / lt.25_by100 | p8 COLONEL→GENERAL(h) -0.220 | p330 SPY→BOMB -0.201 |
| p0019_B | 19 | 1 | flag_capture | 257 | 0.50 | 0.00 | 0.00 | 5 | 215 | 81 | -15 | flag_capture / mat- / top2_lost / lt.25_100_300 | p73 GENERAL→BOMB -0.075 | p129 COLONEL→BOMB -0.259 |
| p0020_A | 20 | 0 | wipe_out | 590 | 0.54 | 0.01 | 0.01 | 6 | 96 | 108 | -20 | wipe_out / mat- / top2_lost / lt.25_by100 | p364 MARSHAL→MARSHAL(h) -0.334 | p346 MARSHAL→BOMB -0.125 |
| p0020_B | 20 | 1 | wipe_out | 915 | 0.53 | 0.00 | 0.00 | 9 | 83 | 361 | -10 | wipe_out / mat- / top2_lost / lt.25_by100 | p53 MAJOR→MINER(h) -0.136 | p225 COLONEL→13(h) -0.052 |
| p0021_A | 21 | 0 | wipe_out | 770 | 0.53 | 0.00 | 0.00 | 284 | 366 | 192 | -16 | wipe_out / mat- / top2_lost / lt.25_300_600 | p400 MARSHAL→BOMB -0.188 | p222 MARSHAL→BOMB -0.111 |
| p0022_A | 22 | 0 | wipe_out | 334 | 0.52 | 0.00 | 0.00 | 10 | 18 | 18 | -22 | wipe_out / mat- / top2_lost / lt.25_by100 | p16 MARSHAL→BOMB -0.406 | p100 MAJOR→BOMB -0.086 |
| p0022_B | 22 | 1 | flag_capture | 279 | 0.52 | 0.00 | 0.00 | 33 | 55 | 93 | -25 | flag_capture / mat- / top2_lost / lt.25_by100 | p51 COLONEL→MAJOR -0.125 | p31 MARSHAL→BOMB -0.132 |
| p0025_A | 25 | 0 | wipe_out | 422 | 0.51 | 0.00 | 0.00 | 4 | 332 | - | -36 | wipe_out / mat- / top2_kept / lt.25_300_600 | p154 MARSHAL→MINER(h) -0.245 | p84 MARSHAL→MINER(h) -0.137 |
| p0025_B | 25 | 1 | flag_capture | 555 | 0.51 | 0.00 | 0.00 | 13 | 381 | 469 | -20 | flag_capture / mat- / top2_lost / lt.25_300_600 | p363 COLONEL→BOMB -0.139 | p403 MARSHAL→13(h) -0.319 |
| p0026_B | 26 | 1 | flag_capture | 711 | 0.50 | 0.00 | 0.00 | 9 | 281 | 153 | -40 | flag_capture / mat- / top2_lost / lt.25_100_300 | p233 MARSHAL→SCOUT(h) -0.180 | p213 MINER→BOMB -0.142 |
| p0027_A | 27 | 0 | wipe_out | 422 | 0.53 | 0.19 | 0.19 | 14 | 420 | 250 | +52 | wipe_out / mat+ / top2_lost / lt.25_300_600 | p392 MARSHAL→BOMB -0.225 | p420 MAJOR→BOMB -0.880 |
| p0027_B | 27 | 1 | flag_capture | 751 | 0.54 | 0.00 | 0.00 | 13 | 157 | 95 | -26 | flag_capture / mat- / top2_lost / lt.25_100_300 | p233 COLONEL→13(h) -0.285 | p229 COLONEL→BOMB -0.020 |
| p0028_A | 28 | 0 | wipe_out | 626 | 0.52 | 0.00 | 0.00 | 14 | 58 | 76 | -22 | wipe_out / mat- / top2_lost / lt.25_by100 | p124 COLONEL→BOMB -0.168 | p74 COLONEL→BOMB -0.206 |
| p0028_B | 28 | 1 | flag_capture | 465 | 0.52 | 0.00 | 0.00 | 11 | 79 | 79 | -26 | flag_capture / mat- / top2_lost / lt.25_by100 | p77 GENERAL→MAJOR -0.266 | p13 CAPTAIN→BOMB -0.019 |
