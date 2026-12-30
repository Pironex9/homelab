// usage: node scripts/icons.mjs [outdir]   (default app/static)
//
// Renders the login mark (two cars, two colours) into the installable icons.
// Same load-bearing settings as shot.mjs. The ground is full bleed and the mark
// stays inside the maskable safe zone, so one file serves as "any maskable".
const PW = process.env.PLAYWRIGHT_CORE
  || '/usr/lib/node_modules/@playwright/cli/node_modules/playwright-core/index.mjs';
const { chromium } = await import(PW);

const out = process.argv[2] || 'app/static';
const browser = await chromium.launch({
  executablePath: '/usr/bin/google-chrome',
  args: ['--no-sandbox'],
});
for (const size of [180, 192, 512]) {
  const w = Math.round(size * 0.56), h = Math.round(size * 0.4);
  const gap = Math.round(size * 0.04), radius = Math.round(size * 0.06);
  const page = await browser.newPage({
    viewport: { width: size, height: size }, deviceScaleFactor: 1,
  });
  await page.setContent(`<!doctype html><style>
    html, body { margin: 0; width: ${size}px; height: ${size}px; background: #f3f1ec; }
    body { display: grid; place-items: center; }
    .mark { display: grid; grid-template-columns: 1.4fr 1fr; gap: ${gap}px; width: ${w}px; height: ${h}px; }
    .mark i { border-radius: ${radius}px; background: #2e6b4f; }
    .mark i + i { background: #3c5a9a; }
  </style><div class="mark"><i></i><i></i></div>`);
  await page.screenshot({ path: `${out}/icon-${size}.png` });
  await page.close();
}
await browser.close();
