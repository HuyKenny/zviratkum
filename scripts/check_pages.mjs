// Blocking browser smoke gate for the built site in GitHub Actions.
// Uses only the local dist server; no merchant, analytics or other external requests are sent.
// Checks real discovered categories, static content, JS/CSP/assets, responsive layout and local user flows.
//   CHROME_PATH=/usr/bin/google-chrome node scripts/check_pages.mjs http://localhost:8765 /tmp/shots
import puppeteer from "puppeteer-core";
import { readFileSync, mkdirSync, writeFileSync } from "node:fs";
import { createHash } from "node:crypto";

const baseURL = new URL(process.argv[2] || "http://localhost:8765");
if (!["localhost", "127.0.0.1", "[::1]"].includes(baseURL.hostname) || !["http:", "https:"].includes(baseURL.protocol)) {
  throw new Error("Browser CI checks require a local dist server, never a live site.");
}
const base = baseURL.origin, outDir = process.argv[3] || "/tmp/shots";
mkdirSync(outDir, { recursive: true });
const searchRows = JSON.parse(readFileSync("dist/data/search.json", "utf8"));
const prods = searchRows.slice(0, 3).map((row) => `/produkt/${row[0]}/`);
const editorial = JSON.parse(readFileSync("data/editorial.json", "utf8"));
const editorialPaths = [
  "/poradna/", "/vybava/", "/plemena/",
  ...editorial.guides.map((item) => `/poradna/${item.slug}/`),
  ...editorial.checklists.map((item) => `/vybava/${item.slug}/`),
  ...editorial.breeds.map((item) => `/plemena/${item.slug}/`),
];
const mandatoryPages = [
  "/", "/nastroje/", "/kalkulacka-krmeni/", "/pruvodce/", "/seznam/", "/porovnat/", "/moji-mazlicci/",
  "/vydaje/", "/denik/", "/hlidani/", "/skenovat/", "/zkusenosti/",
  "/obchody/", "/jak-to-funguje/", "/kontakt/", "/ochrana-osobnich-udaju/",
  `/hledat/?q=${encodeURIComponent(searchRows[0]?.[1] || "krmivo")}`,
  ...editorialPaths, ...prods,
];
const widths = [360, 390, 820, 1366], problems = [], scenarios = [];
const uniqueProblems = new Set();
let cur = { w: 0, p: "" }, pages = [...new Set(mandatoryPages)], browser;

function problem(issue, where = cur) {
  const entry = { w: where.w, p: where.p, issue: String(issue).slice(0, 600) };
  const key = JSON.stringify(entry);
  if (!uniqueProblems.has(key)) { uniqueProblems.add(key); problems.push(entry); }
}

function check(condition, message) {
  if (!condition) throw new Error(message);
}

try {
  browser = await puppeteer.launch({
    executablePath: process.env.CHROME_PATH || "/usr/bin/google-chrome",
    args: ["--no-sandbox", "--disable-gpu", "--hide-scrollbars"],
  });
  const page = await browser.newPage();
  page.setDefaultTimeout(12000);
  page.setDefaultNavigationTimeout(30000);
  await page.setRequestInterception(true);
  page.on("request", (request) => {
    let local = false;
    try { local = new URL(request.url()).origin === base; } catch { /* Non-HTTP resources stay local. */ }
    if (local || /^(data|blob):/.test(request.url())) request.continue();
    else request.respond({ status: 204, body: "" });
  });
  page.on("response", (response) => {
    const url = new URL(response.url());
    if (url.origin === base && response.status() >= 400 && response.request().resourceType() !== "document") {
      problem(`Asset/data HTTP ${response.status()}: ${url.pathname}`);
    }
  });
  page.on("requestfailed", (request) => {
    const url = new URL(request.url());
    if (url.origin === base && request.failure()?.errorText !== "net::ERR_ABORTED") {
      problem(`Local request failed: ${url.pathname}`);
    }
  });
  page.on("console", (message) => {
    if (/Content Security Policy|Refused to|violates the following/i.test(message.text())) {
      problem("CSP: " + message.text().slice(0, 180));
    }
  });
  page.on("pageerror", (error) => problem("JS error: " + String(error).slice(0, 180)));
  // Only test-created confirmation dialogs are accepted. No live accounts or services are open here.
  page.on("dialog", (dialog) => dialog.accept());

  async function visit(path) {
    cur = { ...cur, p: path };
    const response = await page.goto(base + path, { waitUntil: "networkidle0" });
    check(response && response.status() < 400, `HTTP ${response ? response.status() : "no response"}`);
    await page.waitForSelector("main h1");
    await page.waitForFunction(() => {
      const app = document.querySelector("#app");
      return !app || (app.children.length > 0 && !app.querySelector(":scope > .js-only[role=status]"));
    });
    check(!await page.$eval("main", (node) => node.textContent.includes("Nástroj se nepodařilo načíst")), "Tool rendered a loading failure");
    // Keep consent dialogs out of the way without enabling analytics.
    if (await page.$('[data-c="no"]')) await page.click('[data-c="no"]');
    return response;
  }

  async function layoutIssues() {
    return page.evaluate(() => {
      const width = document.documentElement.clientWidth, bad = [];
      const allowedScroller = '[data-scroll], .tbl-wrap, .cats ul';
      if (document.documentElement.scrollWidth > width + 1) bad.push(`page scrollWidth ${document.documentElement.scrollWidth} > ${width}`);
      for (const element of document.querySelectorAll("body *")) {
        if (!element.getClientRects().length || element.closest('.sr, .skip, details:not([open]) > :not(summary)')) continue;
        const style = getComputedStyle(element), rect = element.getBoundingClientRect();
        const scroller = element.closest(allowedScroller);
        const containedInScroller = scroller && scroller !== element &&
          ["auto", "scroll", "hidden", "clip"].includes(getComputedStyle(scroller).overflowX);
        // Content may extend beyond a table/chip viewport; the viewport itself must stay on the page.
        if (!containedInScroller && style.position !== "fixed" && rect.width && (rect.right > width + 1 || rect.left < -1)) {
          bad.push(`${element.tagName}.${String(element.className).slice(0, 36)} bounds=${Math.round(rect.left)}..${Math.round(rect.right)}`);
        }
        if (["auto", "scroll"].includes(style.overflowX) && element.scrollWidth > element.clientWidth + 2 &&
            !element.matches(allowedScroller) && !element.matches("input, textarea, select")) {
          bad.push(`unexpected horizontal scroller ${element.tagName}.${String(element.className).slice(0, 36)}`);
        }
        if (bad.length >= 6) break;
      }
      return bad;
    });
  }

  async function inspectLayout() {
    const issues = await layoutIssues();
    if (issues.length) problem(issues.join(" | "));
  }

  async function fill(selector, value) {
    await page.waitForSelector(selector);
    await page.$eval(selector, (input, next) => {
      input.value = String(next);
      input.dispatchEvent(new Event("input", { bubbles: true }));
      input.dispatchEvent(new Event("change", { bubbles: true }));
    }, value);
  }

  async function clickVisible(selector) {
    await page.waitForSelector(selector, { visible: true });
    // Product actions can initially sit behind the sticky mobile navigation.
    // Scroll them into the actual visible page before sending a pointer click.
    await page.$eval(selector, (element) => element.scrollIntoView({ block: "center", inline: "nearest", behavior: "instant" }));
    await page.click(selector);
  }

  async function scenario(name, run) {
    try {
      await run();
      scenarios.push({ name, ok: true });
    } catch (error) {
      scenarios.push({ name, ok: false });
      problem(`Scenario ${name}: ${String(error.message || error).slice(0, 250)}`);
      try {
        const label = name.replace(/[^a-z0-9]+/gi, "-").toLowerCase().slice(0, 90);
        await page.screenshot({ path: `${outDir}/failure-${cur.w}-${label}.png`, fullPage: true });
      } catch (screenshotError) {
        problem(`Failure screenshot unavailable: ${String(screenshotError.message || screenshotError).slice(0, 150)}`);
      }
    }
  }

  // Discover real category links, including nested children. Never fabricate a path from a label.
  async function categoryLinks() {
    return page.$$eval(".category-browser a.category-tile[href]", (anchors) =>
      [...new Set(anchors.map((anchor) => {
        const url = new URL(anchor.getAttribute("href"), location.href);
        return url.origin === location.origin && !url.search && !url.hash ? url.pathname : null;
      }).filter((path) => path && /^\/(?:[a-z0-9-]+\/)+$/.test(path) && !path.includes("/strana/")))]);
  }

  cur.w = 1366;
  await page.setViewport({ width: 1366, height: 900 });
  await visit("/");
  const hubs = await page.$$eval("#druhy a[href]", (anchors) =>
    [...new Set(anchors.map((a) => a.getAttribute("href")).filter((href) => /^\/[a-z0-9-]+\/$/.test(href)))].slice(0, 2));
  const categories = [], categoryJourneys = [];
  for (const hub of hubs) {
    await visit(hub);
    const actual = (await categoryLinks()).filter((path) => path.startsWith(hub) && path !== hub);
    if (actual[0]) categories.push(actual[0]);
    // One representative parent/child journey per hub is enough to check the shared templates.
    for (const parent of actual) {
      await visit(parent);
      const child = (await categoryLinks()).find((path) => path.startsWith(parent) && path !== parent);
      if (child) {
        categories.push(parent, child);
        categoryJourneys.push({ hub, parent, child });
        break;
      }
    }
  }
  pages = [...new Set([...mandatoryPages, ...hubs, ...categories])];
  for (const width of widths) {
    await page.setViewport({ width, height: 900, isMobile: width < 800, hasTouch: width < 800 });
    cur.w = width;
    for (const path of pages) {
      try {
        await visit(path);
        await inspectLayout();
        if (width === 390 || width === 1366) {
          const label = path.replace(/[^a-z0-9]+/gi, "_").slice(0, 100) || "_home";
          const suffix = createHash("sha256").update(path).digest("hex").slice(0, 8);
          await page.screenshot({ path: `${outDir}/${width}${label}_${suffix}.png` });
        }
      } catch (error) {
        problem(`Page check: ${String(error.message || error).slice(0, 220)}`);
      }
    }
  }

  // Functional scenarios run at the narrowest viewport and use only synthetic local values.
  await page.setViewport({ width: 360, height: 900, isMobile: true, hasTouch: true });
  cur.w = 360;
  await visit("/");
  await page.evaluate(() => { localStorage.clear(); localStorage.setItem("zv-consent", "no"); });

  await scenario("mobile navigation and no-script access", async () => {
    await visit("/");
    await page.waitForSelector(".menu-toggle", { visible: true });
    check(await page.$eval(".menu-toggle", (button) => button.getAttribute("aria-expanded") === "false"), "Mobile menu must start closed");
    await page.click(".menu-toggle");
    await page.waitForFunction(() => document.querySelector(".menu-toggle")?.getAttribute("aria-expanded") === "true");
    await page.waitForSelector("#primary-nav a", { visible: true });
    await inspectLayout();
    await page.keyboard.press("Escape");
    await page.waitForFunction(() => document.querySelector(".menu-toggle")?.getAttribute("aria-expanded") === "false" && document.activeElement?.matches(".menu-toggle"));
    try {
      // Category and guide links must remain usable when the browser cannot execute the app.
      await page.setJavaScriptEnabled(false);
      await visit("/");
      await page.waitForSelector("#primary-nav a", { visible: true });
      check(await page.$eval("#primary-nav", (nav) => nav.querySelectorAll('a[href^="/"]').length > 0), "No-script navigation has no useful links");
      await inspectLayout();
    } finally {
      await page.setJavaScriptEnabled(true);
      await visit("/");
    }
  });

  await scenario("keyboard search selects a real product", async () => {
    check(searchRows.length > 0, "Search fixture has no product");
    await visit("/");
    await page.focus("#q");
    await fill("#q", searchRows[0][1]);
    await page.waitForSelector('#sugg [role="option"]', { visible: true });
    await page.keyboard.press("ArrowDown");
    check(await page.$eval("#q", (input) => {
      const active = document.getElementById(input.getAttribute("aria-activedescendant"));
      return document.activeElement === input && input.getAttribute("aria-expanded") === "true" && active?.getAttribute("aria-selected") === "true";
    }), "Search keyboard selection did not preserve input focus and announce its active option");
    await page.keyboard.press("Escape");
    check(await page.$eval("#q", (input) => input.getAttribute("aria-expanded") === "false" && !input.hasAttribute("aria-activedescendant")), "Escape left the search popup announced as open");
    await fill("#q", searchRows[0][1]);
    await page.waitForSelector('#sugg [role="option"]', { visible: true });
    await page.keyboard.press("ArrowDown");
    const target = await page.$eval("#q", (input) => document.getElementById(input.getAttribute("aria-activedescendant")).getAttribute("href"));
    check(target.startsWith("/produkt/"), "First search option is not a product");
    await Promise.all([page.waitForNavigation({ waitUntil: "networkidle0" }), page.keyboard.press("Enter")]);
    cur.p = new URL(page.url()).pathname;
    check(cur.p === target, "Enter did not open the selected product");
    await page.waitForSelector(".p-main h1");
    await inspectLayout();
  });

  await scenario("empty search offers a usable recovery", async () => {
    const query = "zzvnenalezenyprodukt793628";
    await visit(`/hledat/?q=${query}`);
    await page.waitForSelector("[data-search-edit]", { visible: true });
    check(await page.$eval("#q", (input, value) => input.value === value, query), "Search discarded the visitor's query");
    await clickVisible("[data-search-edit]");
    check(await page.$eval("#q", (input) => document.activeElement === input), "Search recovery did not focus the editable query");
    check(await page.$eval("main", (main) => !!main.querySelector('a[href="/#druhy"]') && !!main.querySelector('a[href="/pruvodce/"]')), "Empty search has no route back to browsing or guided selection");
    await inspectLayout();
  });

  await scenario("category navigation reaches a distinct child listing", async () => {
    const journey = categoryJourneys.find(({ hub }) => hub === "/psi/");
    check(journey, "Dog catalogue has no discoverable root, parent and nested child journey");
    const verifyCategory = async (path) => {
      check(new URL(page.url()).pathname === path, "Category navigation opened the wrong destination");
      check((await page.$$("h1")).length === 1, "Category must have exactly one H1");
      const canonical = await page.$eval('link[rel="canonical"]', (node) => node.href);
      const target = new URL(canonical);
      check(target.hostname === "zviratkum.cz" && target.pathname === path && !target.search && !target.hash,
        "Category canonical does not point to its own clean URL");
      await page.waitForSelector("#produkty");
      await page.waitForSelector("#grid .card[data-price-at]", { visible: true });
      check(await page.$eval("#grid .card[data-price-at]", (node) => Number.isFinite(Date.parse(node.dataset.priceAt))),
        "Category has no product with a real price timestamp");
      await inspectLayout();
    };
    await visit(journey.hub);
    await verifyCategory(journey.hub);
    check(await page.$eval("h1", (node) => node.textContent.trim() === "Chovatelské potřeby pro psy"),
      "Dog hub H1 does not explain the shopping category");
    const rootTiles = await categoryLinks();
    check(rootTiles.includes(journey.parent), "Discovered parent is not reachable from the dog hub");
    await Promise.all([
      page.waitForNavigation({ waitUntil: "networkidle0" }),
      clickVisible(`.category-browser a.category-tile[href="${journey.parent}"]`),
    ]);
    cur.p = journey.parent;
    await verifyCategory(journey.parent);
    const parentTotal = await page.$eval(".filters[data-list-key]", (node) => Number(node.dataset.total));
    check((await categoryLinks()).includes(journey.child), "Nested category is not linked by its parent");
    await Promise.all([
      page.waitForNavigation({ waitUntil: "networkidle0" }),
      clickVisible(`.category-browser a.category-tile[href="${journey.child}"]`),
    ]);
    cur.p = journey.child;
    await verifyCategory(journey.child);
    const childTotal = await page.$eval(".filters[data-list-key]", (node) => Number(node.dataset.total));
    check(childTotal >= 6 && childTotal < parentTotal, "Child category must contain enough products and narrow its parent");
    await page.waitForSelector("#f-s");
    await page.select("#f-s", "p");
    await page.waitForSelector("#f-clear", { visible: true });
    await clickVisible("#f-clear");
    await page.waitForFunction(() => document.querySelector("#f-s")?.value === "" && !location.hash);
    await page.waitForSelector("#grid .card", { visible: true });
    await inspectLayout();
  });

  await scenario("calculator arithmetic", async () => {
    await visit("/kalkulacka-krmeni/");
    await fill("#cf-p", "1200"); await fill("#cf-w", "12000"); await fill("#cf-d", "300");
    await page.waitForSelector("#cf-out dd");
    const values = await page.$$eval("#cf-out dd", (nodes) => nodes.map((node) => node.textContent.replace(/\s/g, "")));
    check(values[0] === "30Kč" && values[1] === "900Kč" && values[3] === "40dne", "1200 Kč / 12 kg / 300 g should give 30 Kč/day and 40 days");
    await inspectLayout();
  });

  await scenario("product to comparison and shopping list", async () => {
    check(prods.length > 0, "Built catalogue has no product");
    for (const path of prods.slice(0, 2)) {
      await visit(path);
      await clickVisible(".p-main [data-compare]");
      await page.waitForFunction(() => document.querySelector('.p-main [data-compare]')?.getAttribute('aria-pressed') === 'true');
      await clickVisible(".p-main [data-list]");
      await page.waitForFunction(() => document.querySelector('.p-main [data-list]')?.getAttribute('aria-pressed') === 'true');
    }
    await visit("/porovnat/");
    await page.waitForSelector("table.cmp");
    check((await page.$$("table.cmp [data-rm]")).length === Math.min(2, prods.length), "Comparison did not retain selected products");
    // Horizontal table scrolling is expected here; page overflow is still a failure.
    await inspectLayout();
    await visit("/seznam/");
    check(await page.$eval("main", (node) => !node.textContent.includes("Seznam je prázdný")), "Shopping list is empty after confirmed product additions");
    await page.waitForSelector("[data-qty]");
    await fill("[data-qty]", "2");
    await page.reload({ waitUntil: "networkidle0" });
    await page.waitForFunction(() => document.querySelector("[data-qty]")?.value === "2");
    await inspectLayout();
  });

  await scenario("pet profile persists", async () => {
    await visit("/moji-mazlicci/");
    await page.click("#pet-add");
    await fill('[data-pf="nick"]', "CI mazlíček");
    await page.select('[data-pf="species"]', "pes");
    await page.reload({ waitUntil: "networkidle0" });
    await page.waitForFunction(() => document.querySelector('[data-pf="nick"]')?.value === "CI mazlíček");
    await inspectLayout();
  });

  if (categories[0] || hubs[0]) {
    await scenario("listing filters keep real results", async () => {
      await visit(categories[0] || hubs[0]);
      await page.waitForSelector("#f-s");
      await page.select("#f-s", "p");
      await page.click("#f-f");
      await page.waitForFunction(() => document.querySelector(".fl-n")?.textContent.includes("produktů"));
      check(await page.$eval("#grid", (node) => node.children.length > 0), "Filter rendered no result or empty-state node");
      await clickVisible("#f-clear");
      await page.waitForFunction(() => document.querySelector("#f-s")?.value === "" && !document.querySelector("#f-f")?.checked && !location.hash);
      check(await page.$eval("#grid", (node) => !!node.querySelector(".card")), "Clearing filters did not restore catalogue products");
      await inspectLayout();
    });
  } else {
    scenarios.push({ name: "listing filters keep real results", skipped: true, reason: "Build has no catalogue listing above the publication threshold" });
  }

  await scenario("expense decimal amount persists and edits", async () => {
    await visit("/vydaje/");
    await fill("#expense-amount", "249,90");
    await fill("#expense-title", "CI stelivo");
    await clickVisible('#expense-form button[type="submit"]');
    await page.waitForSelector("[data-exp-edit]");
    check(await page.$eval(".tool-records", (node) => node.textContent.includes("CI stelivo") && /249,90\s*Kč/.test(node.textContent)), "Expense total or label was not saved correctly");
    await page.reload({ waitUntil: "networkidle0" });
    await page.waitForSelector("[data-exp-edit]");
    await clickVisible("[data-exp-edit]");
    await page.waitForFunction(() =>
      document.querySelector('#expense-form button[type="submit"]')?.textContent.trim() === "Uložit změnu" &&
      Number(document.querySelector("#expense-amount")?.value.replace(",", ".")) === 249.9);
    await fill("#expense-amount", "199,50");
    await clickVisible('#expense-form button[type="submit"]');
    await page.waitForFunction(() => /199,50\s*Kč/.test(document.querySelector(".tool-records")?.textContent || ""));
    check((await page.$$("[data-exp-edit]")).length === 1, "Editing duplicated the expense");
    await inspectLayout();
  });

  await scenario("checklist persistence requires opt in", async () => {
    await visit("/vybava/pro-psa/");
    const box = '[data-checklist="pro-psa"]';
    check(!await page.$eval(`${box} [data-checklist-persist]`, (input) => input.checked), "Checklist opt-in was preselected");
    await page.click(`${box} [data-checklist-item]`);
    await fill(`${box} [data-checklist-note]`, "CI rozměr 45 cm");
    await page.reload({ waitUntil: "networkidle0" });
    check(!await page.$eval(`${box} [data-checklist-item]`, (input) => input.checked), "Checklist persisted without opt-in");
    check(await page.$eval(`${box} [data-checklist-note]`, (input) => input.value === ""), "Checklist note persisted without opt-in");
    await page.click(`${box} [data-checklist-persist]`);
    await page.click(`${box} [data-checklist-item]`);
    await fill(`${box} [data-checklist-note]`, "CI rozměr 45 cm");
    await page.reload({ waitUntil: "networkidle0" });
    check(await page.$eval(`${box} [data-checklist-item]`, (input) => input.checked), "Opted-in checklist was not restored");
    check(await page.$eval(`${box} [data-checklist-note]`, (input) => input.value === "CI rozměr 45 cm"), "Opted-in checklist note was not restored");
    await page.click(`${box} [data-checklist-clear]`);
    await page.reload({ waitUntil: "networkidle0" });
    check(!await page.$eval(`${box} [data-checklist-persist]`, (input) => input.checked), "Checklist clear did not remove saved state");
    await inspectLayout();
  });
} catch (error) {
  problem(`Browser gate failed: ${String(error.message || error).slice(0, 250)}`);
} finally {
  if (browser) await browser.close();
  writeFileSync(`${outDir}/report.json`, JSON.stringify({ pages: pages.length, widths, scenarios, problems }, null, 1));
}

console.log(`checked ${pages.length} pages x ${widths.length} widths; scenarios: ${scenarios.length}; problems: ${problems.length}`);
for (const issue of problems.slice(0, 30)) console.log(`  ${issue.w}px ${issue.p}: ${issue.issue}`);
process.exitCode = problems.length ? 1 : 0;
