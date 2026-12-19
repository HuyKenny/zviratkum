// Blocking browser smoke gate for the built site in GitHub Actions.
// Uses only the local dist server; no merchant, analytics or other external requests are sent.
// Checks real discovered categories, static content, JS/CSP/assets, responsive layout and local user flows.
//   CHROME_PATH=/usr/bin/google-chrome node scripts/check_pages.mjs http://localhost:8765 /tmp/shots
// Add --navigation-only for the focused full-catalogue header regression during development.
import puppeteer from "puppeteer-core";
import { readFileSync, mkdirSync, writeFileSync } from "node:fs";
import { createHash } from "node:crypto";
import { execFileSync } from "node:child_process";

const baseURL = new URL(process.argv[2] || "http://localhost:8765");
if (!["localhost", "127.0.0.1", "[::1]"].includes(baseURL.hostname) || !["http:", "https:"].includes(baseURL.protocol)) {
  throw new Error("Browser CI checks require a local dist server, never a live site.");
}
const base = baseURL.origin, outDir = process.argv[3] || "/tmp/shots";
mkdirSync(outDir, { recursive: true });
const searchRows = JSON.parse(readFileSync("dist/data/search.json", "utf8"));
const catalogueMeta = JSON.parse(readFileSync("dist/data/meta.json", "utf8"));
// Render the real header with every supported species, even when the normal
// synthetic catalogue publishes only two. Intercept it locally, never add it to dist.
const navigationFixturePath = "/__checks/header-navigation/";
const homepage = readFileSync("dist/index.html", "utf8");
const assetVersion = homepage.match(/src="\/assets\/([0-9a-f]{12})\/app\.js"/)?.[1];
if (!assetVersion) throw new Error("Built homepage has no versioned app module");
const navigationFixture = execFileSync("python3", ["tests/test_header_navigation.py", "--fixture", assetVersion, catalogueMeta.built], { encoding: "utf8" });
const categoryNavigationFixturePath = "/__checks/category-navigation/";
const categoryNavigationFixture = execFileSync("python3", ["tests/test_category_navigation.py", "--fixture", assetVersion, catalogueMeta.built], { encoding: "utf8" });
const prods = searchRows.slice(0, 3).map((row) => `/produkt/${row[0]}/`);
// Use the production loader so every reviewed content batch is checked.
const editorial = JSON.parse(execFileSync("python3", ["-c", `
import json, sys
sys.path.insert(0, "scripts")
from zv.editorial import load_editorial
data = load_editorial()
print(json.dumps({key: [{"slug": item["slug"], "species": item["species"],
                         "published": item.get("published"),
                         "image": item.get("image", {}).get("src"),
                         "table": any(section.get("table") for section in item.get("sections", []))}
                        for item in data[key]] for key in ("guides", "checklists", "breeds")}))
`], { encoding: "utf8" }));
const editorialPaths = [
  "/poradna/", "/poradna/psi/", "/poradna/kocky/", "/vybava/", "/plemena/",
  ...editorial.guides.map((item) => `/poradna/${item.slug}/`),
  ...editorial.checklists.map((item) => `/vybava/${item.slug}/`),
  ...editorial.breeds.map((item) => `/plemena/${item.slug}/`),
];
const mandatoryPages = [
  "/", "/nastroje/", "/kalkulacka-krmeni/", "/pruvodce/", "/seznam/", "/porovnat/", "/moji-mazlicci/",
  "/vydaje/", "/denik/", "/hlidani/", "/skenovat/", "/zkusenosti/",
  "/obchody/", "/kategorie/", "/jak-to-funguje/", "/kontakt/", "/ochrana-osobnich-udaju/",
  `/hledat/?q=${encodeURIComponent(searchRows[0]?.[1] || "krmivo")}`,
  ...editorialPaths, ...prods,
];
const widths = [360, 390, 820, 1366], problems = [], scenarios = [];
const navigationWidths = [360, 390, 820, 900, 901, 1024, 1120, 1280, 1366, 1536];
const navigationOnly = process.argv.includes("--navigation-only");
const shippingShops = navigationOnly ? {} : JSON.parse(readFileSync("dist/data/shops.json", "utf8"));
// The synthetic catalogue has too few merchants to expose the mobile logo
// layout. Render the production component with every enabled local shop, then
// intercept this browser-only page without adding it to the published output.
const shopStripFixturePath = "/__checks/shop-strip/";
const shopStripWidths = [320, 360, 390, 640, 641, 1366];
const shopStripData = navigationOnly ? null : JSON.parse(execFileSync("python3", ["-c", `
import importlib.util, json
spec = importlib.util.spec_from_file_location("zv_build", "scripts/build.py")
build = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build)
shops = [shop for shop in json.loads(build.APP.joinpath("data/shops.json").read_text())["shops"] if shop.get("enabled")]
print(json.dumps({"html": build.shop_strip(shops), "count": len(shops)}))
`], { encoding: "utf8" }));
const shopStripFixture = shopStripData && homepage.replace(/<section class="shop-strip"[\s\S]*?<\/section>/, () => shopStripData.html);
if (shopStripData && (shopStripData.count <= 6 || shopStripFixture === homepage && !homepage.includes(shopStripData.html))) {
  throw new Error("Full shop-strip fixture was not rendered");
}
const uniqueProblems = new Set();
let cur = { w: 0, p: "" }, pages = navigationOnly ? [navigationFixturePath] : [...new Set(mandatoryPages)], browser;
let purchaseJourneyProduct;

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
    try {
      const url = new URL(request.url());
      local = url.origin === base;
      if (local && url.pathname === navigationFixturePath && request.resourceType() === "document") {
        request.respond({ status: 200, contentType: "text/html; charset=utf-8", body: navigationFixture });
        return;
      }
      if (local && url.pathname === categoryNavigationFixturePath && request.resourceType() === "document") {
        request.respond({ status: 200, contentType: "text/html; charset=utf-8", body: categoryNavigationFixture });
        return;
      }
      if (local && url.pathname === shopStripFixturePath && shopStripFixture && request.resourceType() === "document") {
        request.respond({ status: 200, contentType: "text/html; charset=utf-8", body: shopStripFixture });
        return;
      }
      if (local && url.pathname.startsWith("/data/") && url.pathname.endsWith(".json") &&
          url.searchParams.get("v") !== catalogueMeta.built) {
        problem(`Catalogue request can reuse an older build's browser cache: ${url.pathname}`);
      }
    } catch { /* Non-HTTP resources stay local. */ }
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
      const allowedScroller = '[data-scroll], .tbl-wrap';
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
    return page.$$eval(".category-browser a[href]", (anchors) =>
      [...new Set(anchors.map((anchor) => {
        const url = new URL(anchor.getAttribute("href"), location.href);
        return url.origin === location.origin && !url.search && !url.hash ? url.pathname : null;
      }).filter((path) => path && /^\/(?:[a-z0-9-]+\/)+$/.test(path) && !path.includes("/strana/")))]);
  }

  let hubs = [], categories = [], categoryJourneys = [];
  if (!navigationOnly) {
    cur.w = 1366;
    await page.setViewport({ width: 1366, height: 900 });
    await visit("/");
    hubs = await page.$$eval("#druhy a[href]", (anchors) =>
      [...new Set(anchors.map((a) => a.getAttribute("href")).filter((href) => /^\/[a-z0-9-]+\/$/.test(href)))].slice(0, 2));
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
  }

  await scenario("full catalogue navigation without horizontal scrolling", async () => {
    const atStep = async (label, action) => {
      try { return await action(); }
      catch (error) { throw new Error(`Header ${label}: ${String(error.message || error)}`); }
    };
    const checkHeader = async () => {
      const overflow = await page.$$eval("#primary-nav, #primary-nav > ul, #primary-nav .nav-links", (elements) =>
        elements.filter((element) => element.getClientRects().length &&
          !element.closest('details:not([open]) > :not(summary)') && element.scrollWidth > element.clientWidth + 1)
          .map((element) => `${element.tagName}.${element.className}`));
      check(overflow.length === 0, `Header requires horizontal scrolling: ${overflow.join(", ")}`);
      await inspectLayout();
    };
    for (const width of navigationWidths) {
      cur.w = width;
      await page.setViewport({ width, height: 900, isMobile: width < 800, hasTouch: width < 800 });
      await atStep("load and reveal navigation", async () => {
        await visit(navigationFixturePath);
        if (width <= 900) await page.click(".menu-toggle");
        await page.waitForSelector("#nav-more-animals > summary", { visible: true });
      });
      await checkHeader();
      if (width === 901) await page.screenshot({ path: `${outDir}/901_full_header.png` });
      await atStep("open animal disclosure", async () => {
        await page.click("#nav-more-animals > summary");
        await page.waitForFunction(() => document.querySelector("#nav-more-animals")?.open);
      });
      await checkHeader();
      if (width === 360) await page.screenshot({ path: `${outDir}/360_full_header_animals.png` });
      await atStep("switch from animals to help", async () => {
        await page.click("#nav-help > summary");
        if (width <= 900) {
          check(await page.$eval(".menu-toggle", (button) => button.getAttribute("aria-expanded") === "true"),
            "Switching disclosures closed the mobile menu");
        }
        await page.waitForFunction(() => document.querySelector("#nav-help")?.open && !document.querySelector("#nav-more-animals")?.open);
      });
      await checkHeader();
      if (width === 1366) await page.screenshot({ path: `${outDir}/1366_full_header_help.png` });
    }

    // Native summaries must work with a keyboard and return focus on Escape.
    await page.focus("#nav-more-animals > summary");
    await page.keyboard.press("Enter");
    await atStep("keyboard Enter opens animals", () => page.waitForFunction(() => document.querySelector("#nav-more-animals")?.open));
    await page.keyboard.press("Tab");
    check(await page.evaluate(() => document.activeElement?.getAttribute("href") === "/teraristika/"), "Tab did not enter the animal disclosure");
    await page.keyboard.press("Escape");
    await atStep("keyboard Escape returns focus", () => page.waitForFunction(() => !document.querySelector("#nav-more-animals")?.open && document.activeElement?.matches("#nav-more-animals > summary")));
    await page.focus("#nav-help > summary");
    await page.keyboard.press("Space");
    await atStep("keyboard Space opens help", () => page.waitForFunction(() => document.querySelector("#nav-help")?.open));
    await page.click("#navigation-outside");
    await atStep("outside click closes help", () => page.waitForFunction(() => !document.querySelector("#nav-help")?.open));

    cur.w = 360;
    await page.setViewport({ width: 360, height: 900, isMobile: true, hasTouch: true });
    await visit(navigationFixturePath);
    await page.click(".menu-toggle");
    await page.click("#nav-more-animals > summary");
    await atStep("mobile animal disclosure opens", () => page.waitForFunction(() => document.querySelector("#nav-more-animals")?.open));
    await page.keyboard.press("Escape");
    await atStep("first mobile Escape closes only the disclosure", () => page.waitForFunction(() => !document.querySelector("#nav-more-animals")?.open &&
      document.activeElement?.matches("#nav-more-animals > summary") && document.querySelector(".menu-toggle")?.getAttribute("aria-expanded") === "true"));
    await page.keyboard.press("Escape");
    await atStep("second mobile Escape closes the menu", () => page.waitForFunction(() => document.querySelector(".menu-toggle")?.getAttribute("aria-expanded") === "false" && document.activeElement?.matches(".menu-toggle")));
    try {
      await page.setJavaScriptEnabled(false);
      await visit(navigationFixturePath);
      await page.click("#nav-more-animals > summary");
      await atStep("no-script animal links are visible", () => page.waitForSelector('#nav-more-animals a[href="/kone/"]', { visible: true }));
      await page.click("#nav-help > summary");
      await atStep("no-script help links are visible", () => page.waitForSelector('#nav-help a[href="/pruvodce/"]', { visible: true }));
      await checkHeader();
    } finally {
      await page.setJavaScriptEnabled(true);
    }
  });

  if (!navigationOnly) await scenario("compact mobile shop logos with all merchants available", async () => {
    const state = () => page.$eval(".shop-strip", (strip) => {
      const list = strip.querySelector(".shop-strip-logos"), button = strip.querySelector(".shop-strip-toggle");
      const items = [...list.children].filter((item) => item.getClientRects().length);
      const boxes = items.map((item) => item.getBoundingClientRect());
      const bounds = strip.getBoundingClientRect();
      return {
        total: list.children.length, visible: items.length,
        columns: new Set(boxes.map((box) => Math.round(box.left))).size,
        rows: new Set(boxes.map((box) => Math.round(box.top))).size,
        buttonVisible: !!button.getClientRects().length, buttonHeight: button.getBoundingClientRect().height,
        expanded: button.getAttribute("aria-expanded"), controls: button.getAttribute("aria-controls") === list.id,
        height: bounds.height,
        overflow: bounds.left < -1 || bounds.right > document.documentElement.clientWidth + 1 ||
          [strip, list, ...items].some((item) => item.scrollWidth > item.clientWidth + 1),
      };
    });
    const capture = async (label) => {
      const viewport = page.viewport();
      if (label === "360_expanded") await page.setViewport({ ...viewport, height: 1200 });
      await page.$eval(".shop-strip", (strip) => strip.scrollIntoView({ block: "center", behavior: "instant" }));
      await page.waitForFunction(() => [...document.querySelectorAll(".shop-strip img")]
        .filter((image) => image.getClientRects().length).every((image) => image.complete && image.naturalWidth > 0));
      await page.evaluate(() => document.fonts.ready);
      await (await page.$(".shop-strip")).screenshot({ path: `${outDir}/${label}_shop_logos.png` });
      if (label === "360_expanded") await page.setViewport(viewport);
    };
    for (const width of shopStripWidths) {
      cur.w = width;
      await page.setViewport({ width, height: 900, isMobile: width <= 640, hasTouch: width <= 640 });
      await visit(shopStripFixturePath);
      const shown = await state();
      check(shown.total === shopStripData.count, "Shop strip lost a configured merchant");
      check(!shown.overflow, `${width}px shop strip overflows its container`);
      if (width <= 640) {
        check(shown.visible === 6 && shown.columns === 3 && shown.rows === 2, `${width}px preview must have six logos in two equal rows`);
        check(shown.buttonVisible && shown.buttonHeight >= 44 && shown.controls && shown.expanded === "false", "Mobile expansion button is not accessible");
        check(shown.height <= 320, `${width}px collapsed shop strip is unnecessarily tall`);
      } else {
        check(shown.visible === shopStripData.count && !shown.buttonVisible, `${width}px desktop must show every merchant without an extra button`);
      }
      if (width === 360) {
        await capture("360_collapsed");
        await page.focus(".shop-strip-toggle");
        await page.keyboard.press("Enter");
        const expanded = await state();
        check(expanded.visible === shopStripData.count && expanded.expanded === "true" && !expanded.overflow, "Expanding with the keyboard did not reveal every logo");
        await capture("360_expanded");
        await page.keyboard.press("Space");
        check((await state()).visible === 6, "Keyboard collapse did not restore the compact strip");
        check(await page.$eval(".shop-strip-toggle", (button) => document.activeElement === button), "Collapsing lost keyboard focus");
      }
      if (width === 640) {
        await clickVisible(".shop-strip-toggle");
        check((await state()).visible === shopStripData.count, "Touch/click did not reveal all merchants at the mobile breakpoint");
        await clickVisible(".shop-strip-toggle");
        check((await state()).visible === 6, "Touch/click did not collapse the merchant list");
        await page.setViewport({ width: 641, height: 900 });
        await page.waitForFunction(() => document.querySelector(".shop-strip-toggle").hidden);
        check((await state()).visible === shopStripData.count, "Resizing a collapsed mobile strip hid desktop merchants");
      }
      if (width === 1366) await capture("1366_all");
    }
    cur.w = 360;
    await page.setViewport({ width: 360, height: 900, isMobile: true, hasTouch: true });
    try {
      await page.setJavaScriptEnabled(false);
      await visit(shopStripFixturePath);
      const fallback = await state();
      check(fallback.visible === shopStripData.count && !fallback.buttonVisible && !fallback.overflow,
        "Without JavaScript all merchants must remain visible with no unusable expansion button");
    } finally {
      await page.setJavaScriptEnabled(true);
    }
  });

  // Functional scenarios run at the narrowest viewport and use only synthetic local values.
  if (!navigationOnly) {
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

  await scenario("large category and brand menus stay compact and work without JavaScript", async () => {
    try {
      await page.setJavaScriptEnabled(false);
      for (const width of [360, 390, 1366]) {
        cur.w = width;
        await page.setViewport({ width, height: 900, isMobile: width < 600, hasTouch: width < 600 });
        await visit(categoryNavigationFixturePath);
        const closed = await page.$eval(".category-browser", (node) => ({
          tiles: node.querySelectorAll("a.category-tile").length,
          links: new Set([...node.querySelectorAll("a[href]")].map((a) => a.getAttribute("href"))).size,
          groups: node.querySelectorAll("details:not([open])").length,
          height: node.getBoundingClientRect().height,
        }));
        check(closed.tiles === 8 && closed.links === 38 && closed.groups === 2,
          "Long menu must expose eight compact tiles and retain all 38 destinations in native disclosures");
        check(closed.height < 550, "Closed category menu pushes products too far down the page");
        await inspectLayout();
        await page.screenshot({ path: `${outDir}/category-navigation-closed-${width}.png`, fullPage: true });
        for (const kind of ["types", "brands"]) {
          await clickVisible(`.category-more-${kind} > summary`);
          await page.waitForSelector(`.category-more-${kind}[open] a`, { visible: true });
          await inspectLayout();
        }
        check(await page.$$eval(".category-link-grid a", links => links.every(link => link.getBoundingClientRect().height >= 44)),
          "Compact category links have touch targets below 44 pixels");
        await page.screenshot({ path: `${outDir}/category-navigation-open-${width}.png`, fullPage: true });
        for (const kind of ["types", "brands"]) await clickVisible(`.category-more-${kind} > summary`);
        await clickVisible('.catalog-skip[href="#produkty"]');
        check(new URL(page.url()).hash === "#produkty", "Product shortcut stopped working after browsing category groups");
      }
    } finally {
      await page.setJavaScriptEnabled(true);
      cur.w = 360;
      await page.setViewport({ width: 360, height: 900, isMobile: true, hasTouch: true });
    }
  });

  await scenario("complete category directory reaches useful child content without JavaScript", async () => {
    const child = "/psi/granule/pro-stenata/", parent = "/psi/granule/";
    try {
      // The directory, native disclosures and buying criteria are published HTML.
      // They must remain navigable even before the client app becomes available.
      await page.setJavaScriptEnabled(false);
      for (const width of [375, 390]) {
        cur.w = width;
        await page.setViewport({ width, height: 900, isMobile: true, hasTouch: true });
        await visit("/kategorie/");
        await page.waitForSelector(".category-directory", { visible: true });
        const directory = await page.$eval(".category-directory", (node, target) => {
          const groups = [...node.querySelectorAll(".category-directory-species")];
          const links = [...node.querySelectorAll("a[href]")];
          const childLink = links.find((link) => link.getAttribute("href") === target);
          const disclosure = childLink?.closest("details.category-directory-group");
          if (disclosure) disclosure.setAttribute("data-ci-category-group", "");
          return {
            groups: groups.length, headings: groups.every((group) => group.querySelector("h2")),
            targetPresent: !!childLink, inDisclosure: !!disclosure,
            localLinks: links.every((link) => new URL(link.href).origin === location.origin),
          };
        }, child);
        check(directory.groups > 0 && directory.headings && directory.localLinks,
          "Category directory has missing species headings or non-local browsing links");
        check(directory.targetPresent && directory.inDisclosure,
          "Published puppy-food child is not present in the server-rendered category directory");
        await inspectLayout();
        await clickVisible("[data-ci-category-group] > summary");
        await page.waitForSelector(`.category-directory a[href="${child}"]`, { visible: true });
        await inspectLayout();
        await Promise.all([
          page.waitForNavigation({ waitUntil: "networkidle0" }),
          clickVisible(`.category-directory a[href="${child}"]`),
        ]);
        cur.p = new URL(page.url()).pathname;
        check(cur.p === child, "Directory child link opened the wrong category");
        await page.waitForSelector(".category-buying-guide#jak-vybrat");
        const guide = await page.$eval(".category-buying-guide#jak-vybrat", (node) => {
          const criteria = [...node.querySelectorAll(".category-criteria > .category-criterion")];
          const questions = [...node.querySelectorAll(".category-questions > .category-question")];
          const sections = [...node.querySelectorAll(".category-editorial-section")];
          return {
            criteria: criteria.length, questions: questions.length,
            usefulSections: sections.length >= 2 && sections.every((section) => section.querySelector("h3")?.textContent.trim() &&
              [...section.querySelectorAll("p")].some((paragraph) => paragraph.textContent.trim())),
            usefulCriteria: criteria.every((criterion) => criterion.querySelector("h3")?.textContent.trim() &&
              criterion.querySelectorAll("p").length >= 2 && criterion.querySelector("strong")?.textContent.includes("Ověřte")),
            usefulQuestions: questions.every((question) => question.querySelector("summary")?.textContent.trim() &&
              question.querySelector("p")?.textContent.trim()),
            childSpecific: /štěň|štěn|puppy|junior/i.test(node.textContent),
          };
        });
        check(guide.criteria === 3 && guide.questions >= 3 && guide.questions <= 5 && guide.usefulCriteria &&
          guide.usefulSections && guide.usefulQuestions && guide.childSpecific,
          "Child buying guide lacks specific criteria, editorial sections or answered questions");
        check(await page.$eval(".category-buying-guide", (node) =>
          node.getBoundingClientRect().top >= document.querySelector("#grid").getBoundingClientRect().bottom),
          "Long category copy must follow the product grid");
        check(await page.$eval(".catalog-header .lead", (node) => node.textContent.trim().length <= 320),
          "Category opening copy must stay short above products");
        check((await page.$$(".category-stats")).length === 0,
          "Category statistics must not separate the category heading from its products");
        await inspectLayout();
        await clickVisible(".category-question > summary");
        await page.waitForSelector("details.category-question[open] p", { visible: true });
        await inspectLayout();

        const product = await page.$eval("#grid .card-a[href]", (link) => link.getAttribute("href"));
        check(/^\/produkt\/[a-z0-9-]+\/$/.test(product), "Child category has no static product link");
        await Promise.all([
          page.waitForNavigation({ waitUntil: "networkidle0" }),
          clickVisible(`#grid .card-a[href="${product}"]`),
        ]);
        cur.p = new URL(page.url()).pathname;
        check(cur.p === product, "Child product link opened the wrong destination");
        await page.waitForSelector(".p-main h1");
        await visit(child);
        check(await page.$(`main a[href="${parent}"]`), "Child category has no visible route to its parent");
        await Promise.all([
          page.waitForNavigation({ waitUntil: "networkidle0" }),
          clickVisible(`main a[href="${parent}"]`),
        ]);
        cur.p = new URL(page.url()).pathname;
        check(cur.p === parent, "Child parent link opened the wrong destination");
        await page.waitForSelector("#produkty");
        await inspectLayout();
        await page.waitForSelector(".category-comparison table");
        check(await page.$eval(".category-comparison table", (table) =>
          table.querySelectorAll('th[scope="col"]').length >= 2 &&
          table.querySelectorAll('th[scope="row"]').length >= 2 &&
          [...table.querySelectorAll('td')].every((cell) => cell.dataset.label && cell.textContent.trim())),
          "Category comparison must keep headings and mobile cell labels");
        await page.$eval(".category-comparison", (node) => node.scrollIntoView({ block: "center" }));
        await inspectLayout();
        await page.screenshot({ path: `${outDir}/category-editorial-comparison-${width}.png` });
      }
    } finally {
      await page.setJavaScriptEnabled(true);
      cur.w = 360;
      await page.setViewport({ width: 360, height: 900, isMobile: true, hasTouch: true });
    }
  });

  await scenario("homepage shows newest articles with working featured images", async () => {
    const newest = [...editorial.guides].sort((a, b) =>
      (b.published || "").localeCompare(a.published || "") || (a.slug < b.slug ? -1 : a.slug > b.slug ? 1 : 0)).slice(0, 3);
    try {
      await page.setJavaScriptEnabled(true);
      for (const width of [390, 1366]) {
        cur.w = width;
        await page.setViewport({ width, height: 900, isMobile: width < 760, hasTouch: width < 760 });
        await visit("/");
        for (let i = 1; i <= newest.length; i++) {
          const selector = `#nejnovejsi-clanky .advice-grid > li:nth-child(${i}) img`;
          await page.$eval(selector, (img) => img.scrollIntoView({ block: "center" }));
          await page.waitForFunction((selector) => {
            const img = document.querySelector(selector);
            return img?.complete && img.naturalWidth > 0;
          }, {}, selector);
        }
        await page.$eval('#nejnovejsi-clanky', (node) => node.scrollIntoView({ block: "start" }));
        const cards = await page.$$eval('#nejnovejsi-clanky .advice-card', (nodes) => nodes.map((node) => ({
          href: node.getAttribute("href"), published: node.querySelector("time")?.dateTime,
          src: node.querySelector("img")?.getAttribute("src"),
          responsive: !!node.querySelector("img[srcset][sizes][width][height][alt]")
        })));
        check(cards.length === newest.length && cards.every((card, i) =>
          card.href === `/poradna/${newest[i].slug}/` && card.published === newest[i].published &&
          card.src === newest[i].image && card.responsive),
          "Homepage latest cards use file order, old dates or missing article covers");
        await page.waitForFunction(() => [...document.querySelectorAll('#nejnovejsi-clanky img')]
          .every((img) => img.complete && img.naturalWidth > 0));
        await inspectLayout();
        await page.screenshot({ path: `${outDir}/homepage-latest-${width}.png` });
      }
      const path = `/poradna/${newest[0].slug}/`;
      await Promise.all([
        page.waitForNavigation({ waitUntil: "networkidle0" }),
        clickVisible(`#nejnovejsi-clanky .advice-card[href="${path}"]`),
      ]);
      cur.p = path;
      check(new URL(page.url()).pathname === path, "Homepage card does not open its article");
      check(await page.$eval('.blog-article-cover img', (img) => img.complete && img.naturalWidth > 0),
        "Latest article cover is missing or fails to load");
      await page.screenshot({ path: `${outDir}/latest-article-cover-1366.png` });
    } finally {
      await page.setJavaScriptEnabled(true);
      cur.w = 360;
      await page.setViewport({ width: 360, height: 900, isMobile: true, hasTouch: true });
    }
  });

  await scenario("advice indexes and sourced articles work without JavaScript", async () => {
    try {
      await page.setJavaScriptEnabled(false);
      cur.w = 390;
      await page.setViewport({ width: 390, height: 900, isMobile: true, hasTouch: true });
      await visit("/poradna/");
      for (const [species, route] of [["pes", "psi"], ["kocka", "kocky"]]) {
        const hub = `/poradna/${route}/`;
        check(await page.$(`.blog-topic-nav a[href="${hub}"]`), "Advice overview has no species navigation");
        await visit(hub);
        const expected = editorial.guides.filter((item) => item.species === species);
        const linked = await page.$$eval('.blog-story-link[href]', (anchors) => anchors.map((a) => a.getAttribute("href")));
        check(linked.length === expected.length && expected.every((item) => linked.includes(`/poradna/${item.slug}/`)),
          "Species advice index omits an article or mixes species");
        check(await page.$$eval('.blog-story-link', (nodes) => nodes.every((node) =>
          node.querySelector('.blog-story-image img[srcset][sizes][alt]'))),
          "Advice index hides featured article images");
        check(await page.$(`.blog-topic-nav a[aria-current="page"][href="${hub}"]`), "Advice index has no active species label");
        const article = expected.find((item) => item.published && item.table) || expected.find((item) => item.published);
        check(article, "Advice index has no new article");
        const path = `/poradna/${article.slug}/`;
        await Promise.all([
          page.waitForNavigation({ waitUntil: "networkidle0" }),
          clickVisible(`.blog-story-link[href="${path}"]`),
        ]);
        cur.p = path;
        check(new URL(page.url()).pathname === path, "Advice card opened the wrong article");
        check((await page.$$("main h1")).length === 1, "Article must have one H1");
        check(await page.$eval('.blog-article-cover img', (img) =>
          img.complete && img.naturalWidth > 0 && !!img.getAttribute("alt")),
          "Article cover is missing or fails to load");
        check(await page.$eval('meta[property="og:image"]', (node) => node.content) === `https://zviratkum.cz${article.image}`,
          "Social image differs from the article cover");
        await page.screenshot({ path: `${outDir}/article-cover-${route}-390.png` });
        check((await page.$$(".blog-prose section.prose[id], .blog-prose section.prose[aria-labelledby^=section-]")).length >= 5,
          "Article is missing its static sections");
        check((await page.$$(".article-faq-item")).length >= 3, "Article is missing answered FAQs");
        const schema = await page.$$eval('script[type="application/ld+json"]', (nodes) =>
          nodes.map((node) => JSON.parse(node.textContent)).find((value) => value["@type"] === "Article"));
        check(schema?.datePublished && schema?.citation?.length >= 3 && schema?.author?.name === "Redakce Zvířátkům",
          "Article lacks its actual publication date, editorial author or sources");
        check(await page.$(`.crumbs a[href="${hub}"]`), "Article has no route back to its species advice index");
        check(await page.$('#examples-title'), "Article has no next step to relevant equipment");
        if (article.table) {
          check(await page.$eval('.article-table', (node) =>
            node.scrollWidth <= node.clientWidth + 1 && [...node.querySelectorAll('td')].every((cell) => cell.dataset.label)),
            "Mobile article table requires horizontal scrolling or lacks labels");
          await page.$eval('.article-table', (node) => node.scrollIntoView({ block: "center" }));
          await page.screenshot({ path: `${outDir}/article-table-${route}-390.png` });
        }
        await inspectLayout();
        await visit("/poradna/");
      }
    } finally {
      await page.setJavaScriptEnabled(true);
      cur.w = 360;
      await page.setViewport({ width: 360, height: 900, isMobile: true, hasTouch: true });
    }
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
      check((await page.$$(".category-stats, .category-subs")).length === 0,
        "Category browsing must keep statistics and nested tile previews out of the product journey");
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

  await scenario("category to partner offer and usable feeding calculator", async () => {
    try {
      // Choose a food product from links the visitor can actually see in a real
      // category. Inspect only built local HTML when choosing the representative.
      const listingPaths = [...new Set([...categoryJourneys.flatMap(({ child, parent }) => [child, parent]), ...categories, ...hubs])];
      let productPath;
      for (const listing of listingPaths) {
        await visit(listing);
        const linked = await page.$$eval('#grid .card-a[href]', (anchors) => anchors.map((a) => a.getAttribute("href"))
          .filter((href) => /^\/produkt\/[a-z0-9-]+\/$/.test(href)));
        productPath = linked.find((path) => {
          const html = readFileSync(`dist${path}index.html`, "utf8");
          return html.includes("data-calc") && html.includes('data-placement="product_primary"') && html.includes("Při načtení skladem")
            && html.includes('<section class="prose"><h2>') && /class="shipping-price">od\s+\d/.test(html);
        });
        if (productPath) break;
      }
      check(productPath, "Published categories have no linked food product with a current partner offer, calculator, description and shipping estimate");
      await Promise.all([
        page.waitForNavigation({ waitUntil: "networkidle0" }),
        clickVisible(`#grid .card-a[href="${productPath}"]`),
      ]);
      cur.p = new URL(page.url()).pathname;
      check(cur.p === productPath, "Category product link opened the wrong detail");
      const primarySelector = '.purchase-panel[data-primary-offer] .go[data-placement="product_primary"]';
      await page.waitForSelector(primarySelector, { visible: true });
      await page.waitForSelector("[data-calc] #calc-g", { visible: true });
      const offer = await page.$eval(primarySelector, (link) => {
        const panel = link.closest(".purchase-panel");
        const match = [...document.querySelectorAll('.offers .go[data-placement="product_offer"]')]
          .find((a) => a.href === link.href && a.dataset.shop === link.dataset.shop);
        const row = match?.closest("tr");
        return { href: link.href, shop: link.dataset.shop, rel: link.rel.split(/\s+/), target: link.target,
          title: document.querySelector("main h1")?.textContent.trim(), text: link.textContent.trim(),
          shopName: panel.querySelector(".purchase-shop > span")?.textContent.trim(),
          at: panel.dataset.priceAt, price: panel.querySelector(".big-price b")?.textContent.trim(),
          rowAt: row?.dataset.offerAt, rowPrice: row?.querySelector('[data-l="Cena"] b')?.textContent.trim(),
          rowShop: row?.querySelector(".offer-shop > span")?.textContent.trim(), rowStale: row?.classList.contains("stale") };
      });
      const url = new URL(offer.href), ageHours = (Date.now() - Date.parse(offer.at)) / 3600000;
      const cjHosts = new Set(["anrdoezrs.net", "jdoqocy.com", "tkqlhce.com", "dpbolvw.net", "kqzyfj.com"]
        .flatMap((host) => [host, `www.${host}`]));
      const cjOk = cjHosts.has(url.hostname) && /^\/click-101951839-\d+(?:\/|$)/.test(url.pathname);
      const ehubOk = url.hostname === "ehub.cz" && url.pathname === "/system/scripts/click.php" && url.searchParams.get("a_aid") === "052443b7" &&
        /^[0-9a-f]{8}$/.test(url.searchParams.get("a_bid") || "") && /^https:\/\//.test(url.searchParams.get("desturl") || "");
      const apOk = url.hostname === "tracking.affiliateport.eu" && url.pathname === "/click" && url.searchParams.get("a") === "5453" &&
        /^[0-9]{2,6}$/.test(url.searchParams.get("o") || "") && /^https:\/\//.test(url.searchParams.get("deep_link") || "");
      const dognetOk = url.hostname === "go.dognet.com" && url.pathname === "/" && url.searchParams.get("chid") === "FJnvipXS" &&
        /^https:\/\//.test(url.searchParams.get("url") || "");
      const tdOk = url.hostname === "pdt.tradedoubler.com" && url.pathname === "/click" &&
        /^\?a\(3038439\)p\(\d+\)product\([\w.-]+\)ttid\(\d+\)epi\(zviratkum\)url\(https%3A%2F%2F[^()\s]+\)$/.test(url.search);
      const alzaOk = (url.hostname === "alza.cz" || url.hostname.endsWith(".alza.cz")) && url.search === "?idp=9648&banner_id=145719" && !url.hash;
      check(url.protocol === "https:" && (cjOk || ehubOk || apOk || dognetOk || tdOk || alzaOk) && !url.username && !url.password && !url.port,
        "Primary action is not our HTTPS partner link (CJ PID 101951839, eHub 052443b7, AffiliatePort 5453, Dognet FJnvipXS, Tradedoubler 3038439 or Alza idp 9648 banner 145719)");
      check(["sponsored", "nofollow", "noopener"].every((rel) => offer.rel.includes(rel)) && offer.target === "_blank",
        "Partner action lost its sponsored relationship or safe new-window attributes");
      check(Number.isFinite(ageHours) && ageHours >= 0 && ageHours <= catalogueMeta.stale_after_hours,
        "Primary action presents an expired or future-dated price");
      check(offer.shopName && offer.text.includes(offer.shopName) && offer.shopName === offer.rowShop &&
        offer.price === offer.rowPrice && offer.at === offer.rowAt && !offer.rowStale,
        "Primary action's shop, price or timestamp disagrees with its actual offer row");
      check(await page.$$eval(".product .prose h2", (headings) =>
        headings.length === 1 && headings[0].textContent.trim() === "Popis"),
        "Product description heading must be exactly Popis, without a merchant name");
      const productSlug = productPath.split("/")[2];
      const shard = (createHash("sha1").update(productSlug).digest().at(-1) & 63).toString(16).padStart(2, "0");
      const clientProduct = JSON.parse(readFileSync(`dist/data/p/${shard}.json`, "utf8"))[productSlug];
      const shippingOffers = clientProduct.o.filter((item) => {
        const age = (Date.now() - Date.parse(item.at)) / 3600000;
        return item.e === true && item.a === "in_stock" && !item.st && Number.isSafeInteger(item.p) && item.p > 0 &&
          Number.isFinite(age) && age >= 0 && age <= catalogueMeta.stale_after_hours;
      });
      const shipping = await page.$$eval(".offers tbody tr", (rows, eligible) => {
        const row = rows.find((element) => !element.classList.contains("stale") &&
          element.querySelector('[data-l="Dostupnost"]')?.textContent.trim() === "Při načtení skladem" &&
          /^od\s+\d/.test(element.querySelector(".shipping-price")?.textContent.trim() || "") &&
          eligible.some((item) => item.s === element.querySelector("a.go")?.dataset.shop && item.g === element.querySelector("a.go")?.href &&
            item.at === element.dataset.offerAt));
        if (!row) return null;
        row.setAttribute("data-ci-shipping-row", "");
        const details = row.querySelector("details.shipping-details"), source = details?.querySelector("a[href]");
        return { shop: row.querySelector("a.go").dataset.shop, href: row.querySelector("a.go").href, at: row.dataset.offerAt,
          price: row.querySelector(".shipping-price").textContent.trim(),
          goodsPrice: row.querySelector('[data-l="Cena"] b')?.textContent.trim(),
          summary: details?.querySelector("summary")?.textContent.trim(), text: details?.textContent,
          sourceUrl: source?.href, target: source?.target, rel: source?.rel.split(/\s+/) || [] };
      }, shippingOffers);
      check(shipping && shipping.summary === "Podmínky" && /kontrola\s+\d{1,2}\.\s*\d{1,2}\.\s*\d{4}/.test(shipping.text),
        "Product shipping estimate has no expandable conditions and verification date");
      const source = new URL(shipping.sourceUrl);
      check(source.protocol === "https:" && !source.username && !source.password &&
        source.href === new URL(shippingShops[shipping.shop]?.shipping?.sourceUrl).href &&
        shipping.target === "_blank" && shipping.rel.includes("noopener"),
        "Product shipping source does not match the shop's safe official tariff URL");
      await clickVisible("[data-ci-shipping-row] .shipping-details summary");
      await page.waitForSelector("[data-ci-shipping-row] details[open] a[href]", { visible: true });
      purchaseJourneyProduct = { ...offer, path: productPath, slug: productPath.split("/")[2], shipping };

      // Cancel native navigation in capture phase, before a target=_blank popup
      // could be created. Both real pointer and keyboard activation are recorded
      // locally; this test never follows an affiliate URL or calls a merchant.
      await page.evaluate(() => {
        window.__zvCiPartnerActivations = [];
        document.addEventListener("click", (event) => {
          const link = event.target.closest("a.go");
          if (!link) return;
          event.preventDefault();
          window.__zvCiPartnerActivations.push({ href: link.href, shop: link.dataset.shop,
            placement: link.dataset.placement, detail: event.detail, trusted: event.isTrusted });
        }, true);
      });
      await clickVisible(primarySelector);
      await page.focus(primarySelector);
      await page.keyboard.press("Enter");
      const activated = await page.evaluate(() => window.__zvCiPartnerActivations);
      check(activated.length === 2 && activated.every((x) => x.trusted && x.href === offer.href &&
        x.shop === offer.shop && x.placement === "product_primary") && activated[0].detail > 0 && activated[1].detail === 0,
        "Pointer and Enter did not select the same correct primary partner offer");
      check(new URL(page.url()).pathname === productPath, "Affiliate interception allowed external navigation");
      await clickVisible('.purchase-all[href="#nabidky"]');
      await page.waitForFunction(() => location.hash === "#nabidky");
      await page.$eval('.offers', (table, href) => {
        const link = [...table.querySelectorAll('a.go[data-placement="product_offer"]')].find((a) => a.href === href);
        link.setAttribute("data-ci-matching-offer", "");
      }, offer.href);
      await clickVisible('[data-ci-matching-offer]');
      const selectedRow = await page.evaluate(() => window.__zvCiPartnerActivations.at(-1));
      check(selectedRow.href === offer.href && selectedRow.shop === offer.shop && selectedRow.placement === "product_offer",
        "All-offers section did not activate the matching partner destination");

      for (const width of [360, 1366]) {
        cur.w = width;
        await page.setViewport({ width, height: 900, isMobile: width < 800, hasTouch: width < 800 });
        // Changing isMobile/hasTouch reloads the document in Puppeteer. Restore
        // the same real offer and its expanded conditions after each viewport.
        await page.waitForSelector(".offers tbody tr", { visible: true });
        check(await page.$$eval(".offers tbody tr", (rows, expected) => {
          const row = rows.find((element) => element.dataset.offerAt === expected.at &&
            [...element.querySelectorAll("a.go[data-shop]")].some((link) => link.dataset.shop === expected.shop && link.href === expected.href));
          if (!row || row.classList.contains("stale") ||
              row.querySelector('[data-l="Dostupnost"]')?.textContent.trim() !== "Při načtení skladem" ||
              row.querySelector(".shipping-price")?.textContent.trim() !== expected.price || !row.querySelector("details.shipping-details")) return false;
          row.setAttribute("data-ci-shipping-row", "");
          return true;
        }, shipping), `The same eligible shipping offer was not restored at ${width}px`);
        if (!await page.$eval("[data-ci-shipping-row] details.shipping-details", (details) => details.open)) {
          await clickVisible("[data-ci-shipping-row] .shipping-details summary");
        }
        await page.waitForSelector("[data-ci-shipping-row] details[open] a[href]", { visible: true });
        await page.$eval("[data-ci-shipping-row]", (row) => row.scrollIntoView({ block: "center", behavior: "instant" }));
        check(await page.$eval("[data-ci-shipping-row] .shipping-quote", (quote) => {
          const bounds = quote.getBoundingClientRect(), cell = quote.closest("td").getBoundingClientRect();
          return bounds.left >= cell.left - 1 && bounds.right <= cell.right + 1 && quote.scrollWidth <= quote.clientWidth + 1;
        }), `Expanded shipping conditions overflow their table cell at ${width}px`);
        await inspectLayout();
        await page.screenshot({ path: `${outDir}/shipping-${width}-product-offers.png` });
        await page.$eval("#calc-g", (input) => input.scrollIntoView({ block: "center", behavior: "instant" }));
        const gap = await page.evaluate(() => {
          const label = document.querySelector('.calc-field label[for="calc-g"]').getBoundingClientRect();
          const input = document.querySelector(".calc-input-wrap #calc-g").getBoundingClientRect();
          return { vertical: input.top - label.bottom, horizontal: input.left - label.right };
        });
        check(gap.vertical >= 7.9 || gap.horizontal >= 11.9,
          `Calculator label touches the input at ${width}px: vertical ${gap.vertical.toFixed(1)}px / horizontal ${gap.horizontal.toFixed(1)}px`);
        await fill("#calc-g", "300");
        await page.waitForSelector(".calc-out .calc-res dd", { visible: true });
        check(await page.$eval(".calc-out", (output) => output.querySelectorAll("dd").length === 4 && /Kč/.test(output.textContent)),
          "Daily dose did not produce the feeding cost and package-duration results");
        await inspectLayout();
        await page.screenshot({ path: `${outDir}/${width}_purchase_calculator.png` });
      }

      cur.w = 390;
      await page.setViewport({ width: 390, height: 900, isMobile: true, hasTouch: true });
      await page.evaluate(() => {
        document.activeElement?.blur();
        const panel = document.querySelector(".purchase-panel");
        window.scrollTo({ top: window.scrollY + panel.getBoundingClientRect().bottom + 16, behavior: "instant" });
      });
      await page.waitForSelector('[data-purchase-dock]:not([hidden])', { visible: true });
      check(await page.$eval('[data-purchase-dock] .go', (link, expected) =>
        link.href === expected.href && link.dataset.shop === expected.shop && link.dataset.placement === "product_sticky", offer),
        "Mobile dock points to a different partner offer");
      await page.screenshot({ path: `${outDir}/390_purchase_dock.png` });
      await page.focus("#calc-g");
      await page.waitForFunction(() => document.querySelector("[data-purchase-dock]")?.hidden === true);

      // A local clock shift checks expiry without waiting 72 hours or contacting CJ.
      await page.evaluate((now) => {
        window.__zvCiOriginalNow = Date.now;
        Date.now = () => now;
        document.dispatchEvent(new Event("visibilitychange"));
      }, Date.parse(offer.at) + (catalogueMeta.stale_after_hours + 1) * 3600000);
      await page.waitForFunction(() => {
        const panel = document.querySelector(".purchase-panel"), link = panel.querySelector(".go");
        return link.hidden && !link.hasAttribute("href") && panel.querySelector("[data-offer-price]").hidden &&
          document.querySelector("[data-purchase-dock]").hidden && !!panel.querySelector('a[href="#nabidky"]');
      });
    } finally {
      await page.evaluate(() => { if (window.__zvCiOriginalNow) Date.now = window.__zvCiOriginalNow; });
      await page.setViewport({ width: 360, height: 900, isMobile: true, hasTouch: true });
      cur.w = 360;
    }
  });

  await scenario("calculator arithmetic", async () => {
    await visit("/kalkulacka-krmeni/");
    await fill("#cf-p", "1200"); await fill("#cf-w", "12000"); await fill("#cf-d", "300");
    await page.waitForSelector("#cf-out dd");
    const values = await page.$$eval("#cf-out dd", (nodes) => nodes.map((node) => node.textContent.replace(/\s/g, "")));
    check(values[0] === "30Kč" && values[1] === "900Kč" && values[3] === "40dne", "1200 Kč / 12 kg / 300 g should give 30 Kč/day and 40 days");
    await inspectLayout();
    if (purchaseJourneyProduct) {
      await visit(`/kalkulacka-krmeni/?p=${purchaseJourneyProduct.slug}`);
      await page.waitForSelector('#cf-offer .comparison-offer .go[data-placement="calculator"]', { visible: true });
      check(await page.$eval('#cf-offer .go', (link) =>
        !!link.closest('[data-primary-offer][data-price-at]') && ["sponsored", "nofollow", "noopener"].every((r) => link.relList.contains(r))),
        "Selected-food calculator lost its timestamped sponsored partner action");
      await fill("#cf-q", "Nové hledání bez zvoleného krmiva");
      check(await page.$eval("#cf-offer", (node) => node.hidden) && await page.$eval("#cf-p", (node) => node.value === ""),
        "Changing the food query left the previous product's offer or price active");
    }
  });

  await scenario("product to comparison and shopping list", async () => {
    check(prods.length > 0, "Built catalogue has no product");
    const selectedProducts = [...new Set([purchaseJourneyProduct?.path, ...prods].filter(Boolean))].slice(0, 2);
    for (const path of selectedProducts) {
      await visit(path);
      await clickVisible(".p-main [data-compare]");
      await page.waitForFunction(() => document.querySelector('.p-main [data-compare]')?.getAttribute('aria-pressed') === 'true');
      await clickVisible(".p-main [data-list]");
      await page.waitForFunction(() => document.querySelector('.p-main [data-list]')?.getAttribute('aria-pressed') === 'true');
    }
    await visit("/porovnat/");
    await page.waitForSelector("table.cmp");
    check((await page.$$("table.cmp [data-rm]")).length === selectedProducts.length, "Comparison did not retain selected products");
    check(await page.$$eval("table.cmp .comparison-offer a.go", (links) => links.every((link) =>
      link.dataset.placement === "compare" && !!link.closest('[data-primary-offer][data-price-at]') &&
      ["sponsored", "nofollow", "noopener"].every((rel) => link.relList.contains(rel)))),
      "Comparison partner actions lost their source placement, timestamp or sponsored relationship");
    // Horizontal table scrolling is expected here; page overflow is still a failure.
    await inspectLayout();
    await page.screenshot({ path: `${outDir}/360_comparison_populated.png` });
    await visit("/seznam/");
    check(await page.$eval("main", (node) => !node.textContent.includes("Seznam je prázdný")), "Shopping list is empty after confirmed product additions");
    await page.waitForSelector("[data-qty]");
    await fill("[data-qty]", "2");
    await page.reload({ waitUntil: "networkidle0" });
    await page.waitForFunction(() => document.querySelector("[data-qty]")?.value === "2");
    await inspectLayout();
    // Keep one real product with a documented tariff. Unrelated products may
    // legitimately have no common merchant, which cannot exercise a basket sum.
    check(purchaseJourneyProduct?.shipping, "Purchase journey did not supply a product with a documented shipping estimate");
    const shippingSlug = purchaseJourneyProduct.slug;
    const remove = await page.$$eval("[data-del]", (buttons, keep) => buttons.map((button) => button.dataset.del).filter((slug) => slug !== keep), shippingSlug);
    for (const slug of remove) {
      await clickVisible(`[data-del="${slug}"]`);
      await page.waitForFunction((removed) => !document.querySelector(`[data-del="${removed}"]`), {}, slug);
    }
    await fill(`[data-qty="${shippingSlug}"]`, "1");
    await page.waitForFunction((expected) => {
      const card = [...document.querySelectorAll(".merchant-list")].find((element) =>
        [...element.querySelectorAll(".merchant-links a.go")].some((link) => link.dataset.shop === expected.shop));
      return card?.querySelector(".merchant-totals dd")?.textContent.trim() === expected.goodsPrice &&
        [...card.querySelectorAll(".merchant-totals dt")].some((dt) => dt.textContent === "Orientační součet");
    }, {}, purchaseJourneyProduct.shipping);
    check(await page.$$eval(".merchant-list", (cards, expected) => {
      const card = cards.find((element) => [...element.querySelectorAll(".merchant-links a.go")].some((link) => link.dataset.shop === expected.shop));
      if (!card) return false;
      const values = Object.fromEntries([...card.querySelectorAll(".merchant-totals > div")]
        .map((row) => [row.querySelector("dt")?.textContent.trim(), row.querySelector("dd")?.textContent.trim()]));
      const source = card.querySelector(".shipping-details a[href]");
      card.setAttribute("data-ci-list-shipping", "");
      return values.Zboží === expected.goodsPrice && values.Doprava === expected.price && /^od\s+\d.*Kč$/.test(values["Orientační součet"] || "") &&
        !values["Celkem včetně dopravy"] && !card.querySelector(".tool-badge") &&
        source?.href === expected.sourceUrl && source.target === "_blank" && source.relList.contains("noopener") &&
        /ověřeno\s+\d{1,2}\.\s*\d{1,2}\.\s*\d{4}/.test(card.querySelector(".shipping-details").textContent);
    }, purchaseJourneyProduct.shipping), "Shopping list lost the indicative shipping price, sum, source or verification date");
    await page.$eval("[data-ci-list-shipping]", (card) => card.scrollIntoView({ block: "center", behavior: "instant" }));
    await inspectLayout();
    await page.screenshot({ path: `${outDir}/shipping-360-shopping-list.png` });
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
    const extraPage = [...categories].find((path) => /data-extra="[1-9]/.test(readFileSync(`dist${path}index.html`, "utf8")));
    if (extraPage) await scenario("single-shop products join filter results and link straight to the shop", async () => {
      await visit(extraPage);
      await page.waitForSelector("#f-x");
      check(await page.$eval("#f-x", (node) => node.checked), "Single-shop products are not included by default");
      await page.select("#f-s", "p");
      await page.waitForFunction(() => /odpovídajících/.test(document.querySelector(".fl-n")?.textContent || ""), { timeout: 20000 });
      await page.waitForFunction(() => document.querySelector("#grid .card-extra"), { timeout: 15000 }).catch(() => {});
      const extra = await page.$$eval("#grid .card-extra", (cards) => cards.slice(0, 3).map((card) => ({
        page: !!card.querySelector('a[href^="/produkt/"]'), go: card.querySelector("a.go")?.getAttribute("href") || "",
        rel: card.querySelector("a.go")?.getAttribute("rel") || "" })));
      check(extra.length > 0, "Single-shop products did not appear after the opt-in");
      check(extra.every((card) => !card.page), "A product without its own page links to /produkt/");
      check(extra.every((card) => /^https:\/\//.test(card.go) && card.rel.includes("sponsored")), "Single-shop card has no sponsored partner link");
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
  }
} catch (error) {
  problem(`Browser gate failed: ${String(error.message || error).slice(0, 250)}`);
} finally {
  if (browser) await browser.close();
  writeFileSync(`${outDir}/report.json`, JSON.stringify({ pages: pages.length, widths: navigationOnly ? navigationWidths : widths, navigationWidths,
    ...(!navigationOnly ? { shopStripWidths, shopStripMerchants: shopStripData.count } : {}), scenarios, problems }, null, 1));
}

console.log(`checked ${pages.length} pages x ${(navigationOnly ? navigationWidths : widths).length} widths; scenarios: ${scenarios.length}; problems: ${problems.length}`);
for (const issue of problems.slice(0, 30)) console.log(`  ${issue.w}px ${issue.p}: ${issue.issue}`);
process.exitCode = problems.length ? 1 : 0;
