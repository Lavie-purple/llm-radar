#!/usr/bin/env python3
"""抓取 Artificial Analysis 模型数据（免 API key）。

数据来源
--------
`artificialanalysis.ai/leaderboards/models` 页面内嵌的 RSC payload。
官方 API（`api/v2/data/llms/models`）需要 key，但页面内嵌数据同样完整：
272 个模型 × 38 字段，含 Intelligence Index、GDPval-AA、Terminal-Bench、
价格、输出速度、TTFT、端到端耗时与幻觉率。

2026-10 改版记录（本次踩过）
--------------------------
AA 把指标数组从 `"models"` 改名成 `"initialModels"`，`"models"` 退化成
709 条只有 slug/name/releaseSlug 的**名录**。按 key 名找数组会静默抓到名录
（HTTP 200、解析无异常、指标全空）。现在改成按「含 intelligenceIndex 字段」
找数组（rsc.best_metrics_array），并对指标覆盖率设闸门。
同时 `releaseDate` 不在指标数组里，在 `"releases"` 数组里（slug → releaseDate），
按 slug 关联；`effort` 字段整个从页面消失了，相关展示降级为无。

2026-10-27 二次改版
-------------------
首页 payload 把**全部 benchmark 明细字段下线**（hle / gpqa / critpt / lcr /
mmmuPro / ifbench / gdpvalNormalized / terminalBench21 / terminalBench40 /
analystAgent / apexAgents / itbenchSre / tau2 / tauBanking / scicode /
omniscienceAccuracy / omniscienceNonHallucination，共 17 个），只保留
Intelligence Index + **omniscience**（AA-Omniscience Index，站方口径：
答对 +1 / 答错 −1 / 弃权 0，−100~100，0 = 对错各半）+ 价格 + 速度。
实测 omniscience 与旧 accuracy/nonHallucination 不是线性关系（残差最大 13.5），
是站方换的口径，不是字段换算。FIELDS 里保留旧字段名做兼容：字段回来会自动接上。

2026-12-10 应急输入通道
----------------------
本机代理 `Tunnel connection failed: 502` 持续挡住 urllib 时，可用浏览器
（Playwright 走不同网络栈）抓到页面 HTML 存盘，再用 `--html-file` 喂给本脚本。
这只是**换输入来源**：RSC 解析、字段闸门、覆盖率统计全部原样执行，
并在 source.note 里标注为浏览器通道，保证可追溯。不会静默 fallback ——
只有显式传 `--html-file` 才走这条路径，默认仍走网络。

用法
----
    python tools/fetch_aa.py
    python tools/fetch_aa.py --all        # 不过滤 deprecated
    python tools/fetch_aa.py --html-file data/_probe_aa.html   # 代理故障应急
"""

import argparse
import datetime as dt
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rsc  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_PATH = os.path.join(HERE, "..", "data", "aa.json")
URL = "https://artificialanalysis.ai/leaderboards/models"

# 保留的字段（覆盖用户点名的 AA 指标）
FIELDS = [
    "slug", "name", "shortName", "modelCreatorName", "releaseDate",
    "isReasoning", "isOpenWeights", "deprecated", "contextWindowTokens",
    # 智能体 / 编码
    "gdpvalNormalized", "analystAgent", "apexAgents", "itbenchSre",
    "terminalBench21", "terminalBench40", "terminalbenchHard",
    "tau2", "tauBanking",
    # 通用能力 / 科学推理
    "intelligenceIndex", "intelligenceIndexIsEstimated",
    "lcr", "hle", "gpqa", "scicode", "ifbench", "critpt", "mmmuPro",
    # 事实性 / 幻觉
    "omniscience", "omniscienceAccuracy", "omniscienceNonHallucination",
    # 价格
    "price1mInputTokens", "price1mOutputTokens", "cacheHitPrice", "cacheWritePrice",
    # 速度 / 延迟
    "medianOutputTokensPerSecond",
    "medianTimeToFirstTokenSeconds", "medianTimeToFirstAnswerTokenSeconds",
    "medianEndToEndResponseTimeSeconds", "medianReasoningTimeSeconds",
]


def effort_label(m):
    """effort 在不同视图里可能是 dict({'label':...}) 也可能是纯字符串。"""
    e = m.get("effort")
    if isinstance(e, dict):
        return e.get("label")
    if isinstance(e, str):
        return e
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--all", action="store_true", help="保留 deprecated 模型")
    ap.add_argument("--out", default=OUT_PATH)
    ap.add_argument("--html-file", default=None,
                    help="应急：从本地 HTML 文件读取（代理故障时浏览器抓的页面），"
                         "解析与闸门逻辑不变；仅在显式指定时启用")
    args = ap.parse_args()

    via_browser = bool(args.html_file)
    if via_browser:
        import io
        with io.open(args.html_file, encoding="utf-8", errors="replace") as f:
            html = f.read()
        print(f"从本地 HTML 读取（浏览器应急通道）: {args.html_file}")
    else:
        print(f"抓取 {URL} ...")
        html = rsc.http_get(URL)
    if not html or "self.__next_f.push" not in html:
        print("HTML 为空或不含 RSC payload，拒绝写出", file=sys.stderr)
        return 1
    print(f"  HTML {len(html)/1024/1024:.2f} MB")

    chunks = rsc.rsc_chunks(html)
    # 按「含指标字段」找数组，不按 key 名 —— AA 2026-10 把指标数组从 models
    # 改名成 initialModels，models 沦为 709 条名录。见模块 docstring。
    raw = rsc.best_metrics_array(chunks, "intelligenceIndex", min_items=50)
    if not raw:
        print("未找到含指标的模型数组（AA 页面结构可能已改版）", file=sys.stderr)
        return 1

    print(f"  解析到 {len(raw)} 个模型条目（含 intelligenceIndex）")

    # releaseDate 在 releases 数组里（slug -> releaseDate），按 slug 关联。
    # 2026-10 起指标数组自身不再带这个字段。
    rel_map = {}
    for arr, _ in rsc.find_arrays(chunks, "releases", min_items=50):
        for r in arr:
            if r.get("slug") and r.get("releaseDate"):
                rel_map[r["slug"]] = r["releaseDate"]
    if rel_map:
        print(f"  releaseDate 映射收集到 {len(rel_map)} 条")

    # effort 字段只出现在另一个视图（字段较少的那份数组）里，单独收集后合并
    # 2026-10 改版后 effort 已从页面消失，这里保留兼容：找得到就合并，找不到就算了。
    effort_map = {}
    for arr, _ in rsc.find_arrays(chunks, "models", min_items=50):
        for m in arr:
            label = effort_label(m)
            if m.get("slug") and label:
                effort_map[m["slug"]] = label
    if effort_map:
        print(f"  effort 映射收集到 {len(effort_map)} 条")

    rows = []
    skipped_dep = 0
    for m in raw:
        if not args.all and m.get("deprecated"):
            skipped_dep += 1
            continue
        row = {}
        label = effort_label(m) or effort_map.get(m.get("slug"))
        if label:
            row["effort"] = label
        rd = rel_map.get(m.get("slug"))
        if rd:
            row["releaseDate"] = rd
        for k in FIELDS:
            if k in ("deprecated", "releaseDate"):
                continue
            v = m.get(k)
            if v is not None:
                row[k] = v
        rows.append(row)

    # 统计
    has_idx = sum(1 for r in rows if r.get("intelligenceIndex") is not None)
    has_omni = sum(1 for r in rows if r.get("omniscience") is not None)
    has_gdp = sum(1 for r in rows if r.get("gdpvalNormalized") is not None)
    has_price = sum(1 for r in rows if r.get("price1mInputTokens") is not None)
    has_speed = sum(1 for r in rows if r.get("medianOutputTokensPerSecond") is not None)

    # 字段级闸门：条目数正常但指标全空，正是 2026-10 改版那次的形态
    #（抓到 709 条名录、intelligenceIndex 0 条）。health.py 只数条目数，
    # 这种「条目暴涨但字段全空」它只会 WARN 不会 FAIL —— 闸门必须设在抓取器里。
    if has_idx == 0:
        print(f"抓到 {len(rows)} 个条目但 intelligenceIndex 全为空"
              " —— 指标数组可能又改名了，拒绝写出", file=sys.stderr)
        return 1
    # omniscience 是「幻觉控制」子类的唯一来源，全空时页面会凭空少一个子类 ——
    # 这是站方产品事件（可能下线了该指标），不拒绝写出，但必须显式喊出来。
    if has_omni == 0:
        print("⚠️ omniscience 全为空 —— 「幻觉控制」子类将无数据，"
              "AA 可能下线了 AA-Omniscience（或又改了字段名）", file=sys.stderr)
    # 2026-10-27 起明细 benchmark 字段整体下线是**已知状态**，不再逐个喊；
    # 若哪天它们回来了，这里也会如实显示非零。
    if has_gdp > 0:
        print(f"  （GDPval 明细字段回来了：{has_gdp} 个有值 —— 可考虑在 build_app 加回该列）")

    payload = {
        "source": {
            "name": "artificialanalysis.ai",
            "url": URL,
            "note": "解析自页面内嵌 RSC payload，未使用官方 API（免 key）。"
                    "Intelligence Index 版本请以站方标注为准。"
                    + ("本次经浏览器应急通道抓取（本机代理 502），解析口径相同。"
                       if via_browser else ""),
            "licenseNote": "isOpenWeights 字段区分开放权重与闭源；官方另有 Openness Index。",
        },
        "fetchedAt": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "count": len(rows),
        "coverage": {
            "intelligenceIndex": has_idx,
            "omniscience": has_omni,
            "gdpval": has_gdp,
            "price": has_price,
            "speed": has_speed,
        },
        "models": rows,
    }

    path, size = rsc.write_json(payload, args.out)
    print(f"\n{len(rows)} 个模型（跳过 deprecated {skipped_dep}）-> {path} ({size/1024:.0f} KB)")
    print(f"  有 Intelligence Index : {has_idx}")
    print(f"  有 AA-Omniscience     : {has_omni}")
    print(f"  有 GDPval-AA          : {has_gdp}")
    print(f"  有价格                : {has_price}")
    print(f"  有输出速度            : {has_speed}")

    # 抽查
    print("\nIntelligence Index 前 8：")
    top = sorted([r for r in rows if r.get("intelligenceIndex") is not None],
                 key=lambda r: -r["intelligenceIndex"])[:8]
    for r in top:
        print(f"  {r['intelligenceIndex']:>6.2f}  {r.get('shortName') or r['name']:<44} "
              f"effort={str(r.get('effort')):<8} "
              f"${r.get('price1mInputTokens')}/${r.get('price1mOutputTokens')}  "
              f"{r.get('medianOutputTokensPerSecond', 0):.0f} tok/s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
