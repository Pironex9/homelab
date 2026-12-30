// usage: node scripts/shot.mjs http://localhost:8000 user password outdir name=/path ...
//
// Logs in once, then takes one picture per name=/path. Against a throwaway
// instance with KOZOS_UT_HTTPS_ONLY=0, never the real data.
//
// Three settings here are load-bearing: the bundled Playwright browser is
// version-mismatched so executablePath must be given, Chrome refuses to start
// as root without --no-sandbox, and a short viewport makes fullPage stop at
// the fold, so the height is set tall rather than relying on fullPage.
//
// playwright-core is not installed standalone on this host, only inside
// @playwright/cli. PLAYWRIGHT_CORE overrides the path; installing it into the
// project would mean an npm dependency, which the stack does not have.
const PW = process.env.PLAYWRIGHT_CORE
  || '/usr/lib/node_modules/@playwright/cli/node_modules/playwright-core/index.mjs';
const { chromium } = await import(PW);

const [, , base, user, password, out, ...shots] = process.argv;
const browser = await chromium.launch({
  executablePath: '/usr/bin/google-chrome',
  args: ['--no-sandbox'],
});
const page = await browser.newPage({
  viewport: { width: 390, height: 844 }, deviceScaleFactor: 2,
});
const errors = [];
page.on('console', (m) => m.type() === 'error' && errors.push(m.text()));
page.on('requestfailed', (r) => errors.push(`failed: ${r.url()}`));
await page.goto(`${base}/login`, { waitUntil: 'networkidle' });
await page.fill('#username', user);
await page.fill('#password', password);
await Promise.all([page.waitForURL(`${base}/`), page.click('.btn')]);
for (const shot of shots) {
  const [name, path] = [shot.slice(0, shot.indexOf('=')), shot.slice(shot.indexOf('=') + 1)];
  await page.goto(base + path, { waitUntil: 'networkidle' });
  await page.waitForTimeout(400);   // an early capture catches mid-reflow
  await page.screenshot({ path: `${out}/${name}.png`, fullPage: true });
}
await browser.close();
if (errors.length) console.error(errors.join('\n'));
