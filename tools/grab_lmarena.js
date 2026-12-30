#!/usr/bin/env node
/**
 * tools/grab_lmarena.js — 用真实 Chrome（Playwright 驱动）把 arena.ai 的 12 个榜单页抓成 HTML。
 *
 * 为什么需要浏览器：
 *   官方站 arena.ai 在 Cloudflare 后面，curl / urllib 会拿到「请稍候…」挑战页（403）。
 *   2026-12-30 实测：用「新建的临时 Chrome 配置 + 真实 Chrome UA + 不注入 --no-sandbox」
 *   首次过挑战（几十秒，期间自动完成），之后 cf_clearance 留在配置里，后续页面秒开。
 *
 * 重要教训（2026-12-30）：
 *   - 不要复制用户正在用的 Chrome 配置来跑：v20 (App-Bound) 加密的 Cookie 换目录后
 *     解不开，Chrome 会把没解开的 Cookie 全删掉（曾把用户 2843 条 Cookie 清空）。
 *     这里只用独立的抓取专用配置 %LOCALAPPDATA%\llm-radar\arena-profile，不碰用户配置
 *     （配置做好后整目录复制到本机另一路径仍可解，因为绑定的是本机 Chrome 而非路径）。
 *   - 必须去掉 Playwright 默认加的 --no-sandbox：带它时 Chrome 解不开自己的 v20 Cookie，
 *     表现为「每次都被挑战」或把已有 cf_clearance 清掉。
 *   - headless 默认 UA 带 HeadlessChrome，和 cf_clearance 绑定的 UA 不一致会被拒，
 *     所以按本机 Chrome 主版本号手工拼一个普通 Chrome UA。
 *   - 配置里没有有效 cf_clearance（本机换出口 IP / 首次运行）时，headless 可能一直卡
 *     在「请稍候…」：此时人工有头跑一次 `node tools/grab_lmarena.js --headed` 过挑战。
 *
 * 用法：
 *   node tools/grab_lmarena.js                  # 输出到 data/_lmarena_pages/
 *   node tools/grab_lmarena.js --out-dir <dir>
 *   node tools/grab_lmarena.js --only agent,text
 *   node tools/grab_lmarena.js --profile-dir <dir>
 */
const fs = require('fs');
const os = require('os');
const path = require('path');

const PW_CANDIDATES = [
  process.env.PLAYWRIGHT_PATH,
  'C:/Users/lavie/.workbuddy/binaries/node/workspace/node_modules/playwright',
  path.join(process.cwd(), 'node_modules', 'playwright'),
];
function loadPlaywright() {
  for (const p of PW_CANDIDATES) {
    if (!p) continue;
    try { return require(p); } catch (e) { /* try next */ }
  }
  throw new Error('找不到 playwright 模块，可用 PLAYWRIGHT_PATH 指定');
}

function chromeMajorVersion() {
  const dirs = [
    'C:/Program Files/Google/Chrome/Application',
    'C:/Program Files (x86)/Google/Chrome/Application',
  ];
  for (const d of dirs) {
    try {
      const names = fs.readdirSync(d).filter(n => /^\d+\.\d+\.\d+\.\d+$/.test(n));
      if (names.length) {
        names.sort((a, b) => a.localeCompare(b, undefined, { numeric: true }));
        return names[names.length - 1].split('.')[0];
      }
    } catch (e) { /* next */ }
  }
  return '136';
}

const ROUTES = [
  ['agent', '/leaderboard/agent'],
  ['text', '/leaderboard/chat/text'],
  ['vision', '/leaderboard/chat/vision'],
  ['search', '/leaderboard/chat/search'],
  ['document', '/leaderboard/chat/document'],
  ['code', '/leaderboard/code/webdev'],
  ['image-to-webdev', '/leaderboard/code/image-to-webdev'],
  ['text-to-image', '/leaderboard/image/text-to-image'],
  ['image-edit', '/leaderboard/image/image-edit'],
  ['text-to-video', '/leaderboard/video/text-to-video'],
  ['image-to-video', '/leaderboard/video/image-to-video'],
  ['video-edit', '/leaderboard/video/video-edit'],
];

function arg(name, def) {
  const i = process.argv.indexOf('--' + name);
  return i >= 0 && process.argv[i + 1] ? process.argv[i + 1] : def;
}

// 持久化的抓取专用配置（不碰用户自己的 Chrome 配置）：
// %LOCALAPPDATA%\llm-radar\arena-profile
function defaultProfileDir() {
  const base = process.env.LOCALAPPDATA || os.tmpdir();
  return path.join(base, 'llm-radar', 'arena-profile');
}

async function main() {
  const { chromium } = loadPlaywright();
  const outDir = path.resolve(arg('out-dir', path.join(__dirname, '..', 'data', '_lmarena_pages')));
  const profileDir = arg('profile-dir', defaultProfileDir());
  const only = arg('only', '');
  const onlySet = only ? new Set(only.split(',')) : null;
  fs.mkdirSync(outDir, { recursive: true });
  fs.mkdirSync(profileDir, { recursive: true });
  // 先清掉旧页面：否则本轮抓失败时，下一步的解析器会拿到昨天残留的 HTML
  // 并标成今天的 fetchedAt（旧数据冒充新数据）。
  if (!onlySet) {
    for (const f of fs.readdirSync(outDir)) {
      if (f.endsWith('.html')) fs.unlinkSync(path.join(outDir, f));
    }
  }

  const major = chromeMajorVersion();
  const UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/' + major + '.0.0.0 Safari/537.36';

  const ctx = await chromium.launchPersistentContext(profileDir, {
    channel: 'chrome',
    headless: !process.argv.includes('--headed'),
    locale: 'zh-CN',
    userAgent: UA,
    viewport: { width: 1366, height: 900 },
    timeout: 60000,
    ignoreDefaultArgs: ['--enable-automation', '--no-sandbox', '--password-store=basic', '--use-mock-keychain'],
    args: ['--disable-blink-features=AutomationControlled', '--no-first-run', '--disable-session-crashed-bubble'],
  });

  const page = ctx.pages()[0] || await ctx.newPage();
  const isChallenge = async () => {
    const t = await page.title();
    const len = (await page.content()).length;
    const bad = /稍候|moment|Attention Required|Just a sec/i.test(t);
    return { bad: bad || len < 200000, title: t, len };
  };

  let failed = 0;
  try {
    let first = true;
    for (const [key, route] of ROUTES) {
      if (onlySet && !onlySet.has(key)) continue;
      let ok = false;
      for (let attempt = 0; attempt < 2 && !ok; attempt++) {
        try {
          const resp = await page.goto('https://arena.ai' + route, { waitUntil: 'domcontentloaded', timeout: 60000 });
          // 首次过 Cloudflare 挑战可能要 30~60s；已持 cf_clearance 时 2~3s 就绪
          const deadline = Date.now() + (first ? 120000 : 45000);
          let st = null;
          while (Date.now() < deadline) {
            await page.waitForTimeout(2000);
            st = await isChallenge();
            if (!st.bad) break;
          }
          if (st && !st.bad) {
            const html = await page.content();
            fs.writeFileSync(path.join(outDir, key + '.html'), html, 'utf8');
            console.log('OK  ' + key + ' ' + (resp && resp.status()) + ' len=' + html.length + ' title=' + st.title.slice(0, 50));
            ok = true;
            first = false;
          } else {
            console.error('WAIT ' + key + ' attempt=' + attempt + ' ' + (st ? (st.title + ' len=' + st.len) : 'no state'));
          }
        } catch (e) {
          console.error('ERR ' + key + ' attempt=' + attempt + ' ' + String(e).slice(0, 160));
        }
      }
      if (!ok) failed++;
    }
  } finally {
    try { await Promise.race([ctx.close(), new Promise(r => setTimeout(r, 8000))]); } catch (e) {}
  }
  console.log(failed ? ('失败 ' + failed + ' 个榜单') : '全部页面已保存到 ' + outDir);
  process.exit(failed ? 1 : 0);
}

main().catch(e => { console.error(String(e).slice(0, 400)); process.exit(1); });
