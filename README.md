# LLM Radar · 个人大模型决策台

把 **LMArena / Artificial Analysis / llm-stats / LiveBench** 四个评测源按 **6 大类 17 子类**并排，
**不合成总分**，只呈现源内名次与跨源分歧。

它回答的是一个很具体的问题：**这个模型在某件具体的事上排第几，以及不同榜单对这件"事"的看法差多少？**

页面本身零依赖、无构建。`index.html` 用相对路径引用 CSS/JS/数据，双击即可打开，也能直接扔上静态托管。

---

## 一、为什么没有总分

这是本项目最核心的一个决定 —— 不是没做，是刻意不做。

四个源的分数是**四种不同的尺子**：

| 源 | 指标 | 量纲 |
|---|---|---|
| LMArena | Arena Elo | 相对胜负的 Elo（1506 ± 5） |
| Artificial Analysis | Intelligence Index | 自建聚合指数 |
| llm-stats | LLM Stats Score | TrueSkill μ−3σ |
| LiveBench | Overall | 0–100 客观题正确率 |

它们之间**没有任何可验证的换算关系**。任何"平均分"都等于把 Elo 1506 和正确率 73% 直接相加 ——
算式跑得通，但那个数字不指代世界上任何东西。

所以页面上只出现三种量：

| 量 | 含义 | 为什么可以比 |
|---|---|---|
| **名次** | 1 = 该榜第一 | 无量纲，是唯一能跨源并列的量 |
| **原始分** | 各源自己的分数，原样保留 | 只放在 tooltip 与详情表，并标明来源与单位 |
| **跨源分歧度** | 该模型在各源**名次百分位**的极差（0–100） | 全程在"名次"体系内计算，不碰量纲 |

分歧度的分母用**本页展示范围 N**，而不是源站全库规模 —— 用全库会被大盘稀释：
LMArena 文本榜收录 402 个模型，名次 1 与名次 30 的百分位只差 7 个点，分歧度会被压成一条平线。

---

## 二、快速开始

```bash
git clone https://github.com/Lavie-purple/llm-radar.git
cd llm-radar
```

**只是看页面**：直接双击 `index.html`。数据通过 `data/app.json.js`（而非 `fetch`）加载，
所以 `file://` 协议下也能正常工作，不会触发 CORS。

**想跑数据管道**（重新抓取四个源）：

```bash
python tools/run_all.py              # 全流程
python tools/run_all.py --only aa    # 只跑指定源
python tools/run_all.py --no-snapshot --no-selftest --no-health   # 只抓取与合成
```

**依赖**

- **Python 侧零第三方依赖。** `tools/*.py` 只 import 标准库（`urllib` / `json` / `statistics` /
  `csv` …），不需要 `pip install` 任何东西。开发环境为 Python 3.13。
- **`selftest.js` 只用 Node 内置模块**（`fs` / `path` / `vm`），开箱即跑。
- **`visual_check.js` / `mobile_check.js` / `check_deploy.js` 需要装包**，它们都要跑真实浏览器：
  ```bash
  npm i playwright && npx playwright install chromium
  ```
- 抓取环节要联网；无网络时管道会在抓取步失败并**保留上一版数据**（不会覆盖出空页面）。
  `check_deploy.js` 也联网（打线上），但它只读不写，离线时直接报"取不到"而不是改数据。

---

## 三、页面怎么读

**两种视图**

- **跨榜名次矩阵** —— 行是模型，列是「源 × 子类」。**每一格是该模型在该榜自己的名次**，
  格内不出现分数，避免把 Elo 和百分比混为一谈。
- **大类详情** —— 按 6 大类展开，每个子类一行，把四个源的原始分并排列出。

**交互**

| 操作 | 效果 |
|---|---|
| 点列头 | 按该列排序；再点切升/降序；第三次恢复默认 |
| 悬停格子 | 原始分、全榜位置、票数/σ/证据局数、来源、覆盖榜数、分歧度 |
| 悬停模型名 | **发布日期与「新」判定** —— 包含「为什么这个模型没有标识」 |
| 模型名前的 `新` | 该模型**最近 30 天内发布**。数据只来自 llm-stats，窗口可用 `?new=NN` 改（`?new=0` 关掉） |
| 点击行 | 打开该模型的完整卡片（全维度明细 + 走势） |
| 顶部搜索 | 按模型名 / 厂商过滤 |
| 开源筛选 | 全部 / 开源 / 闭源 |
| 只看覆盖 ≥3 榜 | 过滤掉长尾 |
| 性价比 ÷ 价格 | 名次 × $/1k 对话排序。⚠️ 价格跨度有三个数量级而名次只有一个，结果会明显偏向便宜的小模型，看纯实力时请关掉 |
| 数据变化闪烁 | 相比你上次打开时**档位真的变了**的格子会闪一下 |

**怎么读数字**

- **名次**：1 = 该榜第一。空点 `·` 表示未进本页收录范围或未参评。
- **分歧度**：越高说明该模型越依赖特定评测口径。带「单源」标记的子类只有一个源，
  分歧度无从计算，留空是正常的。
- **「新」标识**：模型名前的 `新` = 距今 ≤ 30 天发布（按**数据生成时间**算，不是按你打开页面的时刻）。
  **没有这个标识 ≠ 模型不新** —— 四个源里只有 llm-stats 提供发布日期，查不到的名字就没有标识，
  悬停模型名会写明是「在窗口内」「已出窗口」还是「llm-stats 无此模型」。
- 每个名次的来源都在列头、tooltip 与详情卡片里写明 —— **不出现无出处的数字**。

---

## 四、数据源

| 源 | 站内规模（源站自述） | 抓取方式 | 备注 |
|---|---|---|---|
| **LMArena** | 12 榜 / 344 行（每榜 Top30） | **官方站 `arena.ai`**：本地真实 Chrome（Playwright，独立配置 `%LOCALAPPDATA%\llm-radar\arena-profile`）过 Cloudflare 挑战抓 12 个榜页 HTML → 解析页面内嵌 RSC payload（`tools/grab_lmarena.js` + `fetch_lmarena.py --pages-dir`） | 2026-12-30 起从第三方镜像 `arena.atease.dev`（自 12-20 对本站 IP 返 403）切回官方直抓。官方 agent 榜主指标为 **Agent Arena Index**（积分制），旧的「净改善度 %」字段官方已下线 |
| **Artificial Analysis** | 288 模型 | `leaderboards/models` 页面内嵌 RSC payload | 免 API key；官方 API 需付费 key。2026-10-27 起明细 benchmark 字段（HLE/GPQA/CritPt/LCR/MMMU-Pro/IFBench/GDPval/Terminal-Bench 等 17 个）从 payload 下线，只余 Intelligence Index + AA-Omniscience + 价格/速度，相关对照列已删 |
| **llm-stats** | 448 模型 / 46 分类 | 站点内嵌数据 | 四个源里**唯一提供模型发布日期**（`release_date`，446/448 有值）的源，「新」标识完全依赖它 |
| **LiveBench** | 35 模型 / 7 类 | `livebench.ai` 2.0 静态文件 `data/<release>/`（release 列表解自站点 JS bundle）；旧 release 走 GitHub raw | 2026-10-23 升级 2.0：类别整套更换、Overall 改加权平均，详见下文「LiveBench 2.0」 |

**当前快照规模** —— 下面的数字全部由 `python tools/stat_app.py` 输出，随数据更新变化：

- 6 大类 / 17 子类（chat 4、general 5、code 2、agent 1、image 2、video 3）
- 每个子类收录前 **30** 名
- **模型库 193 个**，其中开源 27 个、覆盖 ≥3 个榜的 53 个
- 其中 **119 个进入矩阵** —— 入选条件是**覆盖 ≥2 个榜，或在单榜排进前 10**；
  其余 74 个只在「大类详情」视图里按子类出现
- 矩阵 119 × 17 = **2023 格**，有值 388 格、空位 1635 格（**填充率 19.2%**）。
  空位多是正常的 —— 不是每个模型都参加了每一个榜
- **「新」标识**（窗口 **30 天**）：矩阵里 **11 行**亮标；有发布日期的 68 行、无日期的 51 行。
  各窗口的亮标数也由 `stat_app.py` 一并打印（14 天 6 行 / **30 天 11 行** / 45 天 16 行 /
  60 天 19 行 / 90 天 26 行）—— 换窗口前先看这组数，别凭感觉调

**单源子类 10 个**（分歧度必然为空）：
图生网页、文生图、图像编辑、文生视频、图生视频、视频编辑，
幻觉控制（仅 AA-Omniscience 一列），以及指令遵循、推理、数学
—— 后三者的 AA 明细对照列随 2026-10-27 改版下线，剩 llm-stats 单源。

---

## 五、数据管道

```
tools/run_all.py
  │
  ├─ 1. 抓取    fetch_lmarena.py / fetch_aa.py / fetch_llmstats.py / fetch_livebench.py
  │             → data/{lmarena,aa,llmstats,livebench}.json
  │
  ├─ 2. 体检    health.py            抓取量对比历史中位数，缩水即失败
  │
  ├─ 3. 合成    build_app.py         四源合并 → data/app.json（+ app.json.js）
  │              └ normalize.py      模型名归一化到 canonical family id
  │              └ 落 releasedAt     取自 llm-stats 的 release_date，供「新」标识用
  │
  ├─ 4. 自检    selftest.js          236 条断言
  │
  ├─ 5. 存档    snapshot.py          → snapshots/<时间戳>/
  │
  └─ 6. 走势    build_history.py     扫全部快照重算 → data/history.json（+ .js）
```

**推完之后**（刻意**不**放进 `run_all.py`：每日管道不该因为外部站点不可达就失败）

```bash
node tools/check_deploy.js --wait=120   # 等 Pages 追平 + 部署任务跑完，再逐字节比对 + 线上真渲染
```

**七处设计上的保守**（都是被真实故障教出来的）：

- **抓取器全绿 ≠ 抓全了。** 源站改版最典型的症状恰恰是「HTTP 200 + 解析无异常 + 结果为空」。
  所以第 2 步单独体检：与最近几次的**中位数**比（不用上次值，避免单次抖动误报；趋势性塌缩才该报警），
  缩水即失败。**缩水才是失败，变大只是警告** —— 源站新增一个大类会让行数合法暴涨，
  拿它挡住当天的更新纯属误报。源站**换 schema**（如 LiveBench 2.0）后旧基线同时作废，
  需归档台账并重置（本次归档在 `logs/health-archive-pre-livebench2.0-2026-10-25.json`），
  否则守卫会天天误报，等于没有守卫。
- **体检不过就不覆盖。** 第 3 步只在「四源全成功 **且** 体检通过」时才重建 `app.json`，
  否则保留上一版可用数据，而不是拿半份数据覆盖出一个看着正常的空页面。
- **静默回退比抓取失败更危险。** LiveBench 2.0 改版后旧静态文件 404，旧抓取器会静默回退到
  GitHub raw 的 28 模型残缺版 —— HTTP 200、解析无异常、成本数据全丢，只有条目数体检发现缩水。
  现在「发现不了新格式」直接报错退出，不拿旧格式冒充新版（`--release` 可显式指定旧版）。
- **条目数正常不代表字段有值。** AA 把指标数组改名后，按名字找会抓到 709 条只有
  `slug/name` 的名录，条目数反而暴涨（体检只 WARN 不 FAIL）。抓取器现在按「含指标字段」
  找数组，且指标覆盖率为 0 时拒绝写出 —— 字段级闸门只能设在抓取器里。
- **发布日期的匹配不用相似度兜底。** 「新」标识要靠 llm-stats 的 `release_date`，而模型名跨源不一致，
  只能靠归一化后的 id 对齐。**故意不写模糊匹配**：实测 `Veo 3 ≈ o3`（0.67）、
  `Qwen 3.8 ≈ Qwen3.5-0.8B`（0.80）、`Seedream 5.0 Pro ≈ Seed 2.0 Pro`（0.73）——
  名字很像但根本不是一个东西，猜错等于给模型安上别人的发布日期。**宁可没有标识。**
- **源站没给名次 ≠ 名次为 0，也 ≠ 可以按位置补。** 2026-11-14 LMArena `code` 榜新进一条
  「预览版」（`Ernie 5.5 Flash Preview`）：有 Elo 1668、`rank: null`、票数 N/A，
  而官方名次序列是 `1..17, 18..29`（**跳过这一位**）。按位置补 18 会把后面 12 个名次全部挤错位，
  拿 `None` 参与排序则直接 `TypeError` 崩掉整条管道。现在的做法是：抓取器把这类行**保留在源数据里
  留档**并把条数写进 `stats.unrankedRows`（不静默），合成层的 `build_lmarena()` 明确跳过并打印，
  排序前还有一句点名到子类的报警器。`check_unranked.py` 用注入夹具守着它 —— 不依赖当天源站
  是否恰好又出现无名次记录（活跃路径不执行的守卫全绿也是假的）。
- **「本地与线上一致」不等于「内容正确」。** 管道顺序是 `build_app.py → snapshot.py`，
  前者读 `changes.json` 时拿到的永远是**上一轮**的变更报告 —— 2026-11-14 实测源数据已是
  11-14、页面却显示基线 10-27→11-02（新增 29 / 掉出 6 / 变动 70），而 `check_deploy.js`
  的本地/线上渲染对照全绿：**两边是同一份旧内容**。不能把 `snapshot.py` 挪到合成前面 ——
  那样一旦合成失败，快照与变更报告已更新、`app.json` 却还是旧版，「体检不过就不覆盖」
  的护栏就没了。现在由 `snapshot.py` 成功后 `sync_changes_to_app()` 回写页面数据，
  `check_unranked.py` 核对 `APP.changes` 与 `changes.json` 的基线和计数一致
  （修正后：基线 11-02→11-14、新增 63 / 掉出 34 / 变动 163）。
- **变更报告的 id 必须与页面用同一把尺子。** 2026-12-01 AA 源站把 `slug` 字段整体下线
  （294 条全无 slug，但条目数正常、指标覆盖反而 111→128）。`snapshot.py` 的 `ids_aa()`
  当时按 `slug` 做键，于是 288 个旧条目全被误判成「掉出」—— 被 `MAX_LIST=40` 截断后
  只显示「掉出 40」，看起来像一次正常的源站洗牌。页面合成层 `build_aa()` 一直用
  `canonical(name)`，两边尺子不同。现改为 `ids_aa()` 同样用 `canonical(name)`：
  真实变化是新增 17 / 掉出 10（而不是新增 0 / 掉出 40）。`check_unranked.py` 用
  「有 slug / 无 slug 的同名条目」夹具守着键的一致性，`falsify.py` 有对应证伪用例。
  教训沿用 10-25 那条：**条目数正常不代表字段有值，字段级闸门要设在本层**。
- **抓取部分失败时，快照和变更报告仍会照常写。** 2026-12-01 AA 三次重试全落空（网络抖动，
  单独重跑即成功），`run_all.py` 正确跳过了合成、保住上一版 `app.json`，但后面的
  `snapshot.py` 和 `build_history.py` 不设防：旧 `aa.json` 被复制进 `snapshots/2026-12-01/`、
  回写进 `app.json` 的变更条却写着「11-14→12-01、新增 41」——页面数据与变更条自相矛盾。
  **处置**：发现抓取非全绿时，不要直接看变更报告；单独重跑失败的抓取器，再重跑整条管道
  覆盖当天快照。**2026-12-09 已根治**：`run_all.py` 现在用 `chain_ok`（四源全绿 + 体检通过）
  把快照 / 变更报告 / 走势整条链包住，抓取失败时一并跳过，不再写旧数据基线。
  `check_unranked.py` 与 `falsify.py` 都有对应守卫（拆掉跳过分支会变红）。
- **llm-stats 2026-12-09 把数据从首页 RSC 移到后端 API。** 首页 HTML 从数 MB 缩到 165KB，
  RSC 里一个模型数组都没有；真数据在 `https://api.zeroeval.com`（从页面 JS bundle 的
  `BACKEND_URL` 常量解出）：`/leaderboard/models/full?justCanonicals=true` 给模型档案，
  `/leaderboard/indexes/compact?payloadVersion=2` 给分类榜（404 回退 `/indexes/all`）。
  抓取器改成 API 优先 + 旧 RSC 兼容回退，两边都拿不到就明确失败、不写半份文件。
  当天该后端整站 504（Cloudflare `error_category=origin`、`retryable=true`，
  独立网络通道复测一致），属源站故障：本轮**不推进数据**，保持 12-01 的完整版本在线上。

---

## 六、目录结构

```
llm-radar/
├── index.html              页面骨架（唯一入口）
├── scripts/radar.js        全部前端逻辑：渲染、排序、筛选、tooltip、走势
├── styles/
│   ├── tokens.css          设计令牌（颜色 / 字号 / 间距）
│   ├── base.css            基础排版
│   └── radar.css           矩阵、热力色阶、详情栏、响应式断点
├── data/                   ← 管道产物与抓取结果
│   ├── {lmarena,aa,llmstats,livebench}.json    四源原始数据
│   ├── app.json / app.json.js                  合成后的前端数据
│   ├── history.json / .js                      名次走势
│   └── changes.json                            与上一版快照的差异
├── snapshots/              逐日快照，走势线的唯一数据来源
├── logs/health.json        抓取量体检台账
├── tools/                  抓取、合成、校验脚本（见下）
└── _legacy/                早期版本的前端代码，保留备查
```

**`tools/` 里各脚本的职责**

| 脚本 | 职责 |
|---|---|
| `run_all.py` | 统一入口，按顺序驱动整条管道 |
| `fetch_*.py` | 四个源的抓取器 |
| `rsc.py` | Next.js RSC payload 解析（`self.__next_f.push`），供 AA / LMArena 共用 |
| `normalize.py` | 模型名 → canonical family id（合并推理强度变体，保留最优名次） |
| `build_app.py` | 四源合并成前端结构；**分类规格与单位口径都在这里** |
| `build_history.py` | 扫 `snapshots/` 全量重算走势 |
| `health.py` | 抓取量体检 |
| `snapshot.py` | 快照存档 + 变更 diff |
| `selftest.js` | DOM 桩冒烟测试，**236 条断言** |
| `check_unranked.py` | 数据层守卫（10 项）：注入「源站没给名次」的夹具断言无名次行不进源索引、产物里每个 rank 都是整数；另核对页面内嵌 `APP.changes` 与 `changes.json` 同一基线 |
| `visual_check.js` | 真实浏览器量 DOM（桌面 ≥1680），**148 项检查** |
| `mobile_check.js` | 真实浏览器量 DOM（375 手机 + 1680 桌面回归），**41 项检查** |
| `check_deploy.js` | 线上部署核验：本地 vs 线上逐字节比对 + 线上真渲染（**38 项**，带 `GITHUB_TOKEN` 53 项），**推完跑一次** |
| `falsify.py` | 证伪工具，**25 条用例**（+1 条联网用例），验证上面各层守卫真的会红 |
| `verify_lmarena.py` | LMArena 数据的独立一致性校验（名次连续性、分数降序等 6 类断言） |
| `stat_app.py` | 统计当前快照规模（含「新」标识的各窗口亮标数）—— **本文档里的所有规模数字都出自它** |
| `make_preview.py` / `make_report.py` | 生成人工核对用的 HTML 预览 / 管道总览页 |
| `run_daily.bat` | 每日计划任务入口（⚠️ 内含本机绝对路径，换机器需改） |

---

## 七、守卫与自检

改完代码**不要靠看**。这个项目有四层，每一层都能独立抓 bug。
前三层证明「我这份源码是对的」，第四层证明**「线上跑的就是这一份」**。
其中第二层（真浏览器量 DOM）拆成桌面与手机两个脚本 —— `visual_check.js` 只在 ≥1680 跑，
手机断点（≤720）的回归它一条都看不见。第一层里还有 `check_unranked.py` 这个**数据层**
轻量守卫：它直接调 `build_lmarena()` 喂注入夹具，不依赖重跑管道、也不依赖当天源站是否
恰好又冒出无名次记录。

```bash
node tools/selftest.js          # 236 条断言：数据管道 + 前端逻辑（纯内置模块）
python tools/check_unranked.py  # 10 项：无名次行不进源索引 + 产物 rank 全是整数 + 变更报告不慢一轮
node tools/visual_check.js      # 148 项检查：桌面 ≥1680，需先起 8758 端口 + 已装 playwright
node tools/mobile_check.js      # 41 项检查：375 手机 + 1680 桌面回归，同样需 8758
python tools/falsify.py         # 25 条证伪用例（退出码 0=全红通过 / 1=有用例失效 / 2=开跑前体检不过）
node tools/check_deploy.js      # 线上部署核验：推完跑一次，本地 vs 线上逐字节比对 + 线上真渲染
node tools/check_deploy.js --wait=120   # 推完立刻跑：等线上追平 + 部署跑完（整轮 120s 预算）
FALSIFY_NET=1 python tools/falsify.py   # 连联网用例一起证伪（含 check_deploy）
```

起服务：`python -m http.server 8758 -d .`（`visual_check.js` 与 `mobile_check.js` 都会打开
真实 Chromium 逐项量 DOM。`check_deploy.js` **不用**先起服务 —— 它自己起一个随机端口的
静态服务做本地渲染对照）

**为什么是四层**

1. **`selftest.js`（236 条）** —— 用 DOM 桩把页面逻辑跑起来，覆盖数据管道的每个环节与
   前端渲染分支。**依赖"数据随时间积累"的功能（如走势线）必须在夹具下测**：
   真实数据只有一天时，那条活跃路径根本不会执行，断言看起来"已覆盖"其实是空转。
   它用 `newHarness(historySrc, {patch, search})` 开第二套环境喂合成夹具 ——
   `patch` 可在渲染前改 `APP`（测「新」标识的窗口边界），`search` 可伪造 `?new=NN`。

2. **`visual_check.js`（148 项）** —— 起真实浏览器**量 DOM**，而不是看截图。
   量的是：表格列宽是否把内容压成逐字换行、搜索框实际能显示几个字、
   对比度是否过 AA、悬停时色阶是否还保持秩序、悬停是否恰好高亮一行、
   超宽屏两栏是否等高、有无横向溢出、**插入「新」徽章后有没有把模型名挤成省略号**。

   > **这个项目里的两个真 bug 都是"看着正常、量出来才现原形"** ——
   > 所以「截图看着没问题」不构成通过依据。

   **`mobile_check.js`（41 项）** 是第二层的手机半边：在 375×812、`isMobile + hasTouch`
   下量 DOM，另开一个 1680 上下文做**桌面回归**（确认手机规则没漏到宽屏）。
   它守的不是「好看」，是四条会让信息直接消失的事实：
   ① 两根 sticky 列之和 > 容器宽 → 初始可见数据格 **0 个**（整屏只有模型名和价格）；
   ② `max-height:none` → 表头 sticky 没有可依附的滚动容器；
   ③ 触屏没有 hover → 名次的来源/原始分（tooltip）完全够不着，等于违反硬规则 3；
   ④ 31px 高的格子点不中。
   点按 tooltip 用**合成 `click`（不派发 `mouseover`）**来测，否则 Playwright 的
   `tap()` 会补发兼容鼠标事件，把「只剩 hover」的回归伪装成通过。

3. **`falsify.py`（25 条）** —— **证伪**：把被守卫保护的那行代码真的拆掉，看守卫是否变红。
   锚点直接绑在源码字符串上，**「锚点失效」和「拆了还全绿」都算失败**（退出码 1），
   防止过期用例长期假装通过。

   > 写这条工具的直接原因：曾有一条守卫**是假的** —— 断言「动画结束后颜色回到档位色」，
   > 但 `animation-fill-mode` 默认 `none`，动画结束后元素本就会回到自身样式，
   > 于是加不加显式 `to` 都能通过。改用 `getKeyframes()` 读隐式终值后，证伪才精确变红。

   ⚠️ **它会真的改源码再还原，所以自己也会成为故障源。** 被 Ctrl-C / SIGTERM 打断时
   （无 TTY 环境下超时杀进程也算）`finally` 不保证执行 → 替换留在源码里没人还原。
   这个状态很阴：下次跑会报一串「锚点失效」，把**「上次被打断」伪装成「用例过期」**，
   真正的死因就看不见了。实测踩过：两次被打断分别留下 `if (!rd) return 0;`（应为 `return null`）
   与 `那是随机高亮`（应为「那是相对你上次打开时档位变了」），当时只当是锚点腐烂。
   现在加了两道防护 —— **信号处理器收到信号先还原再退出（130）**，
   以及**开跑前体检全部锚点、缺一条就拒绝开跑（2）**。

   ⚠️ **另一个更隐蔽的陷阱：「一条 FAIL 都没有」不等于「守卫是假的」。** 工具半途崩了、
   起不来、或页面没加载成功，同样一条 FAIL 都不打印 —— 于是偶发崩溃会被误报成
   **「这条断言是假的」**，把人引去改一条本来没问题的断言。实测踩过：一次完整跑里
   「徽章不再用 llm-stats 源色」报「仍然全绿」，但单独跑、以及连跑它前面那条再跑它，
   **两次都精确变红**。所以判定必须三分：`变红` / `仍然全绿（假守卫）` /
   **`没跑完（结论不作数）`**。做法是要求被测工具打出**末尾必定出现**的收尾汇总
   （`selftest.js` 的 `／ FAIL `、`visual_check.js` 的 `截图目录：`、
   `mobile_check.js` 的 `手机端核验：`、`check_unranked.py` 的 `无名次核验：`），
   打不出来就不给结论。
   顺带修掉一个 Windows 坑：`subprocess(..., text=True)` 默认按本地编码解码，
   而 node 输出的是 UTF-8 —— 必须显式 `encoding='utf-8', errors='replace'`；
   Python 子进程还要给 `PYTHONIOENCODING=utf-8`，否则中文收尾汇总会乱码成「没跑完」。

   ⚠️ **靶子不止 `radar.js` / `radar.css` —— `tools/visual_check.js` 自己也是靶子，
   手机适配又新增了 `mobile_check.js` 的 6 条用例，2026-11-14 再加 2 条数据层用例
   （靶子 `tools/build_app.py` 与 `tools/snapshot.py`，跑 `check_unranked.py` 判定
   「拆了会不会变红」）。**
   为了跑得动 Python 守卫，`run()` 现在按后缀选解释器（`.py` 用 `sys.executable`）。
   守卫也会写出没信息量的产物，同样要被证伪。实测：`shot('17-newbadge')` 原先是整屏截图，
   与 `06-trend-pending` / `14-flash` 拍出来的 PNG **md5 完全相同**（都是「矩阵停在顶部」那一屏），
   等于什么也没记录 —— 而「靠形状传意」的元素（17px 宽的徽章）恰恰只能靠特写肉眼看。
   现在改成按首列按钮的 rect 裁框，并加了「裁剪框必须收在首列之内（不是整屏）」的断言守着它。
   裁框这件事后来又踩出两个坑（探针 `_shot/coord_probe.js` 留档可复现）：
   **① 可见带 = 包裹盒 ∩ 视口，不是包裹盒本身** —— `.tablewrap` 高 74vh，1600×900 下
   盒子自己伸到视口外（盒底 1282 > 900），只跟盒子比可见性，滚动条件永不触发，
   裁剪框整块出视口，`page.screenshot` 抛「Clipped area is either empty or outside the resulting image」
   （check_deploy.js 首次全量跑就崩在这）。**② 非 fullPage 截图的 `clip` 是视口坐标，
   不是文档坐标** —— playwright-core 源码 `trimClipToSize(clip, viewportSize)` +
   `Page.snapshotRect coordinateSystem:"Viewport"`，实测窗口滚 500px 后 `+scrollY` 必崩、
   rect 原值成功；`visual_check.js` 原来写的 `+ window.scrollX/scrollY` 只是恰好没滚过才没炸。

4. **`check_deploy.js`（38 项；带 `GITHUB_TOKEN` 时 53 项）** —— 前三层**全部在本地跑**，它们证明「源码是对的」，
   证明不了**「线上跑的就是这一份」**：Pages 可能还在部署、可能部署失败、
   Jekyll 可能吃掉某个文件（`_` 开头的目录线上就是 404）、也可能推了代码但线上还是上一版数据。
   这一层补的就是这段。推完 `git push` 跑一次：

   - **静态文件逐字节比对**：`index.html` + `scripts/*.js` + `styles/*.css` + `data/*.js`
     （清单由目录扫描得出，新增样式/脚本会自动进清单，不会因为忘了改脚本而漏检）。
     不一致时报出**首个不同处的行号 + 两侧原文**，给的是能定位的线索而不是一句"不一样"。
   - **线上数据自洽**：窗口默认值、带发布日期的模型数、`generatedAt` 与本地一致。
   - **线上真渲染**：无头浏览器打开线上页，核对矩阵行数、**有值格子数**、「新」徽章数
     —— 这三个数都用**独立重算**（另写一遍的口径，同 `verify_lmarena.py` 的思路）来比，
     而不是读页面上现成的值互相对照。
   - **本地渲染对照**：自己起一个随机端口的静态服务，把本地渲染出的
     `rows / cells / miss / filled / badges / models / win / gen / title / 脚注 / 已知缺口`
     逐项与线上对表。**这一项才是「线上真的和我本地一样」的直接证据。**
   - **线上 URL 覆盖实测**：`?new=0` 必须变 0 个徽章，`?new=3650` 必须放宽到全部有日期的行
     —— 证明运行时覆盖在**线上那份**里也好使，而不只是源码里有这行字。
   - **Pages 构建结论**（可选，需 `GITHUB_TOKEN`）：读 `/actions/runs` 的 **job/step 级**结论。

   ⚠️ **两个必须记住的坑，都写进源码注释了：**

   1. **线上文件比本地每行少 1 字节** —— 仓库里是 CRLF，Pages 出去是 LF。
      实测 `scripts/radar.js` 本地 68571 字节 / 1307 个 CRLF，线上 67264 字节 / 0 个 CRLF，
      **差值恰好 = 行数**。不先做行尾归一化就直接比，会把「同一份文件」全部判成不一致。
   2. **不要拿 `GET /pages` 或 `/pages/builds/latest` 判断部署成败** —— 那是 legacy 端点，
      会把「连推两次时前一次 deploy 被取消」记成 failed 且**不自我复位**，长期假报 `errored`
      （本仓库真踩过）。权威信号是 `/actions/runs` 里 `pages build and deployment` 的 job/step 结论。
      脚本走后者，并在输出里显式写「不看 `/pages`」。

   ⚠️ **它内部不起子进程。** 本机（WorkBuddy 沙箱）里 `execSync` / `execFileSync`
   一律抛 `spawnSync ... EBUSY` —— 连 `cmd.exe` 和 `git` 都起不来。所以取 HEAD 与远端 slug
   是**直接读 `.git/HEAD` / `.git/packed-refs` / `.git/config` 的文本**（也顺带去掉了
   「PATH 上必须有 git」这个隐含依赖）。

   代价：`check_deploy.js` 要联网 + 真浏览器，比前三层慢（实测 25~100s，取决于线上抓取），所以**不进 `run_all.py`**
   （每日管道不该依赖外部站点的可达性），也不进 `falsify.py` 的默认用例
   —— 它那条联网用例挂在 `FALSIFY_NET=1` 后面。

   ⚠️ **两次「推完立刻跑」的实测，各暴露一个坑：**

   1. **`--wait` 原先只等静态文件，不够。** 若这次提交没动清单里的文件（比如只改了 `tools/`），
      静态比对会立刻通过、`--wait` 等于没等，而部署其实还在跑 → 报出 3 条 FAIL
      （`run in_progress` / `Deploy to GitHub Pages → null`），看着像「线上坏了」。
      现在 `--wait` 的预算是**整轮共享**的，并且**也会等 Pages run 跑到 `completed`**，
      实测推完立刻跑等了 **2 分 05 秒**后 PASS。没带 `--wait` 又撞上中间态时，
      也会多打两行说清「这是正常的中间态，不是部署坏了」。
   2. **网络重试是隐形的，会让人以为脚本卡住。** 实测有一次 7 个文件抓了 **99 秒**
      而全程没有任何提示 —— 原因是本机走代理、偶发 502 后静默重试。
      现在每次重试都打一行 `! 线上取 xx 失败（HTTP 502），1.5s 后重试 2/3`，
      单次超时也从 30s 收到 20s。**慢得莫名其妙，和慢得有解释，是完全不同的两件事。**

   另：`Pages run` 的 **sha 是否等于 HEAD** 刻意**只打印、不判定** ——
   只改了 `tools/` 这类提交下，Pages 可能还没为这个 commit 起任务，
   把它判成失败就是误报。真正「线上 == 这一份」的证据是上面那段逐字节比对。

---

## 八、改代码前必读

这些都是**实测踩出来的**，不是理论推测。违反任何一条都会引入肉眼看不见的回归。

**硬规则**

1. **不合成任何跨源总分。** 四个源量纲不可换算，只做源内名次与源内百分位。
2. **跨源分歧度的分母是本页展示范围 N**，不是全库规模。
3. **每个名次都要能追溯来源。** 列头、tooltip、卡片都必须写明该值来自哪个源。
4. **成本不跨源换算**，各源各写各的单位（$/M token、$/任务、$/成功任务）。

**已知陷阱**

- **`transition` 在本项目里永不触发，必须用 `@keyframes`。**
  `renderMatrix()` 是 `t.innerHTML = h` 整块替换，全部格子节点（当前 2006 个）销毁重建；
  `transition` 要求「同一个元素」保存前一个值，新元素只有终值。
  实测：给每个 `td` 打身份标记，重渲染后**带标记的 = 0**；而 `@keyframes` 在**新建**节点上全部 `running`。
  技巧：`@keyframes` **只写 `from`、省略 `to`**，隐式 `to` 会取元素自身样式值，省得把六个档位色再抄一遍。

- **热力色在 `.cellbtn` 上，不在 `td` 上。** `td.cell` 的计算背景是 `rgba(0,0,0,0)`。
  要改色阶请改 `.q1–.q6`；给 `td` 铺背景对已有热力色无效，只会让空位 `·` 整块显形。

- **色阶 `alpha` 在深色底上有硬上限约 0.55。** 蓝 `#38bdf8` 合成到 `#14181d`、文字 `#e9eef4`：
  `0.30 → 8.23:1`、`0.55 → 4.54:1`（刚好过 AA）、`0.60 → 4.05:1` 破线。
  想靠拉大跨度换区分度，最多到 0.55。

- **悬停提亮会破坏色阶秩序。** 实测像素反解：静止时 `q1 = 0.292`、`q2 = 0.206`；
  用 `brightness(1.5)` 悬停时 `q1 = 0.419`、`q2 = 0.292` —— **悬停中的 q2 等于静止的 q1**，
  一行内的深浅关系在悬停瞬间失效。且 `filter` 连文字一起提亮（`#e9eef4 × 1.5` 直接截断成纯白）。
  现用 `brightness(1.14)` + 模型列左侧 3px 橙条来定位行，不动颜色。

- **`table.matrix` 是 `width:max-content; min-width:100%`，余量按各列 preferred width 的比例瓜分。**
  容器一旦宽于 `max-content`，余量会按比例灌给所有列，而**模型列 preferred 最大所以独吞大头**
  （实测容器 2080→3400 时模型列 411px→671px，整条死白）。
  给 `td` 写 `max-width` **无效**（auto 布局直接无视，实测仍 708px）。
  矩阵宽度因此被**封顶在 ~2100px**；首列宽度必须由 `--colmodel` 固定，否则余量会全灌进首列。

- **往首列塞任何东西，代价是「名字被截断」，不是「换行」。**
  `.mbtn` 是 `flex; gap:8px`，`.mname` 是 `flex:1; white-space:nowrap; text-overflow:ellipsis` ——
  它**永远不会换行**，只会提前变成省略号。所以插入一个元素要吃掉「自身宽度 + 一个新的 8px 间隙」，
  而且**必须用 `scrollWidth > clientWidth` 去量截断，量行高是量不出来的**。
  实测（1680px 视口、首列 319px）：名字富余宽度最小 **41.2px**；
  「新」徽章 17px + 间隙 8px = 25px，118 行一个都不会被截断（`visual_check.js` 实测零截断，
  且检测器会先自证伪：压窄首列后应报出 116/118 行截断）。
  想做 `NEW`（约 37px）或 `新 12d`（约 50px）就会开始截断。

- **给这个表格做浏览器自动化时，要滚的是 `.tablewrap`，不是窗口。**
  矩阵在 `.tablewrap`（`overflow:auto; max-height:74vh`）里自己滚；只滚 `window` 的话，
  目标行仍留在容器裁剪区外，`elementFromPoint` 点不到，鼠标会落到顶栏或 `.wrap` 上。
  还有两个连带坑：`tr.offsetTop` 相对的是 `<table>` 而不是文档（差一整个表头高度），
  要用 `getBoundingClientRect().top + scrollY`；`scroll` 事件派发**晚于**输入事件，
  滚完立刻悬停会被迟到的 `hideTip()` 把提示关掉 —— 所以要先滚、等约 400ms、再动鼠标。
  `visual_check.js` 里的 `hoverTip()` 就是按这三条写的，并且会先断言悬停点确实落在目标按钮上。

- **自检的 DOM 桩 `closest()` 是「选择器字符串全等」匹配。**
  所以 `radar.js` 里要写 `e.target.closest('[data-cell]') || e.target.closest('[data-model]')`，
  **不能**写成复合选择器 `closest('[data-cell], [data-model]')` —— 后者在桩里永远返回 `null`，
  测试会莫名其妙全红（真实浏览器里两者等价）。

- **手机端：首列写 `width:148px` 不生效，是 `.mname` 的 min-content 在撑。**
  `.mname` 是 `flex:1; white-space:nowrap` 的 flex 项 —— `min-width:0` 只管「能不能收缩」，
  管不到**表格 auto 布局算 min-content 时把整串长名字当成这一列的最小宽度**。
  实测：写 148px 量出来 228px；隐藏 `.mname` 立刻变 148px；
  改成 `flex:1 1 0; width:0; min-width:0` 后落到 148px，名字仍由 flex-grow 撑到 116px 并正常 ellipsis。

- **手机端：两行 sticky 表头的偏移要「量」，不能写死。**
  分组行在窄列下被内容撑到 45px（桌面是 26px），写死 `top:26px` 会让两行压字 23px；
  而量 `thead tr.grp th` 又会取到 `rowspan=2` 的角格（85px），把子类列头顶进 tbody、中间露出一排数字。
  正解是量 **`thead tr.grp` 这个 `<tr>` 本身**，把高度写进 `--grph`，CSS 用 `top:var(--grph)`；
  字体晚到 / 窗口变化还要重算。守卫断言也必须是 **`grp.bottom == sub.top`**（既无重叠也无缝隙），
  只写「不重叠」会漏掉拉开空档那次事故。

- **手机端：sticky 顶栏会盖住表格内部的表头。**
  嵌套滚动容器里表头钉的是「容器顶」而非「视口顶」，页面一滚，103px 高的 sticky 顶栏
  正好压在它上面 —— 列头等于白钉。手机上把 `.topbar` 改成 `position:static` 即可。
  守卫用 `elementFromPoint` 直接问「表头坐标上到底是谁」，比量 `top` 更贴近用户所见。

- **手机端：触屏没有 hover，而「这个名次来自哪个源」只在 tooltip 里。**
  `radar.js` 用 `pointer:coarse` 判定加了一条点按分支（点格子弹、再点收、点别处收、
  表格自身滚动也收），并把气泡夹在视口内；`scroll` 监听要用 **capture** 才接得到
  `.tablewrap` 自己的滚动（scroll 不冒泡）。这条不补，硬规则 3 在手机上就是空的。

- **守卫的指标选错，全绿也是假的（反复踩）。**
  ① 数「可见数据格」时数了全表 118 行 → 236 个，任何 `≥2` 都假绿；必须只数第一行。
  ② 「两行表头不重叠」只写了 `grp.bottom <= sub.top`，漏掉「中间露出一条数据」；
  正确性质是两者**相等**。③ 横滑后断言「≥3 格」是拍脑袋：列头文字长短不一，
  auto 布局下有些列被撑到 65px，206px 可见带里 legitimately 只放 2 格 ——
  改成「首个可见列从 #0 变成 ≥#3」，守的才是「能滑到别的维度」这件事。
  ④ `check_deploy.js` 的「本地与线上渲染一致」是**同义反复** —— 两边都显示旧变更条时照样全绿；
  真正要守的是「页面内嵌 changes 与当天 changes.json 同一基线」，已加进 `check_unranked.py`。

**开发循环**

```bash
# 改前端逻辑或数据（含合成层）
node tools/selftest.js
python tools/check_unranked.py

# 改样式（先起 8758 端口）—— 手机断点也要跑
node tools/visual_check.js
node tools/mobile_check.js

# 写完任何守卫后 —— 必须证明它会在被拆时变红
python tools/falsify.py

# 推完 —— 证明线上跑的就是刚推的这一份（不在 run_all.py 里）
node tools/check_deploy.js --wait=120
```

**本机环境陷阱：Node 里起不了子进程**

- **`execSync` / `execFileSync` 一律抛 `EBUSY`。** 实测连 `cmd.exe` 和 `git` 都 spawn 不起来
  （`spawnSync C:\Windows\system32\cmd.exe EBUSY`）。所以要在 Node 里拿 git 信息，
  得**直接读 `.git/HEAD`、`.git/packed-refs`、`.git/config` 的文本**，而不是调 `git`
  （`check_deploy.js` 就是这么做的，附带好处是不再依赖 PATH 上有没有 git）。
  同理**不要在守卫里用 `child_process`** —— 一旦本机的执行策略变化，守卫会以「跑不完」的形态挂掉，
  而按 `falsify.py` 的三态判定它只会被记成"没跑完"，真正的死因容易被忽略。

---

## 九、已知缺口

- **图像 / 视频两个大类只有 LMArena 一个源。** AA 的 image / video Elo 是异步加载的，抓不到；
  llm-stats 的图像/视频榜同为客户端渲染。这两个维度**分歧度全部为空**。
- **单个子类只有一个源时，分歧度无法计算**（当前 17 个子类里有 10 个如此），留空属正常。
- **页面上的名次走势是本站自建的。** LMArena / AA / LiveBench 都只提供「当下快照」，
  走势来自对 `snapshots/` 的逐日重算 —— 所以**只能从本站开始抓取的那天算起，再往前的补不回来**，
  且历史只记各榜前 40 名。当前快照 **5 天**（2026-09-21 起），微折线已开始绘制
  （`build_history.py` 实测 510/738 条序列可画，长度全部对齐 5）；只有 1 天时页面显示「积累中」、不画假线，
  这条降级路径由 `visual_check.js` 的 1 天夹具守着。
- **llm-stats 自带的 14 天名次变化被抓了、但前端没用。** 它提供 `rank_delta_14d`，
  抓取器与 `build_app.py` 已完整保留（落成 `delta14d` 字段，当前数据里 356 处字段、40 处有实际值），
  却**从未被读取**。这是一条现成的、比自建快照更早可用的历史信号，属于尚未开发的缺口。
- **「新」标识的覆盖是不完整的。** 四个源里**只有 llm-stats 提供发布日期**，矩阵 118 行里
  只有 66 行查得到（`releasedAt`），其余 52 行在源里根本没有这个模型 —— 它们不带标识，
  **但那不等于它们不新**。好在漏掉的行覆盖榜数全部 ≤3（Flux / Seedance / GPT Image
  这类长尾图像视频模型），头部模型是齐的。窗口默认 30 天，可用 `?new=NN` 覆盖。
  发布日期**不参与任何名次、原始分或分歧度的计算**。
- **同名不同实体不会自动合并。** 矩阵里存在同显示名、不同 id 的条目（例如 `qwen3.8` 覆盖 10 榜、
  `qwen3.8.27b` 覆盖 4 榜，二者都显示为「Qwen 3.8」，只有后者带「新」标识）。
  这是归一化规则的既有边界（`27B` 是参数量，不是版本号），排查时需要人工比对。
- **LMArena 数据取自官方站 `arena.ai`**（2026-12-30 起；此前为第三方镜像 `arena.atease.dev`）。
  官方站有 Cloudflare 挑战，curl/urllib 拿不到内容，必须由本地真实 Chrome 先抓页面 HTML；
  因此每日批处理（`tools/run_daily.bat`）会先跑 `grab_lmarena.js` 再跑 `run_all.py --lmarena-pages`。
  本机没装 Chrome / 配置里 cf_clearance 已失效（换出口 IP）时 LMArena 会抓取失败并以 stale 显示。
- **LiveBench 2026-10-23 升级 2.0，站点整个重做**（`fetch_livebench.py` 已重写适配）：
  旧静态文件从主站下架（404），新数据在 `data/<release>/` 下，release 列表解自站点 JS bundle；
  类别整套更换（新增 Long Agentic / Browser / Research / Design，**Instruction Following 与
  Mathematics 被删除**），`general.if` / `general.math` 两个子类因此改由 llm-stats 主源；
  Overall 从等权平均改为**加权平均**（权重在 `categories.json` 的 `_overall_weights`：
  Long Agentic ×2 / Coding ×1.5 / Design ×1.5），成本公式不变（已从 bundle 逐行核对）。
  2.0 的旗舰套件 Long Agentic 已接入 `agent.work` 子类（覆盖 16/26 行）。
- **同名模型跨源靠规则归一化**，推理强度变体（High / Max / thinking）已合并为同一条并保留最优名次。
  `normalize.py` 的别名表目前为空，**无法归一的模型会保持独立 id**；
  docstring 里提到的 `check_merge.py`（未匹配清单报告）**尚未实现** —— 排查合并问题时需要人工比对。
- **部署核验只覆盖「页面真正会加载的那 7 个文件」**（`index.html` + `scripts/*.js` +
  `styles/*.css` + `data/*.js`）。仓库里其它文件线上即使 404 也发现不了 —— 比如 `_` 开头的目录
  会被 Jekyll 吃掉（`_legacy/` 线上就是 404），页面不依赖它们，所以不算问题。
  另外字体走 Google Fonts，**跨域请求失败只记账不判错**，避免一个 CDN 抖动把部署判成坏的。
- **2026-12-09 起 llm-stats 源站整站 504，截至 12-10 仍未恢复，以「3 源新 + llm-stats 沿用 12-01」发布。**
  `api.zeroeval.com` 的 `/leaderboard/*` 全部返回 Cloudflare 504（`error_category=origin`、
  `retryable=true`、`owner_action_required=true`），命令行、浏览器 fetch、服务端 RSC 三条通道一致复现；
  首页 HTML 从数 MB 缩到 165KB、RSC 里已无模型数组（抓取器已改走后端 API，见上文）。这是源站故障，不是抓取代码问题。
  **经用户拍板**，用 `--only lmarena,aa,livebench` 发布：三个源为当日新数据，llm-stats 沿用 12-01，
  页面顶栏对 llm-stats 显示 stale，变更报告里它显示 0 变更 —— 不伪造新鲜度。
  代价：llm-stats 主源的几个子类（指令遵循 / 推理 / 数学 / 幻觉控制）以及「新」标识的发布日期仍是 12-01 的。
  等 API 恢复后重跑整条管道即可四源齐平 —— 届时快照链会自然接上。
  `run_all.py` 的四源全绿护栏**没有**为这次放宽（`chain_ok` 原样保留），本次只是用 `--only` 缩小了 results 集合。
- **2026-12-30 LMArena 切回官方站 `arena.ai`**（旧镜像 `arena.atease.dev` 自 12-20 对本机出口 IP
  一律 403，换节点/换 UA/浏览器直连均无解；换台湾节点后官方站可直连）：
  ① 网页是 Next.js RSC，榜单数据在 `self.__next_f.push(...)` 里，`fetch_lmarena.py` 重写为解析官方结构；
  ② 11 个 Elo 榜字段 `ranking/entries[]` 取 `rating`（取整）、半宽 CI、`rankUpper/rankLower`（小 大）、
  `votes`、`contextLength`（数值）、`license`（**具体许可证名**，二值化 open/proprietary，原名存 `extra.licenseText`）；
  ③ **agent 榜主指标官方已换成 Agent Arena Index**（积分制 1200~1500，榜首 Claude Fable 5.2 (Max) 1440.9），
  官方页不再提供旧「净改善度 %」字段，页面 headline/列单位改成 `index`；`snapshot.rows` 与带 `indexScore`
  的 `entries` 按 `contenderName` 对齐合并，子信号原始分存 `extra.signals`；
  ④ 官方不再有 `openrouter_id`/`detail_slug`，卡片「去试 · OpenRouter」链接消失（`openrouterId` 恒为 null），
  「榜单详情」改指官方模型页 `https://arena.ai/<榜路径>/models/<modelKey>`；官方无 country；
  ⑤ 出口 IP 换节点/被封时用 `node tools/grab_lmarena.js --headed` 人工过挑战一次即可续上。
  ⚠️ **教训**：不要复制用户日常 Chrome 的配置目录去跑——Chrome v20 (App-Bound) 加密的 Cookie
  换目录解不开会被直接删除（本次事故把用户 2843 条 Cookie 清空、密码库未动，需重新登录各站）；
  抓取专用配置放 `%LOCALAPPDATA%\llm-radar\arena-profile`，且 Playwright 必须去掉默认的
  `--no-sandbox` 并用真实 Chrome 版本 UA，否则带着 cf_clearance 也会被重新挑战。
- **2026-12-10 LMArena 镜像站两处改版**（`arena.atease.dev`，均已适配 + 守卫；**镜像通道已于 12-30 停用**）：
  ① **agent 榜主指标从「净改善度」换成「Agent Index」**（表头 Net Improvement → Agent Index，
  `score_val` 由 33.17 变成 1432 这类积分）。净改善度没删，挪到 `netImprovement_val`，
  经全榜 76 条验证与 rank 严格单调。本页 agent 维沿用「净改善度」口径以保历史可比，
  `fetch_lmarena.py` 的 agent 榜改取 `netImprovement_val`，Agent Index 存 `extra.agentIndex` 不丢信息；
  其它榜仍取 `score_val`（Elo）。退回旧值会把三位数渲染成 1432%（selftest 会红）。
  ② **`openrouter_id` 字段整体下线**（277/342 → 0/342），卡片「去试」链接消失。
  改用源站 `detail_slug` 精确推导（`anthropic--x` → `anthropic/x`），仅当命中
  `data/openrouter_models.json`（OpenRouter 公开 API 快照，474 个 id）才采信，且只补空位。
  命中 205/342 —— 未命中多是图像模型（OpenRouter 本就不收录）。**这是精确 id 对齐，不做名称模糊匹配**
  （见第 6 节「release_date 模糊匹配实测否决」的教训）。badge 语义不变。
- **2026-12-10 AA 代理 502 的应急通道**：本机代理 `Tunnel connection failed: 502` 连续 6 次挡住 urllib
  （直连超时、备用代理端口也不通），但 Playwright 浏览器走不同网络栈能拿到页面。
  `fetch_aa.py` 加 `--html-file` 显式输入通道：浏览器抓的 HTML 存盘后喂进去，RSC 解析 / 字段闸门 /
  覆盖率统计全部原样执行，只在 source.note 标注「浏览器应急通道」。**不静默 fallback** ——
  默认仍走网络，只有显式传参才用；`run_all.py` 对应加 `--aa-html`。
- **`mobile_check.js` 的字体时序（2026-12-10）**：守卫曾偶发 `--grph 46px / 行高 45px`（5 次中 2 次）。
  根因是守卫用 `domcontentloaded` + 数据格出现就测，此时 `document.fonts.ready` 的重排可能还没落地。
  修法是守卫测量前等字体就绪 + 两帧 RAF（业务代码 `radar.js` 无需改）—— 实测 5/5 稳定。
- **每日计划任务未注册**（Windows `schtasks.exe` 被本机安全策略拦截），
  目前靠手动执行 `tools/run_daily.bat`。

---

## 十、说明

个人自用项目，**数据版权归四个源站所有**，引用请注明原始来源。

页面不收录也不合成任何厂商官方宣传口径的分数 —— 所有数字都能追溯到上面四个源站的具体榜单。
