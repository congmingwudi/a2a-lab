// Headless check of the 3D world (D129): console errors + screenshots of every view, a few
// selections, the Regions map, and EVERY tour step including its closing handoff card.
// Run by the architecture-sweep 3D phase, not CI.
// usage: PYTHONPATH=src uv run python -m console.estate3d /tmp/a2a-estate-3d.html
//        NODE_PATH=<dir>/node_modules EST3D_HTML=/tmp/a2a-estate-3d.html node src/console/static/estate3d/shoot.js
// Exit code 1 if any page error / console error or warning was seen.
const { chromium } = require('playwright-core');
const path = require('path'), fs = require('fs'), os = require('os');
const HTML = 'file://' + path.resolve(process.env.EST3D_HTML || '/tmp/a2a-estate-3d.html');
const OUT = process.env.EST3D_SHOTS || path.join(os.tmpdir(), 'estate3d-shots'); fs.mkdirSync(OUT, { recursive: true });
// newest playwright chromium headless shell in the cache, unless CHROME says otherwise
function findChrome() {
  if (process.env.CHROME) return process.env.CHROME;
  const base = path.join(os.homedir(), 'Library/Caches/ms-playwright');
  if (!fs.existsSync(base)) return undefined;
  const dirs = fs.readdirSync(base).filter((d) => d.startsWith('chromium_headless_shell-')).sort().reverse();
  for (const d of dirs) {
    const p = path.join(base, d, 'chrome-headless-shell-mac-arm64', 'chrome-headless-shell');
    if (fs.existsSync(p)) return p;
  }
  return undefined;
}

(async () => {
  const browser = await chromium.launch({ executablePath: findChrome(), args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
  const errs = []; let shots = 0;
  async function run(name, vp, steps) {
    const page = await browser.newPage({ viewport: vp, deviceScaleFactor: 1 });
    page.on('console', (m) => { if (m.type() === 'error' || m.type() === 'warning') errs.push(`${name}: ${m.type()}: ${m.text()}`); });
    page.on('pageerror', (e) => errs.push(`${name}: pageerror: ${e.message}`));
    await page.goto(HTML); await page.waitForFunction(() => window.__estate, null, { timeout: 30000 });
    if (await page.evaluate(() => window.__estate.nogl)) { errs.push(`${name}: no WebGL in the headless browser`); await page.close(); return; }
    const settle = () => page.waitForFunction(() => !window.__estate.fly, null, { timeout: 15000 }).then(() => page.waitForTimeout(350));
    await settle();
    for (const [shot, fn, arg] of steps) {
      if (fn) { await page.evaluate(fn, arg); await settle(); }
      if (shot === 'tour-memory-close') {
        const labels = await page.locator('#tour .handoffs.open button').allTextContents();
        const expected = ['1 · Teach Claude', '2 · OpenAI recalls', '3 · Agentforce recalls'];
        if (JSON.stringify(labels) !== JSON.stringify(expected)) throw new Error(`memory handoffs: ${JSON.stringify(labels)}`);
      }
      await page.screenshot({ path: path.join(OUT, `${name}-${shot}.png`) }); shots++;
    }
    await page.close();
  }
  const flows = await (async () => {
    const page = await browser.newPage(); await page.goto(HTML);
    await page.waitForFunction(() => window.__estate, null, { timeout: 30000 });
    const f = await page.evaluate(() => (window.__estate.flows || []).map((x) => [x.id, x.steps]));
    await page.close(); return f;
  })();
  const steps = [
    ['overview', null],
    ['aws', () => __estate.goView('aws')],
    ['salesforce', () => __estate.goView('salesforce')],
    ['vendors', () => __estate.goView('vendors')],
    ['bridge', () => __estate.select('bridge', true)],
    ['mule', () => __estate.select('mule-broker', true)],
    ['regions', () => __estate.goView('regions')],
    ['regions-hop7', () => __estate.select('hop:7', true)],
    ['regions-fra', () => __estate.select('rg-fra', true)],
  ];
  for (const [id, n] of flows) {
    steps.push([`tour-${id}-1`, (fid) => __estate.startFlow(fid), id]);
    for (let i = 2; i <= n; i++) steps.push([`tour-${id}-${i}`, () => __estate.next()]);
    steps.push([`tour-${id}-close`, () => __estate.next()]);
  }
  await run('desk', { width: 1600, height: 900 }, steps);
  await run('mob', { width: 390, height: 844 }, [['overview', null], ['regions', () => __estate.goView('regions')], ['tour', () => __estate.startFlow('path-a')]]);
  await browser.close();
  console.log(`${shots} screenshots in ${OUT}`);
  console.log(errs.length ? errs.join('\n') : 'no console errors');
  process.exit(errs.length ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(1); });
