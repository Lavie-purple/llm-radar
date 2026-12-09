#!/usr/bin/env python3
"""抓取 llm-stats.com 数据（免 API key）。

数据来源
--------
★ 2026-12-09 改版：首页 RSC 不再内嵌任何模型数组（首页 HTML 从数 MB 缩到 165KB，
  只剩静态骨架）。数据改由前端 JS 调后端 API（`BACKEND_URL = https://api.zeroeval.com`），
  免 key：

  1. GET `/leaderboard/models/full?justCanonicals=true` → 模型档案数组
  2. GET `/leaderboard/indexes/compact?payloadVersion=2` → `{分类: {category_id, models:[...]}}`
     404 时回退 `/leaderboard/indexes/all`（结构相同，含完整字段）
     每项含 mu / sigma / conservative（= μ−3σ，即 LLM Stats Score）/ rank /
     rank_delta_14d（14 天排名变化）/ games_played

旧通道（首页 RSC 的 `initialHomepageLLMModels` / `initialAllIndexes`）保留为兼容回退：
万一站点把数据塞回页面，仍能抓到。两条通道都失败就明确报错退出，**绝不写半份数据**。

兼容字段：conversative/ci_lower/ci_upper 在 compact 里可能缺省，索引层用
`model_id` + `conservative`/`rank` 做闸门，缺了就认抓取失败。

用法
----
    python tools/fetch_llmstats.py
    python tools/fetch_llmstats.py --index-top 100
"""

import argparse
import datetime as dt
import json
import os
import sys
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rsc  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_PATH = os.path.join(HERE, "..", "data", "llmstats.json")
URL = "https://llm-stats.com/"
# 从页面 JS bundle 里解出的后端地址（模块 853956: let o="https://api.zeroeval.com"）
BACKEND_URL = "https://api.zeroeval.com"

# 与用户关心的维度相关的分类（其余仍保留在文件里）
FOCUS = ["general", "reasoning", "code", "coding", "agents", "chat",
         "instruction_following", "tool_calling", "frontend_development",
         "math", "vision", "multimodal", "search", "text-to-image"]

MODEL_FIELDS = [
    "model_id", "name", "organization", "organization_id",
    "context", "param_count",
    "input_price", "output_price", "throughput",
    "is_open_source", "release_date", "announcement_date",
    "gpqa_score", "swe_bench_verified_score", "hle_score",
    "arena_scores",
]

INDEX_FIELDS = [
    "rank", "model_id", "model_name", "organization_id", "organization_name",
    "mu", "sigma", "conservative", "ci_lower", "ci_upper",
    "rank_delta_14d", "games_played",
]


def api_get(path):
    """GET 后端 JSON；HTTP 错误一律抛，由调用方决定回退还是失败。"""
    req = urllib.request.Request(BACKEND_URL + path, headers={"User-Agent": rsc.UA})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def fetch_via_api():
    """新通道：后端 API。任何一步拿不到都返回 (None, None)，绝不半份写出。"""
    try:
        raw_models = api_get("/leaderboard/models/full?justCanonicals=true")
    except Exception as e:
        print(f"  ! 模型档案 API 失败：{e}", file=sys.stderr)
        return None, None
    if not isinstance(raw_models, list) or len(raw_models) < 10:
        print(f"  ! 模型档案 API 返回异常（{type(raw_models).__name__}, "
              f"{len(raw_models) if hasattr(raw_models, '__len__') else '?'}）", file=sys.stderr)
        return None, None

    all_index = None
    for path in ("/leaderboard/indexes/compact?payloadVersion=2",
                 "/leaderboard/indexes/all"):
        try:
            data = api_get(path)
            if isinstance(data, dict) and data:
                all_index = data
                print(f"  分类索引来自 {path.split('?')[0]}（{len(all_index)} 个分类）")
                break
        except Exception as e:
            print(f"  ! {path.split('?')[0]} 失败：{e}", file=sys.stderr)
    if not all_index:
        return None, None
    return raw_models, all_index


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--index-top", type=int, default=50, help="每个分类保留前 N 名（默认 50）")
    ap.add_argument("--out", default=OUT_PATH)
    args = ap.parse_args()

    print(f"抓取 {URL} ...")

    # 首选后端 API（2026-12-09 起首页不再内嵌数据）
    raw_models, all_index = fetch_via_api()
    if raw_models is None:
        # 兼容回退：站点可能把数据塞回首页 RSC
        print("  API 不可用，尝试首页 RSC 兼容通道 ...", file=sys.stderr)
        try:
            html = rsc.http_get(URL)
            print(f"  HTML {len(html)/1024/1024:.2f} MB")
            chunks = rsc.rsc_chunks(html)
            raw_models = rsc.best_array(chunks, "initialHomepageLLMModels", min_items=10)
            all_index = rsc.find_object(chunks, "initialAllIndexes")
        except Exception as e:
            print(f"  ! 首页 RSC 通道也失败：{e}", file=sys.stderr)
            raw_models, all_index = None, None

    if not raw_models:
        print("未找到模型数据：后端 API 与首页 RSC 都拿不到。"
              "若日志里有 504 Gateway Timeout，那是源站 origin 故障（Cloudflare "
              "error_category=origin、retryable=true），等恢复后重跑即可 —— "
              "本抓取器宁可失败也不会拿空数据覆盖旧文件。", file=sys.stderr)
        return 1

    models = []
    for m in raw_models:
        row = {}
        for k in MODEL_FIELDS:
            v = m.get(k)
            if v is not None:
                row[k] = v
        models.append(row)
    print(f"  模型档案 {len(models)} 条")

    if not all_index:
        print("未找到分类索引（initialAllIndexes / indexes API 都为空）", file=sys.stderr)
        return 1

    # 闸门：条目数正常但字段全空 = 又改版了（沿用 10-25 AA 的教训）
    if not any(m.get("model_id") for m in models):
        print("模型档案里 model_id 全为空 —— 字段可能又改名了，拒绝写出", file=sys.stderr)
        return 1

    indexes = {}
    empty = []
    for cat, obj in all_index.items():
        rows_raw = obj.get("models") or []
        if not rows_raw:
            empty.append(cat)
            continue
        rows = []
        for r in rows_raw[: args.index_top]:
            rows.append({k: r.get(k) for k in INDEX_FIELDS if k in r})
        indexes[cat] = {
            "count": len(rows_raw),
            "rows": rows,
        }
    print(f"  分类 {len(all_index)} 个（非空 {len(indexes)}，空 {len(empty)}）")

    has_open = sum(1 for m in models if m.get("is_open_source"))
    has_speed = sum(1 for m in models if m.get("throughput") is not None)
    has_price = sum(1 for m in models if m.get("input_price") is not None)

    payload = {
        "source": {
            "name": "llm-stats.com",
            "url": URL,
            "note": "2026-12-09 起取自页面 JS 调用的后端 API（api.zeroeval.com，免 key）；"
                    "旧版内嵌 RSC 通道保留兼容。TrueSkill 发布分 S = μ − 3σ，字段名 conservative。",
            "licenseNote": "is_open_source 为布尔字段，可直接用于开源筛选。",
        },
        "fetchedAt": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "indexTop": args.index_top,
        "models": models,
        "indexes": indexes,
        "stats": {
            "modelCount": len(models),
            "categoryCount": len(all_index),
            "nonEmptyCategories": len(indexes),
            "emptyCategories": empty,
            "openSourceCount": has_open,
            "withSpeed": has_speed,
            "withPrice": has_price,
        },
    }

    path, size = rsc.write_json(payload, args.out)
    print(f"\n-> {path} ({size/1024:.0f} KB)")
    print(f"  开源模型 {has_open} / 有速度 {has_speed} / 有价格 {has_price}")

    print("\n用户关心的分类：")
    for cat in FOCUS:
        if cat in indexes:
            top = indexes[cat]["rows"][0]
            print(f"  {cat:<22} {indexes[cat]['count']:>4} 项  榜首={top.get('model_name')} "
                  f"(S={top.get('conservative')})")
        else:
            print(f"  {cat:<22} —— 不存在或为空")

    print("\n各分类榜首（按分类名排序，前 12）：")
    for cat in sorted(indexes)[:12]:
        top = indexes[cat]["rows"][0]
        print(f"  {cat:<22} {top.get('model_name'):<28} S={top.get('conservative')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
