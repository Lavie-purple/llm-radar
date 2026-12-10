#!/usr/bin/env python3
"""抓取 LMArena 榜单数据（经 arena.atease.dev 中文镜像）。

数据来源
--------
镜像页是 Next.js 服务端渲染，榜单数据以 RSC payload 内嵌在 HTML 里
（`self.__next_f.push([1, "...JSON..."])`）。解析该 JSON 比解析 HTML 表格更可靠：

  * 字段是结构化的（数值字段直接给 `*_val`，不用自己正则拆 "1506±5"）
  * 带 `license` 字段（open / proprietary）—— 开源筛选的依据
  * 是全量数据（text 榜 402 个模型），不限于页面首屏的 15 行

⚠️ 该镜像为第三方（非 LMArena 官方）。数据口径：镜像同步官方默认视图，
而官方自 2025-05-16 起 text / vision arena 默认即 style-controlled。

2026-12-10 镜像改版记录（本次踩过）
----------------------------------
1. agent 榜主指标从「净改善度」换成「Agent Index」（score_val 由 33.17 变成
   1432 这类积分，表头 Net Improvement -> Agent Index）。净改善度未删，挪到
   netImprovement_val（0~100，经全榜 76 条验证与 rank 严格单调）。本页 agent 维
   沿用「净改善度」口径以保历史可比，故 agent 榜主指标改取 netImprovement_val，
   Agent Index 存 extra.agentIndex。其它榜仍是 Elo，取 score_val 不变。
2. openrouter_id 字段整体下线（277/342 -> 0/342），卡片「去试」链接消失。
   改用源站 detail_slug 精确推导（anthropic--x -> anthropic/x），仅当 id 命中
   data/openrouter_models.json（OpenRouter 公开 API 快照）才采信，且只补空位。
   这是精确 id 对齐，不做名称模糊匹配。未命中的多是图像模型（OpenRouter 本就不收录）。

用法
----
    python tools/fetch_lmarena.py              # 每榜 Top 30（默认）
    python tools/fetch_lmarena.py --top 15     # 每榜 Top 15
    python tools/fetch_lmarena.py --all        # 全量
"""

import argparse
import datetime as dt
import json
import os
import re
import sys
import time
import urllib.request

BASE = "https://arena.atease.dev"
HERE = os.path.dirname(os.path.abspath(__file__))
OUT_PATH = os.path.join(HERE, "..", "data", "lmarena.json")

# (路由, 所属大类, 中文名, 主指标量纲)
BOARDS = [
    ("agent", "agent", "Agent（净改善度）", "pct"),
    ("text", "chat", "文本对话", "elo"),
    ("vision", "chat", "视觉多模态", "elo"),
    ("search", "chat", "搜索增强", "elo"),
    ("document", "chat", "文档理解", "elo"),
    ("code", "code", "前端开发", "elo"),
    ("image-to-webdev", "code", "图生网页", "elo"),
    ("text-to-image", "image", "文生图", "elo"),
    ("image-edit", "image", "图像编辑", "elo"),
    ("text-to-video", "video", "文生视频", "elo"),
    ("image-to-video", "video", "图生视频", "elo"),
    ("video-edit", "video", "视频编辑", "elo"),
]

# agent 榜专属指标
AGENT_METRICS = [
    "confirmedSuccess",
    "praiseVsComplaint",
    "steerability",
    "bashRecovery",
    "toolHallucination",
    "costTaskP50",
    "outputTokensTaskP50",
]

DEC = json.JSONDecoder()
PUSH_RE = re.compile(r'self\.__next_f\.push\(\[1,\s*"((?:[^"\\]|\\.)*)"\]\)')


def fetch(url, retries=3, timeout=45):
    """带重试的 GET。"""
    last = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read().decode("utf-8", "replace")
        except Exception as e:  # noqa: BLE001
            last = e
            if attempt < retries - 1:
                time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"抓取失败 {url}: {last}")


def extract_initial_data(html):
    """从 RSC payload 中提取 initialData 对象。"""
    best = None
    for chunk in PUSH_RE.findall(html):
        if "initialData" in chunk and (best is None or len(chunk) > len(best)):
            best = chunk
    if best is None:
        return None
    # JS 字符串反转义
    raw = best.replace('\\"', '"').replace("\\\\", "\\")
    key = '"initialData":'
    i = raw.find(key)
    if i < 0:
        return None
    j = raw.index("{", i + len(key))
    obj, _ = DEC.raw_decode(raw, j)
    return obj


def parse_price(text):
    """'$$10 / $50' -> (10.0, 50.0)。N/A 或残缺时返回 (None, None)。"""
    if not text or text.strip() in ("N/A", ""):
        return None, None
    t = text.strip()
    if t.startswith("$"):
        t = t[1:]
    parts = [p.strip().lstrip("$").strip() for p in t.split("/")]
    vals = []
    for p in parts[:2]:
        try:
            vals.append(float(p))
        except ValueError:
            vals.append(None)
    while len(vals) < 2:
        vals.append(None)
    if vals[0] is None and vals[1] is None:
        return None, None
    return vals[0], vals[1]


def build_row(m, route=None, or_ids=None):
    """把镜像的原始记录规整成统一行结构。

    2026-12-10 镜像改版适配：
    * agent 榜主指标从「净改善度」换成「Agent Index」（score_val=1432 这类积分），
      净改善度挪到 netImprovement_val（33.17，0~100 百分数，与 rank 严格单调）。
      本页 agent 维沿用既有「净改善度」口径（历史可比、语义清晰），故 agent 榜
      主指标改取 netImprovement_val；Agent Index 存入 extra.agentIndex 不丢信息。
      其它榜仍是 Elo，照旧取 score_val。
    * openrouter_id 字段整体下线（277/342 -> 0/342）。用源站自带的 detail_slug
      精确推导 OpenRouter id（anthropic--x -> anthropic/x），仅当 id 在公开模型
      列表里才采信；这是精确 id 对齐，不是名称模糊匹配。仅补空位，不覆盖源站值。
    """
    is_agent = route == "agent"

    score = m.get("score_val")
    score_ci = m.get("score_ci")
    if is_agent:
        ni = m.get("netImprovement_val")
        if ni is not None:
            score = ni  # 主指标：净改善度（百分数）
            score_ci = m.get("netImprovement_ci")
        # Agent Index（积分制）保留为附加信息

    or_id = m.get("openrouter_id")
    slug = m.get("detail_slug")
    if not or_id and slug and or_ids:
        cand = slug.replace("--", "/", 1)
        if cand in or_ids:
            or_id = cand

    row = {
        "rank": m.get("rank"),
        "rankSpread": m.get("rankSpread"),
        "model": m.get("model"),
        "displayName": m.get("display_name") or m.get("model"),
        "vendor": m.get("vendor_override") or m.get("vendor"),
        "license": m.get("license"),
        "score": score,
        "votes": m.get("votes_val"),
        "country": m.get("country"),
        "openrouterId": or_id,
        "huggingfaceId": m.get("huggingface_id"),
        "detailSlug": slug,
    }

    if score_ci is not None:
        row["scoreCi"] = score_ci

    price_in, price_out = parse_price(m.get("price"))
    if price_in is not None:
        row["priceIn"] = price_in
        row["priceOut"] = price_out

    ctx = m.get("context")
    if ctx and ctx != "N/A":
        row["context"] = ctx

    extra = {}
    for key in AGENT_METRICS:
        val = m.get(key + "_val")
        if val is None:
            continue
        extra[key] = val
        ci = m.get(key + "_ci")
        if ci is not None:
            extra[key + "Ci"] = ci
    if is_agent and isinstance(m.get("score_val"), (int, float)):
        extra["agentIndex"] = m["score_val"]
        if m.get("score_ci") is not None:
            extra["agentIndexCi"] = m["score_ci"]
    if extra:
        row["extra"] = extra

    return row


OR_PATH = os.path.join(HERE, "..", "data", "openrouter_models.json")


def load_openrouter_ids(path=OR_PATH):
    """读 OpenRouter id 缓存快照；不存在或损坏时返回空集（不影响主抓取）。"""
    try:
        with open(path, encoding="utf-8") as f:
            doc = json.load(f)
        return set(doc.get("ids") or [])
    except Exception:  # noqa: BLE001
        return set()


def scrape_board(route, top, or_ids=None):
    url = f"{BASE}/{route}/"
    html = fetch(url)
    data = extract_initial_data(html)
    if not data:
        raise RuntimeError("页面中未找到 initialData（镜像可能已改版）")
    models = data.get("models") or []
    rows = [build_row(m, route, or_ids) for m in models]
    if top and top > 0:
        rows = rows[:top]
    return data.get("meta") or {}, rows, len(models)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--top", type=int, default=30, help="每榜保留前 N 名（默认 30）")
    ap.add_argument("--all", action="store_true", help="抓全量，忽略 --top")
    ap.add_argument("--out", default=OUT_PATH)
    args = ap.parse_args()

    top = 0 if args.all else args.top

    or_ids = load_openrouter_ids()
    print(f"OpenRouter id 缓存 {len(or_ids)} 条（用于补全去试链接）")

    boards = {}
    total = 0
    errors = []

    for route, group, label, unit in BOARDS:
        try:
            meta, rows, full_count = scrape_board(route, top, or_ids)
        except Exception as e:  # noqa: BLE001
            errors.append(f"{route}: {e}")
            print(f"  ✗ {route:<18} {e}", file=sys.stderr)
            continue

        boards[route] = {
            "group": group,
            "label": label,
            "unit": unit,
            "route": f"/{route}/",
            "sourceUrl": meta.get("source_url"),
            "sourceUpdated": meta.get("last_updated"),
            "sourceFetchedAt": meta.get("fetched_at"),
            "fullCount": full_count,
            "rows": rows,
        }
        total += len(rows)
        print(f"  ✓ {route:<18} {len(rows):>3}/{full_count:<4} 榜首={rows[0]['displayName'] if rows else '-'}")

    if not boards:
        print("全部失败，未写出文件。", file=sys.stderr)
        return 1

    payload = {
        "source": {
            "name": "arena.atease.dev",
            "note": "LMArena 官方榜单的第三方中文镜像。官方自 2025-05-16 起 text/vision 默认即 style-controlled。",
            "officialUrl": "https://lmarena.ai/",
            "licenseNote": "license 字段区分 open / proprietary，可直接用于开源筛选。",
        },
        "fetchedAt": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "top": top,
        "boards": boards,
        "stats": {
            "boardCount": len(boards),
            "totalRows": total,
            # 源站会给「预览版 / 票数不足」的记录算 Elo 但不给正式名次
            # （2026-11-14 code 榜首次出现）。保留在源数据里留档，由 build_app.py
            # 跳过；写进 stats 是为了让 health / 守卫能看见，不做静默改版。
            "unrankedRows": sum(1 for b in boards.values() for r in b['rows']
                                if not isinstance(r.get('rank'), int)),
        },
    }

    out_path = os.path.abspath(args.out)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=1)

    size = os.path.getsize(out_path)
    print(f"\n{len(boards)}/{len(BOARDS)} 榜，{total} 行 -> {out_path} ({size/1024:.0f} KB)")
    unranked = [(route, r.get('model')) for route, b in boards.items()
                for r in b['rows'] if not isinstance(r.get('rank'), int)]
    if unranked:
        print(f"⚠ {len(unranked)} 条记录源站未给正式名次（预览/未定榜），"
              f"源数据保留、合成时跳过：")
        for route, name in unranked[:8]:
            print(f"    {route:<18} {name}")
    if errors:
        print(f"失败 {len(errors)} 个：", file=sys.stderr)
        for e in errors:
            print("  - " + e, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
