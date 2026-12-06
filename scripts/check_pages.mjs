// Visual check of the built site inside GitHub Actions (nothing runs on the Raspberry Pi):
// serves dist/ on localhost (no Cloudflare in between), opens key pages at phone, tablet and desktop widths,
// fails on horizontal scrolling (any element wider than the viewport) and saves screenshots as a build artifact.
//   CHROME_PATH=/usr/bin/google-chrome node scripts/check_pages.mjs http://localhost:8765 /tmp/shots
import puppeteer from "puppeteer-core";
import { readFileSync, mkdirSync, writeFileSync } from "node:fs";

const [base, outDir] = [process.argv[2] || "http://localhost:8765", process.argv[3] || "/tmp/shots"];
mkdirSync(outDir, { recursive: true });
import { readdirSync } from "node:fs";
const lists = readdirSync("dist/data/l").map((f) => f.replace(/\.json$/, ""));
const prods = JSON.parse(readFileSync("dist/data/search.json", "utf8")).slice(0, 3).map((r) => `/produkt/${r[0]}/`);
const hubs = ["psi", "kocky"].filter((x) => lists.includes(x)).map((x) => `/${x}/`);
const pages = ["/", ...hubs, ...hubs.slice(0, 1).map((x) => x + "granule/"), "/kalkulacka-krmeni/", "/pruvodce/", "/seznam/", "/porovnat/", "/moji-mazlicci/",
  "/obchody/", "/jak-to-funguje/", "/kontakt/", "/ochrana-osobnich-udaju/", "/hledat/?q=brit", ...prods];
const widths = [360, 390, 820, 1366];
const browser = await puppeteer.launch({ executablePath: process.env.CHROME_PATH || "/usr/bin/google-chrome", args: ["--no-sandbox", "--disable-gpu", "--hide-scrollbars"] });
const page = await browser.newPage();
await page.setRequestInterception(true);
page.on("request", (r) => (r.url().startsWith(base) ? r.continue() : r.respond({ status: 204, body: "" })));   // shop images & GA stay offline (see check_images.mjs for the online check)
const problems = [];
let cur = { w: 0, p: "" };
page.on("console", (m) => { const t = m.text(); if (/Content Security Policy|Refused to|violates the following/i.test(t)) problems.push({ w: cur.w, p: cur.p, issue: "CSP: " + t.slice(0, 160) }); });
page.on("pageerror", (e) => problems.push({ w: cur.w, p: cur.p, issue: "JS error: " + String(e).slice(0, 160) }));
for (const w of widths) {
  await page.setViewport({ width: w, height: 900, isMobile: w < 800, hasTouch: w < 800 });
  for (const p of pages) {
    cur = { w, p };
    const res = await page.goto(base + p, { waitUntil: "networkidle0", timeout: 60000 }).catch((e) => null);
    if (!res || res.status() >= 400) { problems.push({ w, p, issue: `HTTP ${res ? res.status() : "error"}` }); continue; }
    const over = await page.evaluate(() => {
      const W = document.documentElement.clientWidth, bad = [];
      if (document.documentElement.scrollWidth > W + 1) bad.push(`page scrollWidth ${document.documentElement.scrollWidth} > ${W}`);
      for (const e of document.querySelectorAll("body *")) {
        if (e.closest("[data-scroll]") || e.closest("details:not([open]) > :not(summary)")) continue;   // chip rows scroll by design; closed filter popovers are not shown      // intentional horizontal scrollers (chip rows): their items may run past the edge
        const r = e.getBoundingClientRect();
        if (r.width && r.right > W + 1 && getComputedStyle(e).position !== "fixed") { bad.push(`${e.tagName}.${String(e.className).slice(0, 40)} right=${Math.round(r.right)}`); }
        const s = getComputedStyle(e);
        if ((s.overflowX === "auto" || s.overflowX === "scroll") && e.scrollWidth > e.clientWidth + 2) bad.push(`scroller ${e.tagName}.${String(e.className).slice(0, 40)}`);
        if (bad.length > 5) break;
      }
      return bad;
    });
    if (over.length) problems.push({ w, p, issue: over.join(" | ") });
    if (w === 390 || w === 1366) await page.screenshot({ path: `${outDir}/${w}${p.replace(/[^a-z0-9]+/gi, "_") || "_home"}.png` });
  }
}
await browser.close();
writeFileSync(`${outDir}/report.json`, JSON.stringify({ pages: pages.length, widths, problems }, null, 1));
console.log(`checked ${pages.length} pages x ${widths.length} widths, problems: ${problems.length}`);
for (const x of problems.slice(0, 30)) console.log(`  ${x.w}px ${x.p}: ${x.issue}`);
process.exit(problems.length ? 1 : 0);
