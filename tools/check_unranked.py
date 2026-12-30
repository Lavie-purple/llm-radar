"""无名次记录守卫 —— 数据层「每个名次都要能追溯来源」的守门员。

背景（2026-11-14）：LMArena code 榜新进一条「预览版」记录，源站算了 Elo
（1668）却把 rank 置为 null、票数 N/A，而且官方名次序列是 1..17, 18..29
—— 它不占名次。旧代码拿 None 和 int 一起 sort，直接 TypeError 崩掉整条管道。
本站不能按位置补一个假名次（那会把后面 12 个名次全挤错位），所以合成层
必须把「源站没给名次」的行挡在源索引之外。

这里用**注入夹具**直接调 build_lmarena()，不依赖重跑管道、也不依赖当天
源站是否恰好又出现无名次行 —— 活跃路径在「没有无名次行」时根本不执行，
那种守卫全绿也是假的。同时扫一遍 app.json，守住产物里每一个 rank 都是整数。

后来又加了一项产物一致性：页面内嵌的 APP.changes 必须与当天 changes.json
同一基线。管道顺序是 build_app → snapshot，前者读到的永远是上一轮变更报告
（2026-11-14 实测页面显示「基线 10-27→11-02」而数据已是 11-14），
靠 snapshot.py 的 sync_changes_to_app() 回写修正。

收尾汇总「无名次核验：」是 falsify.py 判定「跑完了没」用的，别删。
"""
import copy
import importlib.util
import io
import json
import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
TOOLS = os.path.join(ROOT, 'tools')
sys.path.insert(0, TOOLS)
from normalize import canonical  # noqa: E402

fails = 0
total = 0


def check(cond, name, detail=''):
    global fails, total
    total += 1
    print(('  ok   ' if cond else '  FAIL ') + name + ((' — ' + detail) if detail else ''))
    if not cond:
        fails += 1


def load(path):
    return json.load(io.open(path, encoding='utf-8'))


def main():
    spec = importlib.util.spec_from_file_location(
        'build_app_probe', os.path.join(TOOLS, 'build_app.py'))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)          # main() 在 __main__ 保护里，不会跑管道

    # ① 注入夹具：真实源数据 + 一条源站没给名次的记录
    raw = load(os.path.join(ROOT, 'data', 'lmarena.json'))
    probe = copy.deepcopy(raw)
    board = 'code'
    fixture = copy.deepcopy(probe['boards'][board]['rows'][0])
    fixture['rank'] = None
    fixture['model'] = '____UNRANKED_FIXTURE____'
    fixture['displayName'] = fixture['model']
    fixture['votes'] = 'N/A'
    probe['boards'][board]['rows'].insert(5, fixture)

    expected = sum(1 for r in probe['boards'][board]['rows']
                   if isinstance(r.get('rank'), int))
    out = m.build_lmarena(probe)
    got = out[board]['rows']
    check(all(isinstance(r['rank'], int) for r in got),
          '源索引里每一条名次都是整数（无名次行不进索引）',
          '共 %d 行' % len(got))
    check(len(got) == expected,
          '注入的无名次行被过滤，且没误删有名次行',
          '得到 %d / 应有 %d' % (len(got), expected))
    check(expected < len(probe['boards'][board]['rows']),
          '夹具确实制造了无名次行（否则这条守卫是空跑）',
          '%d / %d' % (expected, len(probe['boards'][board]['rows'])))

    # ② 产物不变量：app.json 里每个 rank 都必须是整数
    app = load(os.path.join(ROOT, 'data', 'app.json'))
    n = 0
    bad = []
    for sk, sc in (app.get('subcats') or {}).items():
        for row in sc.get('rows', []):
            for src, v in (row.get('values') or {}).items():
                for rec in [v] + (v.get('sub') or []):
                    n += 1
                    if not isinstance(rec.get('rank'), int):
                        bad.append('%s/%s/%s=%r' % (sk, row.get('id'), src, rec.get('rank')))
    check(n > 0, 'app.json 里扫到了名次字段（不是空扫）', '%d 处' % n)
    check(not bad, '产物里没有非整数名次', ', '.join(bad[:4]))

    # ③ 抓取层可见性：源数据自己要记录有几条无名次行，不做静默改版
    lm = load(os.path.join(ROOT, 'data', 'lmarena.json'))
    check('unrankedRows' in (lm.get('stats') or {}),
          '抓取器把无名次行数写进 stats（不静默）',
          str((lm.get('stats') or {}).get('unrankedRows')))

    # ④ 报警器别被静默掉（10-27 那次 KeyError 的教训）
    src = io.open(os.path.join(TOOLS, 'build_app.py'), encoding='utf-8').read()
    check('数据层错误：子类' in src,
          '合成层保留了无名次的显式报错（不是只靠 TypeError）')

    # ⑤ 变更报告不能慢一轮：APP.changes 必须与当天 changes.json 同一基线、同一计数
    ch = load(os.path.join(ROOT, 'data', 'changes.json'))
    ach = app.get('changes') or {}
    check(ach.get('current') == ch.get('current') and ach.get('previous') == ch.get('previous'),
          '页面内嵌变更报告与 changes.json 同一基线（不是上一轮）',
          'APP=%s→%s / 文件=%s→%s' % (ach.get('previous'), ach.get('current'),
                                     ch.get('previous'), ch.get('current')))
    check(ach.get('summary') == ch.get('summary'),
          '页面内嵌的变更计数也同步',
          '%s / %s' % (ach.get('summary'), ch.get('summary')))
    snap_src = io.open(os.path.join(TOOLS, 'snapshot.py'), encoding='utf-8').read()
    calls = len(re.findall(r'^\s+sync_changes_to_app\(payload\)$', snap_src, re.M))
    check(calls >= 2,
          'snapshot.py 两个分支都保留了变更回写调用（别静默掉）',
          '%d 处' % calls)

    # ⑤b 变更报告的名次差值不许拿 None 相减（2026-12-13 真实崩过：抓取端已过滤
    # 无名次行，但 diff 层按快照里的原始名次相减，None - int 直接 TypeError，
    # changes.json 停在前一天、app.json 已是新数据 —— 页面变更报告说谎。）
    # 夹具三态：一个人从有名次变成 None（记 unranked，不算变动）、
    # 一个人真的换了名次（必须仍算出 delta）、一个人名次没变（不许出现）。
    spd = importlib.util.spec_from_file_location(
        'snapshot_probe', os.path.join(TOOLS, 'snapshot.py'))
    sm = importlib.util.module_from_spec(spd)
    spd.loader.exec_module(sm)          # main() 在 __main__ 保护里，不会跑
    prev_doc = {'boards': {'code': {'rows': [
        {'model': 'M_LOST', 'rank': 7},
        {'model': 'M_MOVED', 'rank': 9},
        {'model': 'M_SAME', 'rank': 4},
    ]}}}
    cur_doc = {'boards': {'code': {'rows': [
        {'model': 'M_LOST', 'rank': None},
        {'model': 'M_MOVED', 'rank': 3},
        {'model': 'M_SAME', 'rank': 4},
    ]}}}
    try:
        dl = sm.diff_lmarena(prev_doc, cur_doc)
        crashed = None
    except Exception as e:              # noqa: BLE001
        dl, crashed = None, repr(e)
    check(crashed is None, 'diff_lmarena 遇到名次 None 不崩', crashed or '')
    bd = ((dl or {}).get('boards') or {}).get('code') or {}
    unk = {u['model'] for u in (bd.get('unranked') or [])}
    mv = {x['model']: x for x in (bd.get('moved') or [])}
    check(unk == {'M_LOST'},
          '名次从 int 变 None 记进 unranked，不编造 delta',
          str(sorted(unk)))
    check(not [u for u in (bd.get('unranked') or []) if u.get('model') == 'M_MOVED'],
          '真名次变动不会被误塞进 unranked')
    check(mv.get('M_MOVED', {}).get('delta') == -6,
          '真名次变动仍算出 delta（守卫不是只看「不崩」）',
          str(mv.get('M_MOVED')))
    check('M_SAME' not in mv and 'M_SAME' not in unk,
          '名次没变的模型不出现在任何变更列表')

    # ⑥ AA 变更报告的键必须与合成层同一把尺子（2026-12-01 源站下线 slug）
    # 注入夹具：同样两个人，一个有 slug 一个没有，canonical(name) 必须给出同一 id。
    # 若 diff 退回按 slug，整份 AA 会被误判成「全掉出 + 全新增」。
    sp = importlib.util.spec_from_file_location(
        'snapshot_probe', os.path.join(TOOLS, 'snapshot.py'))
    sn = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(sn)
    fixture_a = {"models": [{"name": "Alpha 2 Pro", "slug": "a", "intelligenceIndex": 50}]}
    fixture_b = {"models": [{"name": "Alpha 2 Pro", "intelligenceIndex": 52}]}
    # 异常也算失败（拆掉修复后 ids_aa 会对无 slug 夹具抛 KeyError）——
    # 崩溃不能让整条守卫「没跑完」，必须落成可见的 FAIL。
    try:
        ka = sn.ids_aa(fixture_a)
        kb = sn.ids_aa(fixture_b)
    except Exception:
        ka, kb = {}, {}
    check(bool(ka) and bool(kb) and set(ka) == set(kb),
          'AA diff 在无 slug 时仍给出与有 slug 相同的 id（源站随时可能下线字段）',
          '%s / %s' % (list(ka), list(kb)))
    check(set(ka) == {canonical('Alpha 2 Pro')[0]},
          'AA diff 的键是 canonical(name)，与合成层 build_aa 同一把尺子',
          str(list(ka)))
    # 真实数据自证：本轮 aa.json 确实没有 slug，这条守卫不是空跑
    aa_now = load(os.path.join(ROOT, 'data', 'aa.json'))
    check(len(aa_now.get('models') or []) > 0 and
          not any(m.get('slug') for m in aa_now['models']),
          '当前 AA 数据确实没有 slug（夹具针对的是真实故障，不是假想）',
          '%d 条模型' % len(aa_now.get('models') or []))

    # ⑦ 抓取失败时不得写快照/变更/走势（2026-12-01、12-09 两次踩坑）
    # 静态守不住时序，但能守住「链条条件包住下游调用」这个结构不变量：
    # 把 chain_ok 判断拆掉、或让 snapshot/build_history 跑在判断之外，立刻变红。
    run_src = io.open(os.path.join(TOOLS, 'run_all.py'), encoding='utf-8').read()
    check('chain_ok = ok == len(results) and results and health_ok' in run_src,
          '管道保留了「四源全绿 + 体检通过」的链条条件')
    tail = run_src.split('chain_ok = ok == len(results) and results and health_ok')[-1]
    snap_calls = [m.start() for m in re.finditer(r'run\("snapshot\.py"', tail)]
    hist_calls = [m.start() for m in re.finditer(r'run\("build_history\.py"', tail)]
    body = tail.split('elapsed = (dt.datetime.now()')[0]
    in_chain = body.count('if chain_ok') >= 2
    # 关键：必须有「非 chain_ok 时提前跳过」的显式分支。只查 if chain_ok 的出现次数
    # 是假断言 —— 把 `if not chain_ok:` 改成 `if True:` 那分支就永不执行，
    # 快照照写，而计数断言仍然全绿（2026-12-09 falsify 实测抓到）。
    guard = re.search(r'if\s+not\s+chain_ok\s*:\s*\n\s+print\([^\n]*快照', body)
    check(bool(snap_calls) and bool(hist_calls) and in_chain and bool(guard),
          '快照 / 变更 / 走势都在链条条件内（失败时不写旧数据基线）',
          'snapshot %d / history %d / if chain_ok %d / 跳过分支 %s' %
          (len(snap_calls), len(hist_calls), body.count('if chain_ok'),
           '有' if guard else '无'))

    # ⑧ llm-stats 2026-12-09 改走后端 API：抓取器必须认新结构，且 site_html
    # 里确实已无内嵌数据（否则这条守卫是空跑）
    fl_spec = importlib.util.spec_from_file_location(
        'fetch_llmstats_probe', os.path.join(TOOLS, 'fetch_llmstats.py'))
    fl = importlib.util.module_from_spec(fl_spec)
    fl_spec.loader.exec_module(fl)
    ls_src = io.open(os.path.join(TOOLS, 'fetch_llmstats.py'), encoding='utf-8').read()
    check(fl.BACKEND_URL == 'https://api.zeroeval.com' and
          '/leaderboard/indexes/compact' in ls_src and
          '/leaderboard/models/full' in ls_src,
          'llm-stats 抓取器认后端 API 新通道（首页 RSC 已无数据）')
    # 必须查闸门条件本身，不能只查错误文案 —— 把 `if not any(...)` 改成
    # `if False:` 文案还在但闸门永不触发（2026-12-09 falsify 实测抓到）。
    check('if not any(m.get("model_id") for m in models):' in ls_src,
          'llm-stats 保留 model_id 闸门（空数据不覆盖旧文件）')

    # ⑨ LMArena 2026-12-30 起改用官方站 arena.ai（镜像 IP 被封 + 官方改版）：
    # * Elo 榜映射 rating / ratingUpper·Lower / rankUpper·Lower / 价格 / 许可证
    # * agent 榜官方只给 Agent Arena Index（积分），不再有净改善度；两块数据按
    #   contenderName 对齐（snapshot.rows 有名字/厂牌/价格，entries 有 indexScore）
    fm_spec = importlib.util.spec_from_file_location(
        'fetch_lmarena_probe', os.path.join(TOOLS, 'fetch_lmarena.py'))
    fm = importlib.util.module_from_spec(fm_spec)
    fm_spec.loader.exec_module(fm)

    fixture_elo = {
        'rank': 1, 'rankUpper': 1, 'rankLower': 4,
        'modelDisplayName': 'GPT X (Max)', 'modelKey': 'gpt-x-max-abcd',
        'rating': 1550.81, 'ratingUpper': 1560.64, 'ratingLower': 1540.98,
        'votes': 5000, 'modelOrganization': 'OpenAI', 'license': 'Proprietary',
        'inputPricePerMillion': 8, 'outputPricePerMillion': 40, 'contextLength': 1000000,
    }
    row = fm.build_row(fixture_elo, 'text')
    check(row['score'] == 1551 and row['scoreCi'] == 10 and row['rankSpread'] == '1 4',
          'Elo 榜映射 rating / 置信区间 / 名次区间（rankUpper 在前）',
          'score=%s ci=%s spread=%s' % (row['score'], row.get('scoreCi'), row.get('rankSpread')))
    check(row['license'] == 'proprietary' and fm.build_row(dict(fixture_elo, license='MIT'), 'text')['license'] == 'open',
          '许可证二值化：Proprietary→proprietary，MIT→open')
    check(row.get('extra', {}).get('licenseText') == 'Proprietary',
          '原始许可证名保留在 extra.licenseText（信息不丢）')
    check(row['detailSlug'] == 'gpt-x-max-abcd' and row.get('context') == 1000000
          and row.get('priceIn') == 8,
          'modelKey / contextLength / 价格都进入统一行结构')

    fixture_agent = {
        'model': 'Claude X (Max)', 'contenderName': 'claude-x-max-1234',
        'modelOrganization': 'Anthropic', 'license': 'Proprietary',
        'indexScore': 1440.94, 'indexScoreCiLower': 1415.0, 'indexScoreCiUpper': 1466.0,
        'rank': 1, 'rankSpread': {'min': 1, 'max': 2}, 'sessions': 15000,
        'inputPricePerMillion': 8, 'outputPricePerMillion': 40,
        '_signals': {'task_outcome_explicit': {'rawScore': 0.3431}},
    }
    row_a = fm.build_row(fixture_agent, 'agent')
    check(abs(row_a['score'] - 1440.94) < 0.005 and row_a.get('scoreCi') == 25.5,
          'agent 榜主指标取 Agent Arena Index（积分）与半宽 CI',
          'score=%s ci=%s' % (row_a['score'], row_a.get('scoreCi')))
    check(row_a['rankSpread'] == '1 2' and row_a['detailSlug'] == 'claude-x-max-1234',
          'agent 榜名次区间与 modelKey 映射正确')
    check(row_a.get('extra', {}).get('signals', {}).get('task_outcome_explicit') == 0.3431,
          'agent 榜子信号原始分存进 extra.signals（不丢信息）')

    # 两块数据对齐：给 parse_agent 喂合成 payload，snapshot.rows 与 index entries 必须合并
    _rows = [{'rank': 1, 'contenderName': 'm1', 'model': 'M One (Max)',
              'modelOrganization': 'Org', 'license': 'MIT',
              'rankSpread': {'min': 1, 'max': 1}, 'sessions': 10,
              'inputPricePerMillion': 1, 'outputPricePerMillion': 2}]
    _entries = [{'rank': 1, 'contenderName': 'm1', 'modelKey': 'm1',
                 'indexScore': 1400.0, 'indexScoreCiLower': 1390.0,
                 'indexScoreCiUpper': 1410.0, 'signals': {}}]
    _payload = ('"snapshot":{"lastUpdated":"2026-12-28T17:00:00.000Z","rows":' +
                json.dumps(_rows) + '}"x":0,"entries":' + json.dumps(_entries))
    try:
        _merged, _upd = fm.parse_agent(_payload)
        _m = _merged[0] if _merged else {}
    except Exception:
        _m, _upd = {}, None
    check(_m.get('model') == 'M One (Max)' and _m.get('modelOrganization') == 'Org'
          and _m.get('indexScore') == 1400.0,
          'parse_agent 把 snapshot.rows 与 index entries 按 contenderName 合并',
          '%s' % (_m.get('model'),))
    check(_upd == '2026-12-28T17:00:00.000Z',
          'agent 榜 snapshot.lastUpdated 被读出（源站更新时间可追溯）', str(_upd))

    print()
    print('无名次核验：%d 项 ／ FAIL %d' % (total, fails))
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
