#!/usr/bin/env python3
"""抓取 LMArena 榜单数据（官方站 arena.ai）。

数据来源
--------
2026-12-30 起从第三方中文镜像 arena.atease.dev 切到**官方站 arena.ai**。
原因：镜像自 2026-12-20 起对本站出口 IP 一律返回 HTTP 403（9 字节 Forbidden），
换节点/换 UA/浏览器直连均无解；官方站 `lmarena.ai` 已 301 到 `arena.ai`，
且官方页是 Next.js 服务端渲染，RSC payload 内嵌完整结构化榜单
（`self.__next_f.push([1, "...JSON..."])`）。

官方站受 Cloudflare 保护（curl/urllib 直接请求会落到「请稍候…」挑战页），
所以需要先用 tools/grab_lmarena.js 以真实 Chrome 抓下各榜页面 HTML 到本地目录，
再用本脚本 `--pages-dir` 解析。解析与合成口径全部在这里，抓取通道只负责搬运 HTML。

官方站结构（2026-12-30 实测）
------------------------------
* 11 个 Elo 榜（text / vision / search / document / code / image-to-webdev /
  text-to-image / image-edit / text-to-video / image-to-video / video-edit）：
  payload 里 `leaderboard.entries[]` 每条形如
    {rank, rankUpper, rankLower, modelKey, modelDisplayName, rating,
     ratingUpper, ratingLower, votes, modelOrganization, license,
     inputPricePerMillion, outputPricePerMillion, contextLength, ...}
  其中 rankUpper 是区间里「更好的名次」（数值更小），rankLower 是更差的。
* agent 榜（/leaderboard/agent）：官方 2026-12 改版后主指标是 **Agent Arena
  Index**（积分制，榜首约 1440 分），payload 分两块：
    - `snapshot.rows[]`：rank / model / modelOrganization / license / 价格 /
      rankSpread{min,max} / signalScores（各子信号原始 0~1 分）
    - 另一处 `entries[]`（带 indexScore）：rank / indexScore /
      indexScoreCiLower / indexScoreCiUpper / signals
  两块按 contenderName 对齐。**官方已不再提供「净改善度（Net Improvement）」
  字段**（全页仅在 FAQ 里提到一句），只能以 Agent Index 为主指标。
  旧口径 0~100 的净改善度 → 新口径积分的切换会记入 README 与记忆。

字段映射（→ 本站 data/lmarena.json 的行结构）
--------------------------------------------
* model / displayName ← modelDisplayName（agent 榜 ← snapshot.rows[].model）
* vendor ← modelOrganization
* license：官方返回具体许可证名（Proprietary / MIT / Apache 2.0 / 各类社区许可）。
  本站只做二值判定：Proprietary（以及 '-' / 空 / other）→ 'proprietary'；
  其余 → 'open'。原始许可证名保留在 extra.licenseText，不丢信息。
* score：Elo 榜 ← rating；agent 榜 ← indexScore（Agent Index，积分）
* scoreCi：Elo 榜 ← (ratingUpper-ratingLower)/2 取整；agent ← (ciUpper-ciLower)/2 保留 1 位
* rankSpread ← "rankUpper rankLower"（与旧镜像字符串格式一致：小 大）
* votes ← votes（agent ← sessions）
* priceIn / priceOut ← inputPricePerMillion / outputPricePerMillion
* context ← contextLength（数值，前端自己格式化 M/K）
* detailSlug ← modelKey（官方模型页 URL 的尾段）
* openrouterId：官方页不提供 → 恒为 None（旧镜像的 detail_slug 精确推导失效）
* extra：licenseText、agent 榜的 signals 原始分

用法
----
    node tools/grab_lmarena.js                 # 先用浏览器把 12 页抓到 data/_lmarena_pages/
    python tools/fetch_lmarena.py --pages-dir data/_lmarena_pages
    python tools/fetch_lmarena.py --pages-dir data/_lmarena_pages --all
"""

import argparse
import datetime as dt
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_PATH = os.path.join(HERE, "..", "data", "lmarena.json")

# (榜键, 官方页面路径, 所属大类, 中文名, 主指标量纲, 官方模型页前缀)
BOARDS = [
    ("agent", "/leaderboard/agent", "agent", "Agent（Agent Index）", "index",
     "https://arena.ai/leaderboard/agent/models/"),
    ("text", "/leaderboard/chat/text", "chat", "文本对话", "elo",
     "https://arena.ai/leaderboard/chat/text/models/"),
    ("vision", "/leaderboard/chat/vision", "chat", "视觉多模态", "elo",
     "https://arena.ai/leaderboard/chat/vision/models/"),
    ("search", "/leaderboard/chat/search", "chat", "搜索增强", "elo",
     "https://arena.ai/leaderboard/chat/search/models/"),
    ("document", "/leaderboard/chat/document", "chat", "文档理解", "elo",
     "https://arena.ai/leaderboard/chat/document/models/"),
    ("code", "/leaderboard/code/webdev", "code", "前端开发", "elo",
     "https://arena.ai/leaderboard/code/webdev/models/"),
    ("image-to-webdev", "/leaderboard/code/image-to-webdev", "code", "图生网页", "elo",
     "https://arena.ai/leaderboard/code/image-to-webdev/models/"),
    ("text-to-image", "/leaderboard/image/text-to-image", "image", "文生图", "elo",
     "https://arena.ai/leaderboard/image/text-to-image/models/"),
    ("image-edit", "/leaderboard/image/image-edit/single-image", "image", "图像编辑", "elo",
     "https://arena.ai/leaderboard/image/image-edit/single-image/models/"),
    ("text-to-video", "/leaderboard/video/text-to-video", "video", "文生视频", "elo",
     "https://arena.ai/leaderboard/video/text-to-video/models/"),
    ("image-to-video", "/leaderboard/video/image-to-video", "video", "图生视频", "elo",
     "https://arena.ai/leaderboard/video/image-to-video/models/"),
    ("video-edit", "/leaderboard/video/video-edit", "video", "视频编辑", "elo",
     "https://arena.ai/leaderboard/video/video-edit/models/"),
]

DEC = json.JSONDecoder()
PUSH_RE = re.compile(r'self\.__next_f\.push\(\[1,\s*"((?:[^"\\]|\\.)*)"\]\)')


def rsc_payload(html):
    """把 Next.js 的 RSC 分片按顺序拼成文本（分片里可能是裸片段或 JSON 字符串）。"""
    parts = []
    for chunk in PUSH_RE.findall(html):
        try:
            parts.append(json.loads('"' + chunk + '"'))
        except Exception:  # noqa: BLE001
            parts.append(chunk)
    return "".join(parts)


def _entries_arrays(payload):
    """迭代 payload 里所有 `"entries":[` 数组（agent 页有 11 个）。"""
    pos = 0
    while True:
        i = payload.find('"entries":[', pos)
        if i < 0:
            return
        try:
            arr, _ = DEC.raw_decode(payload, i + len('"entries":'))
        except Exception:  # noqa: BLE001
            pos = i + 1
            continue
        yield arr
        pos = i + 1


def classify_license(text):
    """官方给的是具体许可证名；本站只分 proprietary / open 两档。"""
    if not isinstance(text, str):
        return "proprietary"
    t = text.strip().lower()
    if t in ("", "-", "proprietary", "closed", "unknown", "other"):
        return "proprietary"
    return "open"


def _num(v):
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    return v


def build_row(e, route):
    """把官方单条记录规整成统一行结构（Elo 榜与 agent 榜字段名不同，分别映射）。"""
    is_agent = route == "agent"
    if is_agent:
        disp = e.get("model")
        model_key = e.get("contenderName")
        lic_text = e.get("license")
        score = _num(e.get("indexScore"))
        cu, cl = _num(e.get("indexScoreCiUpper")), _num(e.get("indexScoreCiLower"))
        score_ci = round((cu - cl) / 2.0, 1) if cu is not None and cl is not None else None
        spread_obj = e.get("rankSpread")
        if isinstance(spread_obj, dict):
            lo, hi = _num(spread_obj.get("min")), _num(spread_obj.get("max"))
            spread = ("%d %d" % (lo, hi)) if lo is not None and hi is not None else None
        else:
            spread = None
        votes = e.get("sessions")
        price_in, price_out = _num(e.get("inputPricePerMillion")), _num(e.get("outputPricePerMillion"))
        context = None
        rank = e.get("rank")
        extra = {}
        signals = e.get("_signals") or {}
        if isinstance(signals, dict):
            raw = {}
            for k, v in signals.items():
                if isinstance(v, dict):
                    rs = _num(v.get("rawScore"))
                    if rs is not None:
                        raw[k] = round(rs, 4)
            if raw:
                extra["signals"] = raw
    else:
        disp = e.get("modelDisplayName")
        model_key = e.get("modelKey")
        lic_text = e.get("license")
        rating = _num(e.get("rating"))
        score = int(round(rating)) if rating is not None else None
        ru, rl = _num(e.get("ratingUpper")), _num(e.get("ratingLower"))
        score_ci = int(round((ru - rl) / 2.0)) if ru is not None and rl is not None else None
        a, b = e.get("rankUpper"), e.get("rankLower")
        spread = ("%d %d" % (a, b)) if isinstance(a, int) and isinstance(b, int) else None
        votes = e.get("votes")
        price_in, price_out = _num(e.get("inputPricePerMillion")), _num(e.get("outputPricePerMillion"))
        context = _num(e.get("contextLength"))
        rank = e.get("rank")
        extra = {}

    row = {
        "rank": rank if isinstance(rank, int) else None,
        "rankSpread": spread,
        "model": disp or model_key,
        "displayName": disp or model_key,
        "vendor": e.get("modelOrganization"),
        "license": classify_license(lic_text),
        "score": score,
        "votes": votes if isinstance(votes, int) else None,
        "country": None,
        "openrouterId": None,
        "huggingfaceId": None,
        "detailSlug": model_key,
    }
    if score_ci is not None:
        row["scoreCi"] = score_ci
    if price_in is not None:
        row["priceIn"] = price_in
        row["priceOut"] = price_out
    if context is not None:
        row["context"] = context
    if isinstance(lic_text, str) and lic_text.strip():
        extra["licenseText"] = lic_text.strip()
    if extra:
        row["extra"] = extra
    return row


def parse_elo(payload):
    """Elo 榜：取含 rating + modelDisplayName 的那个 entries 数组（最大的一个）。"""
    best = None
    for arr in _entries_arrays(payload):
        if arr and isinstance(arr[0], dict) and "rating" in arr[0] and "modelDisplayName" in arr[0]:
            if best is None or len(arr) > len(best):
                best = arr
    if not best:
        raise RuntimeError("官方页中未找到 Elo 榜单 entries（页面结构可能已改版）")
    return best, None


def parse_agent(payload):
    """agent 榜：合并带 indexScore 的 entries 与 snapshot.rows，按 contenderName 对齐。"""
    idx = None
    for arr in _entries_arrays(payload):
        if arr and isinstance(arr[0], dict) and "indexScore" in arr[0]:
            if idx is None or len(arr) > len(idx):
                idx = arr
    sentinel = '"snapshot":{"lastUpdated"'
    i = payload.find(sentinel)
    if not idx or i < 0:
        raise RuntimeError("agent 页中未找到 Agent Index entries / snapshot（页面结构可能已改版）")
    j = payload.find('"rows":[', i)
    if j < 0:
        raise RuntimeError("agent 页 snapshot 缺少 rows")
    snap, _ = DEC.raw_decode(payload, j + len('"rows":'))
    by = {r.get("contenderName"): r for r in snap if isinstance(r, dict)}
    m = re.search(r'"lastUpdated":"([^"]+)"', payload[i:i + 200])
    updated = m.group(1) if m else None
    merged = []
    for e in idx:
        base = dict(by.get(e.get("contenderName")) or {})
        base.update({k: v for k, v in e.items() if k != "signals"})
        base["_signals"] = e.get("signals") or {}
        if "model" not in base:
            base["model"] = e.get("contenderName")
        merged.append(base)
    return merged, updated


def scrape_page(path, route):
    """从本地 HTML 文件解析一个榜。"""
    with open(path, encoding="utf-8") as f:
        html = f.read()
    payload = rsc_payload(html)
    if route == "agent":
        raw_rows, updated = parse_agent(payload)
    else:
        raw_rows, updated = parse_elo(payload)
        m = re.search(r'"lastUpdated":"([^"]+)"', payload)
        updated = m.group(1) if m else None
    rows = [build_row(e, route) for e in raw_rows]
    rows.sort(key=lambda r: (r["rank"] is None, r["rank"] if isinstance(r["rank"], int) else 10 ** 9))
    return updated, rows, len(rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pages-dir", default=None,
                    help="arena.ai 各榜页面 HTML 所在目录（文件名 <榜键>.html，"
                         "由 tools/grab_lmarena.js 生成）")
    ap.add_argument("--top", type=int, default=30, help="每榜保留前 N 名（默认 30）")
    ap.add_argument("--all", action="store_true", help="抓全量，忽略 --top")
    ap.add_argument("--out", default=OUT_PATH)
    args = ap.parse_args()

    if not args.pages_dir or not os.path.isdir(args.pages_dir):
        print("缺少 --pages-dir：arena.ai 有 Cloudflare 挑战，不能直接 HTTP 抓取。\n"
              "先运行 `node tools/grab_lmarena.js` 把 12 个榜单页抓到 data/_lmarena_pages/，\n"
              "再执行 `python tools/fetch_lmarena.py --pages-dir data/_lmarena_pages`。",
              file=sys.stderr)
        return 2

    top = 0 if args.all else args.top

    boards = {}
    total = 0
    errors = []
    for route, path, group, label, unit, detail_base in BOARDS:
        fn = os.path.join(args.pages_dir, route + ".html")
        try:
            if not os.path.isfile(fn):
                raise FileNotFoundError("缺少页面 %s" % fn)
            updated, rows, full_count = scrape_page(fn, route)
        except Exception as e:  # noqa: BLE001
            errors.append("%s: %s" % (route, e))
            print("  ✗ %-18s %s" % (route, e), file=sys.stderr)
            continue

        if top and top > 0:
            rows = rows[:top]
        boards[route] = {
            "group": group,
            "label": label,
            "unit": unit,
            "route": path,
            "sourceUrl": "https://arena.ai" + path,
            "sourceUpdated": updated,
            "sourceFetchedAt": None,
            "detailBase": detail_base,
            "fullCount": full_count,
            "rows": rows,
        }
        total += len(rows)
        print("  ✓ %-18s %3d/%-4d 榜首=%s" %
              (route, len(rows), full_count, rows[0]["displayName"] if rows else "-"))

    if not boards:
        print("全部失败，未写出文件。", file=sys.stderr)
        return 1

    payload = {
        "source": {
            "name": "arena.ai",
            "note": "LMArena 官方站 arena.ai（2026-12-30 起从第三方镜像 arena.atease.dev 切回官方直抓；"
                    "镜像自 12-20 对本站 IP 返 403）。官方 text/vision 默认 style-controlled；"
                    "agent 榜主指标是 Agent Arena Index（积分制，非百分数）。",
            "officialUrl": "https://arena.ai/",
            "licenseNote": "官方给具体许可证名，本站二值化为 open / proprietary，原名保留在 extra.licenseText。",
        },
        "fetchedAt": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "top": top,
        "boards": boards,
        "stats": {
            "boardCount": len(boards),
            "totalRows": total,
            # 源站若给「预览版 / 票数不足」的记录算分但不给正式名次，仍如实留档并计数。
            "unrankedRows": sum(1 for b in boards.values() for r in b["rows"]
                                if not isinstance(r.get("rank"), int)),
        },
    }

    out_path = os.path.abspath(args.out)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=1)

    size = os.path.getsize(out_path)
    print("\n%d/%d 榜，%d 行 -> %s (%.0f KB)" % (len(boards), len(BOARDS), total, out_path, size / 1024))
    unranked = [(route, r.get("model")) for route, b in boards.items()
                for r in b["rows"] if not isinstance(r.get("rank"), int)]
    if unranked:
        print("⚠ %d 条记录源站未给正式名次（预览/未定榜），源数据保留、合成时跳过：" % len(unranked))
        for route, name in unranked[:8]:
            print("    %-18s %s" % (route, name))
    if errors:
        print("失败 %d 个：" % len(errors), file=sys.stderr)
        for e in errors:
            print("  - " + e, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
