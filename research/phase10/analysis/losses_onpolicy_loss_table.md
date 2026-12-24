### on-policy fine-tuned (Phase 9)：逐局失败表（39 局）

| game | pair | c | 终局 | plies | v_start | v_min | v_last | 首次<0.5 | 首次<0.25 | top2_loss | mat_last | 失败签名 | 我方最大失分 | 对方回应最大失分 |
|---|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| p0000_B | 0 | 1 | wipe_out | 859 | 0.52 | 0.01 | 0.01 | 117 | 161 | 269 | -31 | wipe_out / mat- / top2_lost / lt.25_100_300 | p81 GENERAL→- -0.175 | p21 LIEUTENANT→BOMB(h) -0.050 |
| p0001_A | 1 | 0 | wipe_out | 980 | 0.54 | 0.00 | 0.00 | 50 | 256 | 278 | -33 | wipe_out / mat- / top2_lost / lt.25_100_300 | p134 COLONEL→- -0.087 | p246 LIEUTENANT→- -0.243 |
| p0002_A | 2 | 0 | wipe_out | 390 | 0.52 | 0.00 | 0.00 | 16 | 68 | 126 | -13 | wipe_out / mat- / top2_lost / lt.25_by100 | p242 LIEUTENANT→- -0.169 | p254 LIEUTENANT→- -0.320 |
| p0003_A | 3 | 0 | wipe_out | 1466 | 0.53 | 0.00 | 0.01 | 16 | 92 | 124 | -28 | wipe_out / mat- / top2_lost / lt.25_by100 | p0 SCOUT→- -0.040 | p122 MAJOR→- -0.213 |
| p0003_B | 3 | 1 | wipe_out | 441 | 0.54 | 0.01 | 0.01 | 43 | 123 | 275 | -22 | wipe_out / mat- / top2_lost / lt.25_100_300 | p33 MAJOR→- -0.057 | p91 SPY→- -0.200 |
| p0005_A | 5 | 0 | wipe_out | 420 | 0.51 | 0.01 | 0.01 | 2 | 54 | - | -12 | wipe_out / mat- / top2_kept / lt.25_by100 | p116 LIEUTENANT→- -0.154 | p80 MARSHAL→- -0.165 |
| p0005_B | 5 | 1 | wipe_out | 597 | 0.51 | 0.00 | 0.00 | 7 | 429 | 321 | -5 | wipe_out / mat- / top2_lost / lt.25_300_600 | p273 SCOUT→- -0.242 | p307 COLONEL→- -0.206 |
| p0006_A | 6 | 0 | wipe_out | 1083 | 0.51 | 0.01 | 0.01 | 10 | 140 | 258 | -26 | wipe_out / mat- / top2_lost / lt.25_100_300 | p26 MAJOR→SCOUT(h) -0.040 | p138 COLONEL→- -0.164 |
| p0006_B | 6 | 1 | flag_capture | 355 | 0.51 | 0.01 | 0.01 | 5 | 185 | 73 | +16 | flag_capture / mat+ / top2_lost / lt.25_100_300 | p79 COLONEL→- -0.125 | p349 MAJOR→- -0.500 |
| p0007_A | 7 | 0 | wipe_out | 404 | 0.51 | 0.00 | 0.00 | 10 | 60 | 304 | -26 | wipe_out / mat- / top2_lost / lt.25_by100 | p130 COLONEL→- -0.057 | p84 LIEUTENANT→- -0.099 |
| p0008_A | 8 | 0 | wipe_out | 356 | 0.51 | 0.01 | 0.01 | 4 | 60 | 140 | -50 | wipe_out / mat- / top2_lost / lt.25_by100 | p58 LIEUTENANT→- -0.140 | p92 GENERAL→- -0.085 |
| p0008_B | 8 | 1 | flag_capture | 387 | 0.51 | 0.00 | 0.00 | 19 | 153 | 133 | -30 | flag_capture / mat- / top2_lost / lt.25_100_300 | p125 MINER→- -0.145 | p51 MAJOR→-(h) -0.143 |
| p0009_A | 9 | 0 | wipe_out | 812 | 0.52 | 0.00 | 0.00 | 16 | 160 | 184 | -16 | wipe_out / mat- / top2_lost / lt.25_100_300 | p16 MAJOR→COLONEL(h) -0.120 | p362 MARSHAL→CAPTAIN(h) -0.245 |
| p0009_B | 9 | 1 | flag_capture | 1205 | 0.52 | 0.00 | 0.00 | 9 | 93 | 135 | -40 | flag_capture / mat- / top2_lost / lt.25_by100 | p29 CAPTAIN→-(h) -0.109 | p99 MINER→- -0.098 |
| p0010_A | 10 | 0 | wipe_out | 552 | 0.53 | 0.01 | 0.01 | 106 | 162 | 180 | -32 | wipe_out / mat- / top2_lost / lt.25_100_300 | p52 CAPTAIN→- -0.085 | p160 MAJOR→- -0.201 |
| p0010_B | 10 | 1 | flag_capture | 469 | 0.52 | 0.00 | 0.00 | 41 | 117 | 179 | -25 | flag_capture / mat- / top2_lost / lt.25_100_300 | p153 MARSHAL→-(h) -0.073 | p151 LIEUTENANT→- -0.041 |
| p0011_B | 11 | 1 | wipe_out | 497 | 0.50 | 0.01 | 0.01 | 1 | 85 | 167 | -20 | wipe_out / mat- / top2_lost / lt.25_by100 | p65 GENERAL→-(h) -0.263 | p245 MINER→- -0.291 |
| p0013_A | 13 | 0 | wipe_out | 974 | 0.52 | 0.01 | 0.01 | 8 | 142 | 210 | -28 | wipe_out / mat- / top2_lost / lt.25_100_300 | p872 MINER→- -0.192 | p884 MARSHAL→- -0.077 |
| p0014_A | 14 | 0 | wipe_out | 556 | 0.53 | 0.02 | 0.02 | 6 | 60 | 166 | -26 | wipe_out / mat- / top2_lost / lt.25_by100 | p36 MAJOR→- -0.062 | p58 SERGEANT→- -0.082 |
| p0014_B | 14 | 1 | flag_capture | 717 | 0.52 | 0.00 | 0.00 | 3 | 57 | 181 | -25 | flag_capture / mat- / top2_lost / lt.25_by100 | p305 COLONEL→- -0.080 | p127 GENERAL→- -0.066 |
| p0015_A | 15 | 0 | wipe_out | 580 | 0.53 | 0.01 | 0.01 | 46 | 204 | 120 | -31 | wipe_out / mat- / top2_lost / lt.25_100_300 | p56 CAPTAIN→LIEUTENANT(h) -0.223 | p144 LIEUTENANT→- -0.263 |
| p0015_B | 15 | 1 | wipe_out | 517 | 0.53 | 0.00 | 0.00 | 23 | 211 | 159 | -32 | wipe_out / mat- / top2_lost / lt.25_100_300 | p155 GENERAL→- -0.285 | p109 GENERAL→BOMB(h) -0.202 |
| p0016_A | 16 | 0 | wipe_out | 470 | 0.53 | 0.00 | 0.00 | 10 | 90 | 88 | -47 | wipe_out / mat- / top2_lost / lt.25_by100 | p88 MAJOR→- -0.102 | p64 MAJOR→- -0.100 |
| p0018_B | 18 | 1 | flag_capture | 269 | 0.52 | 0.00 | 0.00 | 45 | 121 | 169 | -10 | flag_capture / mat- / top2_lost / lt.25_100_300 | p31 LIEUTENANT→CAPTAIN(h) -0.085 | p245 MINER→- -0.145 |
| p0019_A | 19 | 0 | wipe_out | 54 | 0.52 | 0.00 | 0.01 | 14 | 48 | - | -15 | wipe_out / mat- / top2_kept / lt.25_by100 | p42 SERGEANT→LIEUTENANT(h) -0.103 | p48 SCOUT→- -0.241 |
| p0019_B | 19 | 1 | flag_capture | 43 | 0.50 | 0.01 | 0.01 | 23 | 37 | - | -11 | flag_capture / mat- / top2_kept / lt.25_by100 | p23 CAPTAIN→CAPTAIN -0.065 | p39 SERGEANT→- -0.275 |
| p0020_B | 20 | 1 | wipe_out | 519 | 0.53 | 0.01 | 0.01 | 45 | 171 | 235 | -34 | wipe_out / mat- / top2_lost / lt.25_100_300 | p169 MARSHAL→-(h) -0.202 | p201 MINER→- -0.195 |
| p0022_A | 22 | 0 | wipe_out | 286 | 0.52 | 0.01 | 0.01 | 138 | 166 | 202 | -14 | wipe_out / mat- / top2_lost / lt.25_100_300 | p190 COLONEL→CAPTAIN -0.098 | p152 MINER→- -0.166 |
| p0022_B | 22 | 1 | flag_capture | 239 | 0.52 | 0.17 | 0.17 | 13 | 237 | - | +61 | flag_capture / mat+ / top2_kept / lt.25_100_300 | p185 GENERAL→- -0.315 | p237 COLONEL→- -0.895 |
| p0023_A | 23 | 0 | wipe_out | 1192 | 0.52 | 0.00 | 0.00 | 4 | 86 | 370 | -30 | wipe_out / mat- / top2_lost / lt.25_by100 | p16 COLONEL→MARSHAL(h) -0.268 | p48 SCOUT→- -0.078 |
| p0024_A | 24 | 0 | wipe_out | 584 | 0.52 | 0.00 | 0.00 | 170 | 228 | 46 | -32 | wipe_out / mat- / top2_lost / lt.25_100_300 | p44 CAPTAIN→- -0.168 | p226 MINER→SCOUT(h) -0.202 |
| p0024_B | 24 | 1 | flag_capture | 621 | 0.53 | 0.00 | 0.00 | 39 | 125 | 11 | -26 | flag_capture / mat- / top2_lost / lt.25_100_300 | p33 LIEUTENANT→- -0.138 | p35 CAPTAIN→LIEUTENANT(h) -0.158 |
| p0025_A | 25 | 0 | wipe_out | 550 | 0.51 | 0.00 | 0.00 | 12 | 250 | 174 | -16 | wipe_out / mat- / top2_lost / lt.25_100_300 | p104 MARSHAL→- -0.212 | p252 LIEUTENANT→- -0.413 |
| p0026_B | 26 | 1 | wipe_out | 607 | 0.50 | 0.01 | 0.01 | 9 | 61 | 61 | -28 | wipe_out / mat- / top2_lost / lt.25_by100 | p57 SCOUT→- -0.288 | p179 COLONEL→- -0.139 |
| p0027_A | 27 | 0 | wipe_out | 300 | 0.53 | 0.17 | 0.23 | 16 | 94 | 18 | -8 | wipe_out / mat- / top2_lost / lt.25_by100 | p14 MAJOR→COLONEL(h) -0.198 | p298 LIEUTENANT→- -0.570 |
| p0027_B | 27 | 1 | flag_capture | 569 | 0.54 | 0.00 | 0.00 | 21 | 47 | 53 | -18 | flag_capture / mat- / top2_lost / lt.25_by100 | p21 COLONEL→- -0.202 | p285 SCOUT→- -0.124 |
| p0028_A | 28 | 0 | wipe_out | 482 | 0.52 | 0.00 | 0.00 | 70 | 116 | 160 | -15 | wipe_out / mat- / top2_lost / lt.25_100_300 | p356 SERGEANT→- -0.220 | p156 GENERAL→- -0.276 |
| p0028_B | 28 | 1 | wipe_out | 485 | 0.52 | 0.02 | 0.02 | 93 | 253 | 269 | -14 | wipe_out / mat- / top2_lost / lt.25_100_300 | p149 MINER→- -0.101 | p233 SPY→- -0.100 |
| p0029_A | 29 | 0 | wipe_out | 682 | 0.52 | 0.01 | 0.01 | 36 | 168 | 486 | -12 | wipe_out / mat- / top2_lost / lt.25_100_300 | p54 COLONEL→- -0.104 | p98 MAJOR→COLONEL -0.124 |
