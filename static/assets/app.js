// Zvířátkům UI. Everything personal (list, compare, pets) stays in localStorage on this device.
import * as L from "./lib.js";

const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const h = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
document.documentElement.classList.add("js");

// ---------- storage
let memoryData = null, storageBlocked = false;
const stored = (key) => { try { return localStorage.getItem(key); } catch { return null; } };
function load() {
  if (memoryData) return L.sanitizeData(memoryData);
  try {
    const raw = JSON.parse(localStorage.getItem(L.STORE_KEY) || "null");
    if (raw && ![1, L.DATA_VERSION].includes(raw.v)) { storageBlocked = true; return L.emptyData(); }
    const d = L.sanitizeData(raw);
    d.compareDailyG ??= Number(stored("zv-cmp-daily")) || null;
    return d;
  } catch { storageBlocked = !!stored(L.STORE_KEY); return L.emptyData(); }
}
function save(d) {
  if (storageBlocked) { toast("Uložená data mají neznámý formát. Kvůli ochraně je nepřepisujeme."); return false; }
  const next = L.sanitizeData(d);
  if (new TextEncoder().encode(L.exportData(next)).length > L.MAX_IMPORT_BYTES) { toast("Místní data už jsou příliš velká. Nejprve je exportujte a odstraňte nepotřebné záznamy. Původní stav jsme zachovali."); return false; }
  memoryData = next;
  try { localStorage.setItem(L.STORE_KEY, JSON.stringify(memoryData)); $("#storage-warning")?.remove(); }
  catch {
    if (!$("#storage-warning")) {
      const notice = document.createElement("p"); notice.id = "storage-warning"; notice.className = "warn"; notice.setAttribute("role", "alert");
      notice.textContent = "Prohlížeč neumožnil trvalé uložení. Nová data máte pouze pro tuto návštěvu. Před zavřením stránky použijte Exportovat vše.";
      ($("main") || document.body).prepend(notice);
    }
  }
  counters(memoryData);
  return true;
}
function counters(d = load()) {
  $$('[data-count="compare"]').forEach((e) => (e.textContent = d.compare.length));
  $$('[data-count="list"]').forEach((e) => (e.textContent = d.list.length));
  $$("[data-compare]").forEach((b) => b.setAttribute("aria-pressed", d.compare.includes(b.dataset.compare)));
  $$("[data-list]").forEach((b) => { b.dataset.idleLabel ||= b.textContent; const on = d.list.some((x) => x.slug === b.dataset.list); b.setAttribute("aria-pressed", on); b.textContent = on ? "V seznamu ✓" : b.dataset.idleLabel; });
  $$("[data-watch]").forEach((b) => { b.dataset.idleLabel ||= b.textContent; const on = d.watch.some((x) => x.slug === b.dataset.watch); b.setAttribute("aria-pressed", on); b.textContent = on ? "Hlídání nastaveno ✓" : b.dataset.idleLabel; });
  $$('[data-count="watch"]').forEach((e) => (e.textContent = d.watch.length));
  renderReturning(d);
  if (freshnessMeta) applyPriceFreshness(freshnessMeta);
}
let toastEl;
function toast(msg) {
  if (!toastEl) { toastEl = document.createElement("div"); toastEl.className = "toast"; toastEl.setAttribute("role", "status"); toastEl.setAttribute("aria-live", "polite"); document.body.append(toastEl); }
  toastEl.textContent = msg; toastEl.classList.add("on"); clearTimeout(toastEl.t); toastEl.t = setTimeout(() => toastEl.classList.remove("on"), 3200);
}

// The category links remain available without JavaScript. Only collapse the
// mobile navigation once its button and keyboard interactions are ready.
function initNavigation() {
  const top = $(".top"), button = $(".menu-toggle"), nav = $("#primary-nav");
  if (!top || !button || !nav) return;
  const mobile = matchMedia("(max-width: 900px)");
  const disclosures = $$(".nav-disclosure", nav);
  const closeDisclosures = (except = null) => {
    disclosures.forEach((detail) => { if (detail !== except) detail.open = false; });
  };
  const setOpen = (open, returnFocus = false) => {
    top.classList.toggle("menu-open", open);
    button.setAttribute("aria-expanded", String(open));
    if (!open) closeDisclosures();
    if (returnFocus) button.focus();
  };
  disclosures.forEach((detail) => {
    detail.addEventListener("toggle", () => { if (detail.open) closeDisclosures(detail); });
  });
  nav.addEventListener("focusout", (event) => {
    // Keep an open panel stable while focus moves to another summary. Closing
    // it on pointer-down would move that summary before its click completes.
    if (event.relatedTarget && !nav.contains(event.relatedTarget)) closeDisclosures();
  });
  button.addEventListener("click", () => setOpen(button.getAttribute("aria-expanded") !== "true"));
  nav.addEventListener("click", (event) => { if (event.target.closest("a")) setOpen(false); });
  document.addEventListener("keydown", (event) => {
    if (event.key !== "Escape") return;
    const expanded = disclosures.find((detail) => detail.open);
    if (expanded) {
      event.preventDefault();
      expanded.open = false;
      expanded.querySelector("summary").focus();
    } else if (top.classList.contains("menu-open")) {
      event.preventDefault();
      setOpen(false, true);
    }
  });
  document.addEventListener("click", (event) => {
    if (top.classList.contains("menu-open") && !top.contains(event.target)) {
      const focusWillHide = nav.contains(document.activeElement) || $(".tools", top)?.contains(document.activeElement);
      setOpen(false, focusWillHide);
      return;
    }
    disclosures.forEach((detail) => {
      if (detail.open && !detail.contains(event.target)) {
        const focusWillHide = detail.contains(document.activeElement);
        detail.open = false;
        if (focusWillHide) detail.querySelector("summary").focus();
      }
    });
  });
  top.addEventListener("focusout", (event) => {
    if (event.relatedTarget && !top.contains(event.relatedTarget)) setOpen(false);
  });
  mobile.addEventListener("change", () => {
    const focused = document.activeElement;
    const group = disclosures.find((detail) => detail.contains(focused));
    const focusWillHide = nav.contains(focused) || $(".tools", top)?.contains(focused);
    setOpen(false);
    // Resizing must not strand keyboard focus inside a newly collapsed menu.
    if (mobile.matches && focusWillHide) button.focus();
    else if (!mobile.matches && focused === button) nav.querySelector("a, summary")?.focus();
    else if (group) group.querySelector("summary").focus();
  });
  top.classList.add("nav-ready");
}

function initShopStrip() {
  const strip = $(".shop-strip"), button = $(".shop-strip-toggle", strip || document);
  if (!strip || !button) return;
  const compact = matchMedia("(max-width: 640px)");
  const label = $("[data-shop-toggle-label]", button);
  const count = $$(".shop-strip-logos > li", strip).length;
  let expanded = false;
  const update = () => {
    const collapsed = compact.matches && !expanded;
    strip.classList.toggle("is-collapsed", collapsed);
    button.hidden = !compact.matches;
    button.setAttribute("aria-expanded", String(!collapsed));
    label.textContent = collapsed ? `Zobrazit všech ${count} obchodů` : "Skrýt další obchody";
    if (button.hidden && document.activeElement === button) $("a", strip)?.focus({ preventScroll: true });
  };
  button.addEventListener("click", () => { expanded = !expanded; update(); });
  compact.addEventListener("change", update);
  // Hide the extra logos only after the control works. Without JS every shop stays visible.
  update();
}

function renderReturning(d) {
  const box = $("[data-returning]"); if (!box) return;
  const links = [
    [d.list.length, "/seznam/", "Nákupní seznam"],
    [d.compare.length, "/porovnat/", "Porovnání"],
    [d.watch.length, "/hlidani/", "Hlídání ceny"],
    [d.pets.length, "/moji-mazlicci/", "Moji mazlíčci"],
  ].filter(([count]) => count > 0);
  if (!links.length) { box.hidden = true; box.replaceChildren(); return; }
  box.innerHTML = `<div><p class="eyebrow">Uloženo v tomto prohlížeči</p><h2>Pokračujte tam, kde jste skončili</h2></div><div class="returning-links">${links.map(([count, href, label]) => `<a class="btn-s" href="${href}">${label} <b>${count}</b></a>`).join("")}</div>`;
  box.hidden = false;
}

// ---------- measurement (only after consent; never profile data)
const GA = document.querySelector('meta[name="zv-ga"]')?.content || "";
function track(name, params = {}) { if (stored("zv-consent") !== "yes") return; if (window.gtag) window.gtag("event", name, params); else if (window.dataLayer && GA.startsWith("GTM-")) window.dataLayer.push({ event: name, ...params }); }
function startGA() {
  if (!GA || stored("zv-consent") !== "yes" || window.__zvGA) return; window.__zvGA = 1;
  window[`ga-disable-${GA}`] = false;
  window.dataLayer = window.dataLayer || [];
  window.gtag = function () { window.dataLayer.push(arguments); };
  window.gtag("consent", "default", { ad_storage: "denied", ad_user_data: "denied", ad_personalization: "denied", analytics_storage: "denied" });
  window.gtag("consent", "update", { analytics_storage: "granted" });
  const s = document.createElement("script"); s.async = true;
  s.src = GA.startsWith("GTM-") ? `https://www.googletagmanager.com/gtm.js?id=${encodeURIComponent(GA)}` : `https://www.googletagmanager.com/gtag/js?id=${encodeURIComponent(GA)}`;
  document.head.append(s);
  if (!GA.startsWith("GTM-")) { window.gtag("js", new Date()); window.gtag("config", GA, { anonymize_ip: true }); }
  else window.dataLayer.push({ "gtm.start": Date.now(), event: "gtm.js" });
}
function consentBar(force) {
  if (!GA) return;
  const c = stored("zv-consent");
  if (c && !force) { if (c === "yes") startGA(); return; }
  $(".consent")?.remove();
  const bar = document.createElement("div"); bar.className = "consent"; bar.setAttribute("role", "dialog"); bar.setAttribute("aria-label", "Souhlas s měřením");
  bar.innerHTML = '<p>Smíme měřit návštěvnost (Google Analytics)? Údaje z vašeho seznamu ani o mazlíčcích neposíláme.</p><div><button class="btn" data-c="yes">Povolit</button> <button class="btn alt" data-c="no">Odmítnout</button></div>';
  bar.addEventListener("click", (e) => {
    const v = e.target.dataset.c; if (!v) return;
    try { localStorage.setItem("zv-consent", v); } catch { toast("Volbu nelze uložit. Měření zůstává vypnuté."); bar.remove(); return; }
    bar.remove();
    if (v === "yes") { window[`ga-disable-${GA}`] = false; startGA(); window.gtag?.("consent", "update", { analytics_storage: "granted" }); }
    else {
      window[`ga-disable-${GA}`] = true;
      window.gtag?.("consent", "update", { analytics_storage: "denied", ad_storage: "denied", ad_user_data: "denied", ad_personalization: "denied" });
      document.cookie.split(";").forEach((part) => { const key = part.split("=")[0].trim(); if (/^_ga(?:_|$)|^_gid$|^_gat/.test(key)) for (const domain of ["", `; domain=${location.hostname}`, `; domain=.${location.hostname}`]) document.cookie = `${key}=; Max-Age=0; path=/${domain}`; });
      if (window.__zvGA) location.reload();
    }
  });
  document.body.append(bar); bar.querySelector("button").focus();
}

// ---------- product data (sharded JSON, loaded on demand)
const CATALOG_BUILD = document.querySelector('meta[name="zv-built"]')?.content || "";
const catalogFetch = (path) => fetch(L.catalogURL(path, CATALOG_BUILD));
const shardCache = {};
async function shardOf(slug) {
  const buf = await crypto.subtle.digest("SHA-1", new TextEncoder().encode(slug));
  const last = new Uint8Array(buf).at(-1) & 63;          // = SHARDS (64) in scripts/build.py
  return last.toString(16).padStart(2, "0");
}
async function products(slugs) {
  const out = Object.create(null);
  const need = {};
  for (const s of slugs) (need[await shardOf(s)] ||= []).push(s);
  await Promise.all(Object.keys(need).map(async (k) => {
    if (!shardCache[k]) shardCache[k] = catalogFetch(`/data/p/${k}.json`).then((r) => (r.ok ? r.json() : {})).catch(() => ({}));
    const rows = await shardCache[k];
    for (const s of need[k]) if (Object.hasOwn(rows, s) && rows[s]) out[s] = rows[s];
  }));
  return out;
}
let shopsP, metaP, catalogStaleHours = L.STALE_HOURS_DEFAULT;
let shopsCache = {};
const shops = () => (shopsP ||= catalogFetch("/data/shops.json").then((r) => r.json()).then((x) => (shopsCache = x)).catch(() => ({})));
// Local logo from /img/shops (same balancing as build.py shop_logo); empty when the shop has none.
const shopLogo = (sh, cls = "shop-logo") => {
  if (!sh || !sh.logo || !sh.lw || !sh.lh) return "";
  const hh = sh.lw / sh.lh > 1.8 ? 22 : 28;
  return `<img class="${cls}" src="${h(sh.logo)}" alt="${h(sh.name || "")}" width="${Math.round(sh.lw * hh / sh.lh)}" height="${hh}" loading="lazy" decoding="async">`;
};
const meta = () => (metaP ||= catalogFetch("/data/meta.json").then((r) => r.json()).then((m) => { if (Number.isFinite(m.stale_after_hours) && m.stale_after_hours > 0) catalogStaleHours = m.stale_after_hours; return m; }).catch(() => ({ stale_after_hours: L.STALE_HOURS_DEFAULT })));
const sizeTxt = (z) => {
  if (!z) return "neuvedeno";
  const f = (x, u) => (u === "g" && x >= 1000 ? `${String(+(x / 1000).toFixed(3)).replace(".", ",")} kg` : u === "ml" && x >= 1000 ? `${String(+(x / 1000).toFixed(3)).replace(".", ",")} l` : `${String(x).replace(".", ",")} ${u}`);
  return (z.count > 1 ? `${z.count} × ${f(z.each, z.unit)} = ` : "") + f(z.total, z.unit) + (z.alt ? ` / ${f(z.alt.total, z.alt.unit)}` : "");
};
const LABEL = {
  sp: { pes: "Psi", kocka: "Kočky", hlodavci: "Hlodavci a králíci", ptaci: "Ptáci", ryby: "Akvaristika", teraristika: "Teraristika" },
  c: { granule: "Granule", "mokre-krmivo": "Konzervy a kapsičky", krmivo: "Krmiva", pamlsky: "Pamlsky", stelivo: "Steliva", misky: "Misky, fontány a krmítka", pelisky: "Pelíšky a škrabadla", hracky: "Hračky", venceni: "Obojky, postroje a vodítka", pece: "Hygiena a péče", obleceni: "Oblečky", cestovani: "Cestování a přeprava", vycvik: "Výcvikové pomůcky", "boudy-kotce": "Boudy a kotce", dvirka: "Dvířka a zábrany" },
  ft: { kompletni: "Kompletní krmivo", doplnkove: "Doplňkové krmivo", pamlsek: "Pamlsek" },
  ls: { mlady: "Mládě", dospely: "Dospělý", senior: "Senior" },
  ds: { male: "Malá plemena", stredni: "Střední plemena", velke: "Velká plemena" },
};
const lab = (k, v) => (v ? LABEL[k][v] || v : "neuvedeno");
const fresh = (p) => (p.o || []).filter((o) => o.a === "in_stock" && !L.isStale(o));
const liveRow = (p, hours = catalogStaleHours) => L.liveProductRow(p, Date.now(), hours);

// ---------- buttons on cards / product pages
document.addEventListener("click", (e) => {
  const c = e.target.closest("[data-compare]");
  if (c) {
    const r = L.toggleCompare(load(), c.dataset.compare);
    if (!r.ok) { toast("Porovnat můžete nejvýš 4 produkty. Některý nejdřív odeberte."); return; }
    save(r.data); toast(r.data.compare.includes(c.dataset.compare) ? `Přidáno do porovnání (${r.data.compare.length}/4).` : "Odebráno z porovnání.");
    return;
  }
  const l = e.target.closest("[data-list]");
  if (l) { const d = load(); if (d.list.some((x) => x.slug === l.dataset.list)) { toast("Produkt už je v seznamu. Počet balení upravíte v seznamu."); return; } if (d.list.length >= L.DATA_LIMITS.list) { toast("Seznam už obsahuje 100 výrobků."); return; } if (save(L.addToList(d, l.dataset.list, 1))) toast("Přidáno do nákupního seznamu."); track("list_saved", { items: load().list.length }); return; }
  const w = e.target.closest("[data-watch]");
  if (w) { const d = load(); if (!d.watch.some((x) => x.slug === w.dataset.watch)) { if (d.watch.length >= L.DATA_LIMITS.watch) { toast("Hlídání už obsahuje 100 výrobků."); return; } d.watch.push({ slug: w.dataset.watch, targetH: null, stock: true }); if (!save(d)) return; } location.assign("/hlidani/?p=" + encodeURIComponent(w.dataset.watch)); return; }
  const note = e.target.closest("[data-note]");
  if (note) { location.assign("/zkusenosti/?p=" + encodeURIComponent(note.dataset.note)); return; }
  const go = e.target.closest("a.go");
  if (go) {
    const currentOffer = go.closest("[data-primary-offer]");
    const at = go.dataset.offerAt || currentOffer?.dataset.priceAt;
    if (!L.partnerUrl(go.href) || (at && L.isStale({ at }, Date.now(), catalogStaleHours))) {
      e.preventDefault();
      if (freshnessMeta) applyPriceFreshness(freshnessMeta);
      toast("Tato nabídka potřebuje nové ověření. Prohlédněte si všechny nabídky produktu.");
      return;
    }
    track("click_shop", L.shopClickParams(go.dataset.shop, go.dataset.placement));
  }
  if (e.target.id === "consent-open") consentBar(true);
});

// ---------- calculator widget (product page) + standalone calculator
function calcOut(priceH, packG, dailyG) {
  const r = L.feedingCost(priceH, packG, dailyG);
  if (!r) return '<p class="muted">Vyplňte cenu, hmotnost balení a denní dávku jako kladné hodnoty.</p>';
  return `<dl class="calc-res"><div><dt>Za den</dt><dd>${L.czk(r.dayH)}</dd></div><div><dt>Za 30 dní</dt><dd>${L.czk(r.monthH)}</dd></div>
    <div><dt>Za rok</dt><dd>${L.czk(r.yearH)}</dd></div><div><dt>Balení vydrží</dt><dd>${String(r.lastsDays).replace(".", ",")} dne</dd></div></dl>
    <p class="hint">Skutečně koupíte celá balení: na 30 dní ${r.packsMonth} ×, na rok ${r.packsYear} ×, tedy ${L.czk(r.packsMonth * priceH)} a ${L.czk(r.packsYear * priceH)}.</p>`;
}
function initCalcWidget() {
  const box = $("[data-calc]"); if (!box) return;
  const inp = $("#calc-g", box), out = $(".calc-out", box);
  let used = false;
  inp.addEventListener("input", () => { out.innerHTML = calcOut(+box.dataset.price, +box.dataset.pack, inp.value.replace(",", ".")); if (!used && L.feedingCost(+box.dataset.price, +box.dataset.pack, inp.value)) { used = true; track("calc_used", { where: "product" }); } });
}

async function appCalc(root) {
  root.innerHTML = `<div class="panel"><form class="calc-form" novalidate>
    <fieldset><legend>Krmivo</legend>
      <div class="field"><label for="cf-q">Najít krmivo v našem srovnání (nepovinné)</label><input id="cf-q" type="search" autocomplete="off" placeholder="např. Brit Care 3 kg"></div>
      <ul class="pick" id="cf-pick" aria-label="Nalezená krmiva"></ul>
      <div class="row2"><div class="field"><label for="cf-p">Cena balení (Kč)</label><input id="cf-p" type="number" inputmode="decimal" min="0.01" step="0.01" required></div>
      <div class="field"><label for="cf-w">Hmotnost balení (g)</label><input id="cf-w" type="number" inputmode="decimal" min="1" step="1" required></div></div>
    </fieldset>
    <div class="field"><label for="cf-d">Denní dávka (g)</label><input id="cf-d" type="number" inputmode="decimal" min="0.1" step="1" required></div>
    <p class="hint">Dávku vezměte z obalu nebo z toho, kolik zvíře skutečně sní. Za vás ji nedopočítáváme.</p></form>
    <output id="cf-out" aria-live="polite"></output><div id="cf-offer" class="tool-next" hidden></div></div>
    <p class="tool-return"><a href="/#druhy">Prohlédnout produkty podle zvířete</a><a href="/pruvodce/">Pomoc s výběrem krmiva</a></p>`;
  const p = $("#cf-p", root), w = $("#cf-w", root), d = $("#cf-d", root), out = $("#cf-out", root);
  let used = false;
  const upd = () => { const ph = Math.round(parseFloat(p.value.replace(",", ".")) * 100); out.innerHTML = calcOut(ph, w.value.replace(",", "."), d.value.replace(",", ".")); if (!used && L.feedingCost(ph, w.value, d.value)) { used = true; track("calc_used", { where: "calculator" }); } };
  [p, w, d].forEach((x) => x.addEventListener("input", upd));
  const [idx] = await Promise.all([searchIndex(), shops()]);
  const q = $("#cf-q", root), pick = $("#cf-pick", root), offerBox = $("#cf-offer", root);
  let selection = 0, selectedProduct = null;
  q.addEventListener("input", () => {
    selection++;
    offerBox.hidden = true; offerBox.innerHTML = "";
    if (selectedProduct) { selectedProduct = null; p.value = ""; w.value = ""; upd(); }
    const t = norm(q.value); if (t.length < 2) { pick.innerHTML = ""; return; }
    const hits = matches(idx, t).slice(0, 8);
    pick.innerHTML = hits.map((r) => `<li><button type="button" data-s="${h(r[0])}">${h(r[1])}</button></li>`).join("") || '<li class="hint">Krmivo jsme nenašli. Cenu a hmotnost můžete vyplnit ručně.</li>';
  });
  const selectProduct = async (slug) => {
    const request = ++selection;
    // Clear the previous selection immediately, including when the next product
    // is missing or has no eligible offer. Never reuse another product's price.
    p.value = ""; w.value = ""; pick.innerHTML = ""; selectedProduct = null;
    offerBox.hidden = true; offerBox.innerHTML = ""; upd();
    const [P, M] = await Promise.all([products([slug]), meta()]);
    if (request !== selection) return false;
    const pr = P[slug], values = L.calculatorProductValues(pr, Date.now(), M.stale_after_hours || L.STALE_HOURS_DEFAULT);
    p.value = values.price; w.value = values.pack;
    if (pr) {
      q.value = pr.t; selectedProduct = pr;
      offerBox.innerHTML = `<h2>Vybrané krmivo</h2><p><a href="/produkt/${h(pr.s)}/">${h(pr.t)}</a></p>${productOfferHTML(pr, "calculator")}`;
      offerBox.hidden = false;
      if (freshnessMeta) applyPriceFreshness(freshnessMeta);
    }
    if (!values.price) toast("Nemáme aktuální cenu skladem. Zadejte cenu, kterou sami ověříte v obchodě.");
    else if (!values.pack) toast("U tohoto produktu neznáme hmotnost balení v gramech, doplňte ji.");
    upd();
    return !!pr;
  };
  pick.addEventListener("click", async (e) => {
    const b = e.target.closest("button[data-s]"); if (!b) return;
    if (await selectProduct(b.dataset.s)) d.focus();
  });
  const pre = new URLSearchParams(location.search).get("p");
  if (pre && /^[a-z0-9-]{1,90}$/.test(pre)) await selectProduct(pre);
}

// ---------- search
let idxP, searchUnavailable = false;
const searchIndex = () => (idxP ||= catalogFetch("/data/search.json").then((response) => {
  if (!response.ok) throw new Error("search unavailable");
  return response.json();
}).then((rows) => { searchUnavailable = false; return rows; }).catch(() => {
  searchUnavailable = true; idxP = null; return [];
}));
const norm = (s) => String(s).toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/\s+/g, " ").trim();
function matches(idx, q) { const ws = norm(q).split(" ").filter(Boolean); return idx.filter((r) => { const t = norm(r[1]); return ws.every((w) => t.includes(w)); }); }
function initHeaderSearch() {
  const q = $("#q"), box = $("#sugg"); if (!q || !box) return;
  let request = 0, selected = -1;
  q.setAttribute("role", "combobox"); q.setAttribute("aria-autocomplete", "list");
  q.setAttribute("aria-haspopup", "listbox"); q.setAttribute("aria-controls", box.id);
  box.setAttribute("role", "listbox"); box.setAttribute("aria-label", "Návrhy produktů");
  const status = document.createElement("span"); status.className = "sr"; status.setAttribute("role", "status");
  q.form?.append(status);
  const close = () => {
    request++; selected = -1; box.hidden = true;
    q.setAttribute("aria-expanded", "false"); q.removeAttribute("aria-activedescendant");
    $$("[role=option]", box).forEach((option) => option.setAttribute("aria-selected", "false"));
  };
  const activate = (index) => {
    const options = $$('[role="option"]', box);
    selected = Math.max(-1, Math.min(index, options.length - 1));
    options.forEach((option, i) => option.setAttribute("aria-selected", String(i === selected)));
    if (selected < 0) q.removeAttribute("aria-activedescendant");
    else { q.setAttribute("aria-activedescendant", options[selected].id); options[selected].scrollIntoView({ block: "nearest" }); }
  };
  const suggest = async () => {
    const value = q.value.trim(), token = ++request;
    if (value.length < 2) { close(); status.textContent = ""; return; }
    const hits = matches(await searchIndex(), value);
    if (token !== request || q.value.trim() !== value || document.activeElement !== q) return;
    selected = -1; q.removeAttribute("aria-activedescendant");
    const shown = hits.slice(0, 6);
    box.innerHTML = shown.map((row, i) => `<li role="presentation"><a id="search-option-${i}" role="option" aria-selected="false" tabindex="-1" href="/produkt/${h(row[0])}/">${h(row[1])}</a></li>`).join("") +
      (hits.length ? `<li role="presentation"><a id="search-option-all" class="sugg-more" role="option" aria-selected="false" tabindex="-1" href="/hledat/?q=${encodeURIComponent(value)}">Zobrazit všechny výsledky (${hits.length})</a></li>` : "");
    box.hidden = !hits.length; q.setAttribute("aria-expanded", String(!!hits.length));
    status.textContent = hits.length ? `Nalezeno ${hits.length} produktů. Návrhy vyberete šipkami, Enter je otevře.` : "Návrh nenalezen. Stiskněte Enter pro vyhledávání.";
  };
  q.addEventListener("input", suggest);
  q.addEventListener("focus", suggest);
  q.addEventListener("keydown", (event) => {
    if (event.isComposing) return;
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      if (box.hidden) { if (q.value.trim().length >= 2) { event.preventDefault(); suggest(); } return; }
      event.preventDefault(); activate(selected + (event.key === "ArrowDown" ? 1 : -1));
    } else if (event.key === "Enter" && !box.hidden && selected >= 0) {
      event.preventDefault(); const target = $$('[role="option"]', box)[selected]; if (target) location.assign(target.href);
    } else if (event.key === "Escape") {
      // Dismiss the inner popup first; a second Escape may close an open menu.
      if (!box.hidden) { event.preventDefault(); event.stopPropagation(); }
      close();
    }
    else if (event.key === "Tab") close();
  });
  q.form?.addEventListener("focusout", (event) => { if (!q.form.contains(event.relatedTarget)) close(); });
  q.form?.addEventListener("submit", close);
  document.addEventListener("click", (event) => { if (!q.form?.contains(event.target)) close(); });
}
async function appSearch(root) {
  const query = (new URLSearchParams(location.search).get("q") || "").trim();
  const input = $("#q"); if (input) input.value = query;
  root.innerHTML = '<p role="status">Hledáme v katalogu…</p>';
  const hits = query.length >= 2 ? matches(await searchIndex(), query) : [];
  const recover = (title, copy) => `<section class="empty empty-state"><h2>${title}</h2><p>${copy}</p><div class="row-btns"><button type="button" class="btn" data-search-edit>Upravit hledání</button><a class="btn alt" href="/#druhy">Vybrat podle zvířete</a><a class="btn-s" href="/pruvodce/">Pomoc s výběrem</a></div></section>`;
  if (!hits.length) {
    root.innerHTML = query.length < 2
      ? recover("Co pro svého mazlíčka hledáte?", "Napište alespoň dvě písmena. Stačí název značky, produktu nebo třeba slovo stelivo.")
      : searchUnavailable
        ? recover("Katalog se nepodařilo načíst", "Zkuste hledání znovu za chvíli. Kategorie a průvodce můžete procházet dál.")
        : recover(`Pro „${h(query)}“ jsme nic nenašli`, "Zkuste kratší název nebo jen značku. Můžete také vybrat kategorii podle svého zvířete.");
    $("[data-search-edit]", root)?.addEventListener("click", () => { input?.focus(); input?.select(); });
    return;
  }
  root.innerHTML = `<p id="search-summary" role="status">Nalezeno ${hits.length} produktů pro „${h(query)}“.</p><ul class="grid" id="search-results"></ul><p class="search-more"><button type="button" class="btn alt" id="search-more">Zobrazit další produkty</button></p>`;
  const grid = $("#search-results", root), more = $("#search-more", root), summary = $("#search-summary", root);
  let shown = 0, loading = false;
  const showMore = async () => {
    if (loading) return; loading = true; more.disabled = true;
    const batch = hits.slice(shown, shown + 24);
    const [P, M] = await Promise.all([products(batch.map((row) => row[0])), meta()]);
    grid.insertAdjacentHTML("beforeend", batch.map((row) => P[row[0]]
      ? cardHTML(L.liveProductRow(P[row[0]], Date.now(), M.stale_after_hours || L.STALE_HOURS_DEFAULT))
      : `<li class="card"><a class="card-a" href="/produkt/${h(row[0])}/">${row[3] ? `<img class="pimg" src="${h(row[3])}" alt="" width="240" height="240" loading="lazy" referrerpolicy="no-referrer">` : '<div class="pimg noimg"></div>'}<span class="ttl">${h(row[1])}</span></a><p class="hint">Aktuální nabídky najdete na detailu produktu.</p></li>`).join(""));
    shown += batch.length; more.hidden = shown >= hits.length; more.disabled = false; loading = false;
    summary.textContent = `Zobrazeno ${shown} z ${hits.length} produktů pro „${query}“.`;
    counters();
  };
  more.addEventListener("click", showMore);
  await showMore();
}

// ---------- listing filters (hash state = no new indexable URLs)
async function initFilters() {
  const box = $(".filters[data-list-key]"); if (!box) return;
  const [rows, M] = await Promise.all([catalogFetch(`/data/l/${box.dataset.listKey}.json`).then((r) => r.json()).catch(() => null), meta(), shops()]);
  if (!rows) return;
  const brands = [...new Set(rows.map((r) => r.b).filter(Boolean))].sort((a, b) => a.localeCompare(b, "cs"));
  // Capped-out products have no page of their own; their cards link straight to the shop. Included in filter results
  // by default (opt-out #x=0) and listed after the last catalogue page; their data loads only when needed.
  const extraCount = +box.dataset.extra || 0, extraParts = Math.min(+box.dataset.extraParts || 0, 100);
  let extraRows = null, extraLoading = null;
  const loadExtra = () => extraLoading ||= Promise.all(Array.from({ length: extraParts }, (_, i) =>
    catalogFetch(`/data/l/${box.dataset.listKey}-x${i + 1}.json`).then((r) => r.json()).catch(() => [])))
    .then((parts) => { extraRows = parts.flat().filter((r) => r && r.x === 1); });
  const stages = [...new Set(rows.map((r) => r.ls).filter(Boolean))];
  const pets = load().pets.filter((p) => p.species && p.stage && stages.includes(p.stage));
  box.innerHTML = `<form class="fl" aria-label="Filtry">
    <div><label for="f-b">Značka</label><select id="f-b"><option value="">Všechny</option>${brands.map((b) => `<option>${h(b)}</option>`).join("")}</select></div>
    ${stages.length ? `<div><label for="f-l">Fáze života</label><select id="f-l"><option value="">Všechny</option>${stages.map((s) => `<option value="${s}">${lab("ls", s)}</option>`).join("")}</select></div>` : ""}
    <div><label for="f-s">Řazení</label><select id="f-s"><option value="">Doporučené (obchody, cena za jednotku)</option><option value="u">Cena za kg / l / ks</option><option value="p">Cena</option></select></div>
    <div class="chk"><input id="f-f" type="checkbox"><label for="f-f">Jen s aktuální nabídkou</label></div>
    ${extraCount ? `<div class="chk"><input id="f-x" type="checkbox" checked><label for="f-x">I produkty z jediného obchodu (${extraCount.toLocaleString("cs-CZ")})</label></div>` : ""}
    ${pets.length ? `<div><label for="f-pet">Fáze podle mazlíčka</label><select id="f-pet"><option value="">Nevybráno</option>${pets.map((p) => `<option value="${h(p.id)}">${h(p.nick || lab("sp", p.species))}</option>`).join("")}</select></div>` : ""}
    <button type="reset" class="btn-s" id="f-clear" hidden>Zrušit filtry</button>
    <p class="fl-n" aria-live="polite"></p></form>`;
  const grid = $("#grid"), pager = $(".pager"), html0 = grid.innerHTML;
  const moreBox = document.createElement("p"); moreBox.className = "filter-more"; moreBox.hidden = true;
  moreBox.innerHTML = '<button type="button" class="btn alt">Zobrazit dalších 50 produktů</button>';
  grid.after(moreBox);
  const more = $("button", moreBox), pageSize = 50;
  let page = 1;
  const el = { b: $("#f-b", box), l: $("#f-l", box), s: $("#f-s", box), f: $("#f-f", box), x: $("#f-x", box), pet: $("#f-pet", box) };
  const withExtras = async () => {
    await loadExtra();
    const known = new Set([...el.b.options].map((o) => o.value));
    const added = [...new Set(extraRows.map((r) => r.b).filter((b) => b && !known.has(b)))];
    if (added.length) {
      const current = el.b.value, all = [...known].filter(Boolean).concat(added).sort((a, b) => a.localeCompare(b, "cs"));
      el.b.innerHTML = `<option value="">Všechny</option>${all.map((b) => `<option>${h(b)}</option>`).join("")}`;
      el.b.value = current;
    }
  };
  // After the last crawlable page: the best-ranked single-shop products, 50 at a time, loaded when scrolled near.
  let tail = null;
  if (extraCount && box.dataset.lastPage) {
    tail = document.createElement("section"); tail.className = "extra-tail"; tail.setAttribute("aria-labelledby", "extra-h");
    tail.innerHTML = `<div class="section-heading"><h2 id="extra-h">Další produkty z jednoho obchodu</h2><span class="section-hint">${extraCount.toLocaleString("cs-CZ")} ${extraCount === 1 ? "produkt" : extraCount >= 2 && extraCount <= 4 ? "produkty" : "produktů"}</span></div>
      <p class="muted small">Tyto produkty prodává jen jeden obchod, proto u nich nemáme srovnání. Odkaz vede rovnou do obchodu.</p>
      <ul class="grid" id="extra-grid"></ul><p class="filter-more"><button type="button" class="btn alt">Zobrazit další produkty</button></p>`;
    (pager || moreBox).after(tail);
    const tailGrid = $("#extra-grid", tail), tailMore = $(".filter-more", tail), tailBtn = $("button", tail);
    let tailShown = 0;
    const tailNext = async () => {
      tailBtn.disabled = true;
      await withExtras();
      const batch = extraRows.slice(tailShown, tailShown + pageSize);
      tailGrid.insertAdjacentHTML("beforeend", batch.map(extraCardHTML).join(""));
      tailShown += batch.length; tailBtn.disabled = false;
      tailMore.hidden = tailShown >= extraRows.length;
      if (!tailShown) tail.hidden = true;
    };
    tailMore.hidden = true;
    tailBtn.addEventListener("click", tailNext);
    const io = new IntersectionObserver((entries) => {
      if (entries.some((e) => e.isIntersecting)) { io.disconnect(); tailNext(); }
    }, { rootMargin: "800px 0px" });
    io.observe(tail);
  }
  const apply = async () => {
    const f = { b: el.b.value, l: el.l?.value || "", s: el.s.value, f: el.f.checked ? "1" : "", x: el.x && !el.x.checked ? "0" : "" };
    if (tail) tail.hidden = Object.values(f).some(Boolean);
    if (extraCount && f.x !== "0" && Object.values(f).some(Boolean) && !extraRows) {
      $(".fl-n", box).textContent = "Načítám další produkty…";
      await withExtras();
    }
    const active = Object.values(f).some(Boolean);
    $("#f-clear", box).hidden = !active && !el.pet?.value;
    if (!active) {
      page = 1; grid.innerHTML = html0; moreBox.hidden = true;
      pager && (pager.hidden = false); $(".fl-n", box).textContent = "";
      history.replaceState(null, "", location.pathname + location.search);
      counters(); return;
    }
    const now = Date.now(), hours = M.stale_after_hours || L.STALE_HOURS_DEFAULT;
    const r = L.listingResults(f.x !== "0" && extraRows ? rows.concat(extraRows) : rows, f, now, hours);
    page = Math.max(1, Math.min(page, Math.ceil(r.length / pageSize) || 1));
    const shown = Math.min(page * pageSize, r.length), remaining = r.length - shown;
    const hash = new URLSearchParams(Object.entries(f).filter(([, value]) => value));
    if (page > 1) hash.set("p", String(page));
    history.replaceState(null, "", "#" + hash);
    grid.innerHTML = r.slice(0, shown).map(cardHTML).join("") || '<li class="empty empty-state"><h2>Tahle kombinace nemá výsledek</h2><p>Zrušte některý z filtrů nebo vyberte jinou značku.</p><button type="button" class="btn-s" data-reset-filters>Zrušit všechny filtry</button></li>';
    pager && (pager.hidden = true);
    moreBox.hidden = remaining === 0;
    more.textContent = `Zobrazit další produkty (${Math.min(pageSize, remaining)})`;
    $(".fl-n", box).textContent = `Zobrazeno ${shown} z ${r.length} odpovídajících produktů.`;
    counters();
  };
  const restore = () => {
    const state = new URLSearchParams(location.hash.slice(1));
    el.b.value = state.get("b") || ""; if (el.l) el.l.value = state.get("l") || "";
    el.s.value = state.get("s") || ""; el.f.checked = state.get("f") === "1";
    if (el.x) el.x.checked = state.get("x") !== "0";
    if (el.pet) el.pet.value = "";
    page = /^\d{1,5}$/.test(state.get("p") || "") ? Math.max(1, +state.get("p")) : 1;
    apply();
  };
  const reset = () => {
    for (const input of Object.values(el)) if (input) {
      if (input.type === "checkbox") input.checked = input === el.x;
      else input.value = "";
    }
    page = 1; apply();
    $(".fl-n", box).textContent = "Filtry zrušeny.";
  };
  $("form", box).addEventListener("reset", (event) => { event.preventDefault(); reset(); el.b.focus(); });
  $("form", box).addEventListener("submit", (event) => event.preventDefault());
  grid.addEventListener("click", (event) => { if (event.target.closest("[data-reset-filters]")) { reset(); el.b.focus(); } });
  box.addEventListener("change", (event) => {
    if (event.target === el.pet) {
      const pet = pets.find((p) => p.id === el.pet.value);
      if (el.l && pet?.stage) el.l.value = pet.stage;
    } else if (event.target === el.l && el.pet) el.pet.value = "";
    page = 1; apply();
  });
  more.addEventListener("click", () => {
    const previous = $$(".card", grid).length;
    page++; apply();
    const firstNew = $$(".card-a", grid)[previous];
    if (firstNew) { firstNew.focus({ preventScroll: true }); firstNew.scrollIntoView({ block: "start", behavior: "instant" }); }
  });
  window.addEventListener("hashchange", () => {
    if (!location.hash || /(?:^#|&)(?:b|l|s|f|x|p)=/.test(location.hash)) restore();
  });
  if (/(?:^#|&)(?:b|l|s|f|x|p)=/.test(location.hash)) restore();
}
function cardShops(r, n) {
  const count = n ? n + (n === 1 ? " obchod" : n < 5 ? " obchody" : " obchodů") : "Bez aktuální nabídky skladem";
  const best = n ? L.offerFor(r, null, Date.now(), catalogStaleHours) : null;
  const logo = best ? shopLogo(shopsCache[best.s], "shop-logo sm") : "";
  return logo ? `${logo}${n > 1 ? ` · ${count}` : ""}` : count;
}

function extraCardHTML(r) {
  const best = L.partnerOffer(r, null, Date.now(), catalogStaleHours);
  if (!best) return "";
  const shopName = shopsCache[best.s]?.name || best.s;
  const img = r.i ? `<img class="pimg" src="${h(r.i)}" alt="${h(r.t)}" width="240" height="240" loading="lazy" referrerpolicy="no-referrer">` : '<div class="pimg noimg"></div>';
  return `<li class="card card-extra" data-price-at="${h(best.at)}"><span class="card-a">${img}<span class="ttl">${h(r.t)}</span></span>
    <span class="meta"><span class="price">${L.czk(best.p)}</span>${r.u ? `<span class="unit">${L.czk(r.u)}/${h(r.ul)}</span>` : ""}<span class="shops">${shopLogo(shopsCache[best.s], "shop-logo sm") || h(shopName)} · jen 1 obchod</span></span>
    <a class="card-offers go" href="${h(L.partnerUrl(best.g))}" target="_blank" rel="sponsored nofollow noopener" data-shop="${h(best.s)}" data-offer-at="${h(best.at)}" data-placement="listing_extra">Do obchodu ${h(shopName)} <span class="sr">(nové okno)</span></a></li>`;
}

function cardHTML(r) {
  if (r.x === 1) return extraCardHTML(r);
  r = liveRow(r);
  const n = r.n;
  const at = L.offerFor(r, null, Date.now(), catalogStaleHours)?.at || "";
  return `<li class="card"${at ? ` data-price-at="${h(at)}"` : ""}><a href="/produkt/${h(r.s)}/" class="card-a">${r.i ? `<img class="pimg" src="${h(r.i)}" alt="${h(r.t)}" width="240" height="240" loading="lazy" referrerpolicy="no-referrer">` : '<div class="pimg noimg"></div>'}<span class="ttl">${h(r.t)}</span></a>
    <span class="meta">${n ? `<span class="price">od ${L.czk(r.m)}</span>` : '<span class="price muted">bez aktuální nabídky</span>'}${n && r.u ? `<span class="unit">${L.czk(r.u)}/${h(r.ul)}</span>` : ""}<span class="shops">${cardShops(r, n)}</span></span>
    <a class="card-offers" href="/produkt/${h(r.s)}/#nabidky" aria-label="Zobrazit nabídky: ${h(r.t)}">Zobrazit nabídky <svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><use href="/img/ui/brand-icons.svg#arrow-right"/></svg></a>
    <span class="acts"><button type="button" class="btn-s" data-compare="${h(r.s)}">Porovnat</button><button type="button" class="btn-s" data-list="${h(r.s)}">Do seznamu</button></span></li>`;
}

// ---------- compare (max 4)
async function appCompare(root) {
  const d = load();
  if (!d.compare.length) { root.innerHTML = '<section class="empty empty-state"><h2>Vyberte si produkty vedle sebe</h2><p>U produktu klikněte na „Porovnat“. Najednou porovnáte až 4 produkty, jejich balení, ceny a náklady na krmení.</p><div class="row-btns"><a class="btn" href="/#druhy">Vybrat produkty</a><a class="btn alt" href="/pruvodce/">Pomoc s výběrem</a></div></section>'; return; }
  const [P, M] = await Promise.all([products(d.compare), meta(), shops()]);
  const loaded = d.compare.map((s) => P[s]).filter(Boolean), missing = d.compare.length - loaded.length;
  const daily = d.compareDailyG || "";
  const render = (dg) => {
    if (!loaded.length) {
      root.innerHTML = '<section class="empty empty-state"><h2>Produkty se nepodařilo načíst</h2><p>Váš výběr jsme zachovali. Zkuste obnovit stránku, nebo si do porovnání vyberte jiné produkty.</p><div class="row-btns"><a class="btn" href="/#druhy">Prohlédnout produkty</a><button type="button" class="btn alt" id="cmp-clear">Vyprázdnit porovnání</button></div></section>';
      return;
    }
    const items = loaded.map((p) => liveRow(p, M.stale_after_hours || L.STALE_HOURS_DEFAULT));
    const row = (label, f) => `<tr><th scope="row">${label}</th>${items.map((p) => `<td>${f(p)}</td>`).join("")}</tr>`;
    const priceValue = (p, value) => {
      const at = L.offerFor(p, null, Date.now(), catalogStaleHours)?.at;
      return at ? `<span data-price-at="${h(at)}" data-expiring-price>${value}</span>` : value;
    };
    const hasFood = items.some((p) => ["granule", "mokre-krmivo", "krmivo"].includes(p.c));
    root.innerHTML = `${missing ? '<p class="warn">Část produktů se nepodařilo načíst. V porovnání je máte dál uložené; zkuste stránku později obnovit.</p>' : ""}
      <p class="tool-return"><a href="/#druhy">Přidat další produkty do porovnání</a></p>
      ${items.length > 1 ? '<p class="comparison-scroll-hint">Další produkty zobrazíte posunutím tabulky do strany.</p>' : ""}
      <div class="tbl-wrap" data-scroll tabindex="0" role="region" aria-label="Tabulka porovnání produktů"><table class="cmp" data-count="${items.length}"><caption class="sr">Porovnání produktů</caption><thead><tr><td></td>${items.map((p) => `<th scope="col"><a href="/produkt/${h(p.s)}/">${h(p.t)}</a><br><button type="button" class="btn-s" data-rm="${h(p.s)}">Odebrat</button></th>`).join("")}</tr></thead><tbody>
      ${row("Aktuální nabídka", (p) => productOfferHTML(p, "compare"))}
      ${row("Balení", (p) => sizeTxt(p.z))}${row("Cena za jednotku", (p) => p.u ? priceValue(p, `${L.czk(p.u)}/${h(p.ul)}`) : "neuvedeno")}${row("Obchodů s aktuální nabídkou", (p) => priceValue(p, p.n))}
      ${row("Druh zvířete", (p) => lab("sp", p.sp))}${row("Kategorie", (p) => lab("c", p.c))}${row("Typ krmiva", (p) => (["granule", "mokre-krmivo", "krmivo", "pamlsky"].includes(p.c) ? lab("ft", p.ft) : "–"))}
      ${row("Životní fáze", (p) => lab("ls", p.ls))}
      ${hasFood ? row("Náklad za 30 dní při zadané dávce", (p) => { if (!["granule", "mokre-krmivo", "krmivo"].includes(p.c)) return "netýká se tohoto produktu"; const r = p.z?.unit === "g" && p.m ? L.feedingCost(p.m, p.z.total, dg) : null; return r ? priceValue(p, L.czk(r.monthH)) : dg ? "nelze spočítat" : "zadejte dávku pod tabulkou"; }) : ""}
      ${row("Složení", () => "uvádí obal; srovnáváme jen údaje obchodů")}
      </tbody></table></div>
      ${hasFood ? `<div class="panel"><div class="field"><label for="cmp-d">Denní dávka pro výpočet nákladů (g, nepovinné)</label><input id="cmp-d" type="number" min="0.1" step="1" value="${h(dg)}"></div>
      <p class="hint">Stejná gramová dávka u různých krmiv neznamená stejnou výživu; dávku berte z obalu konkrétního krmiva.</p></div>` : ""}
      <p class="hint">Ceny platí pro konkrétní balení, bez dopravy. Dostupnost a konečnou cenu ověřte v obchodě. Odkazy do obchodů jsou affiliate.</p>
      <p><button type="button" class="btn alt" id="cmp-clear">Vyprázdnit porovnání</button></p>`;
    $("#cmp-d", root)?.addEventListener("change", (e) => {
      const value = e.target.value;
      save({ ...load(), compareDailyG: +value || null }); render(value);
      $("#cmp-d", root)?.focus({ preventScroll: true });
    });
    if (freshnessMeta) applyPriceFreshness(freshnessMeta);
  };
  render(daily);
  root.onclick = (e) => {
    const rm = e.target.closest("[data-rm]");
    if (rm) { save(L.toggleCompare(load(), rm.dataset.rm).data); appCompare(root); }
    if (e.target.id === "cmp-clear") { save({ ...load(), compare: [] }); appCompare(root); }
  };
}

// ---------- shopping list
async function appList(root) {
  const d = load();
  const [P, S, M] = await Promise.all([products(d.list.map((x) => x.slug)), shops(), meta()]);
  const tools = dataTools();
  const now = Date.now(), hours = M.stale_after_hours || 72;
  if (!d.list.length) { root.innerHTML = `<section class="empty empty-state"><h2>Váš příští nákup začíná tady</h2><p>U produktu klikněte na „Do seznamu“. Oblíbené věci pak najdete pohromadě a uvidíte, kde je nakoupit.</p><div class="row-btns"><a class="btn" href="/#druhy">Vybrat produkty</a><a class="btn alt" href="/vybava/">Co pořídit novému mazlíčkovi</a></div></section>${tools}`; bindData(root, appList); return; }
  const pets = d.pets;
  const rows = d.list.map((it) => {
    const p = P[it.slug];
    const best = L.offerFor(p, null, now, hours);
    return `<li class="li-row"><div class="li-t">${p ? `<a href="/produkt/${h(it.slug)}/">${h(p.t)}</a> <span class="muted">${sizeTxt(p.z)}</span>` : `<span class="muted">Údaje produktu se nepodařilo načíst (${h(it.slug)}). Položku ponecháváme v seznamu.</span>`}</div>
      <label class="sr" for="q-${h(it.slug)}">Množství</label><input id="q-${h(it.slug)}" type="number" min="1" max="99" value="${it.qty}" data-qty="${h(it.slug)}">
      ${pets.length ? `<label class="sr" for="pt-${h(it.slug)}">Pro koho</label><select id="pt-${h(it.slug)}" data-pet="${h(it.slug)}"><option value="">–</option>${pets.map((pt) => `<option value="${h(pt.id)}"${pt.id === it.pet ? " selected" : ""}>${h(pt.nick || lab("sp", pt.species))}</option>`).join("")}</select>` : ""}
      <button type="button" class="btn-s" data-del="${h(it.slug)}">Odebrat</button>
      <div class="list-offer">${best ? `${L.czk(best.p)} za balení · ${shopLogo(S[best.s], "shop-logo sm") || h(S[best.s]?.name || best.s)} ${merchantLink(best, "Do obchodu", "shopping_list")}` : '<span class="muted">Bez aktuální nabídky skladem.</span>'}</div></li>`;
  }).join("");
  const T = L.listTotals(d.list, P, S, now, hours);
  const shopRows = T.shops.map((r) => {
    const shippingPrice = r.shipping.known ? L.czk(r.shipping.h)
      : Number.isFinite(r.shipping.fromH) ? "od " + L.czk(r.shipping.fromH) : "Ověřte v obchodě";
    const estimated = Number.isFinite(r.totalFromH);
    const totalPrice = r.totalH !== null ? L.czk(r.totalH)
      : estimated ? "od " + L.czk(r.totalFromH) : "Nelze doložit";
    const sourceUrl = L.shippingSourceUrl(r.shipping.sourceUrl);
    const checked = L.validDate(r.shipping.verified)
      ? new Date(r.shipping.verified + "T00:00:00Z").toLocaleDateString("cs-CZ", { timeZone: "Europe/Prague" }) : "";
    const provenance = [sourceUrl ? `<a href="${h(sourceUrl)}" target="_blank" rel="noopener noreferrer">Podmínky dopravy<span class="sr"> (nové okno)</span></a>` : "",
      checked ? `ověřeno ${h(checked)}` : ""].filter(Boolean).join(" · ");
    const shippingDetails = r.shipping.note || provenance
      ? `<p class="shipping-details">${h(r.shipping.note)}${r.shipping.note && provenance ? "<br>" : ""}${provenance}</p>` : "";
    const links = d.list.map((it) => {
      const p = P[it.slug], o = L.offerFor(p, r.shop, now, hours);
      if (!o) return "";
      return `<li><span>${it.qty} × ${h(p.t)}<small>${L.czk(o.p * it.qty)} za položku</small></span>${merchantLink(o, "Do obchodu", "shopping_list")}</li>`;
    }).join("");
    return `<section class="panel merchant-list"><h3 class="offer-shop">${shopLogo(S[r.shop])}<span>${h(r.name)}</span>${T.cheapestFinal === r.shop ? ' <span class="tool-badge">Nejnižší doložený součet</span>' : ""}</h3>
      ${r.complete ? `<dl class="merchant-totals"><div><dt>Zboží</dt><dd>${L.czk(r.goodsH)}</dd></div><div><dt>Doprava</dt><dd>${shippingPrice}</dd></div><div><dt>${estimated ? "Orientační součet" : "Celkem včetně dopravy"}</dt><dd>${totalPrice}</dd></div></dl>
        ${shippingDetails}<p class="hint">Nejstarší použitá cena: ${r.oldest ? new Date(r.oldest).toLocaleString("cs-CZ", { timeZone: "Europe/Prague" }) : "neuvedeno"}.</p>`
      : `<p class="warn">Celý seznam zde aktuálně nekoupíte. Chybí ${r.missing.length} z ${d.list.length} položek nebo nemají čerstvou nabídku skladem.</p><details><summary>Chybějící položky</summary><ul>${r.missing.map((s) => `<li>${h(P[s]?.t || s)}</li>`).join("")}</ul></details>`}
      ${links ? `<ul class="merchant-links">${links}</ul>` : ""}</section>`;
  }).join("");
  root.innerHTML = `<p class="tool-return"><a href="/#druhy">Přidat další produkty do seznamu</a></p><ul class="li">${rows}</ul>
    <h2>Kde koupíte celý seznam</h2>
    <p>Položky otevřete přímo u vybraného obchodu a vložte do jeho košíku. Počet balení nastavte podle seznamu. Odkazy košík automaticky nenaplňují.</p>${shopRows}
    <p class="hint">${T.cheapestFinal ? "Součet porovnáváme jen mezi zde uvedenými obchody. " : "Z dostupných cen a údajů o dopravě nelze prokázat nejlevnější konečný nákup. "}Kupóny, klubové ceny a slevy pro nové zákazníky nezapočítáváme. Konečnou cenu a dostupnost ověřte v obchodě. Odkazy jsou affiliate.</p>
    ${tools}`;
  root.onchange = (e) => {
    const q = e.target.dataset.qty, pt = e.target.dataset.pet;
    if (q) { const v = Math.max(1, Math.min(99, parseInt(e.target.value, 10) || 1)); const dd = load(); save({ ...dd, list: dd.list.map((x) => (x.slug === q ? { ...x, qty: v } : x)) }); appList(root); }
    if (pt) { const dd = load(); save({ ...dd, list: dd.list.map((x) => (x.slug === pt ? { ...x, pet: e.target.value || null } : x)) }); }
  };
  root.onclick = (e) => { const del = e.target.closest("[data-del]")?.dataset.del; if (del) { const dd = load(); save({ ...dd, list: dd.list.filter((x) => x.slug !== del) }); appList(root); } };
  bindData(root, appList);
}
function merchantLink(offer, label, placement, primary = false) {
  const current = L.partnerOffer({ o: offer ? [offer] : [] }, null, Date.now(), catalogStaleHours);
  const url = current && L.partnerUrl(current.g);
  const where = L.shopClickParams(null, placement).placement;
  return url ? `<a class="${primary ? "btn" : "btn-s"} go" href="${h(url)}" target="_blank" rel="sponsored nofollow noopener" data-shop="${h(current.s)}" data-offer-at="${h(current.at)}"${where ? ` data-placement="${where}"` : ""}>${h(label)} <span class="sr">(nové okno)</span></a>` : '<span class="hint">Přímý odkaz není k dispozici.</span>';
}
function productOfferHTML(product, placement) {
  const best = L.partnerOffer(product, null, Date.now(), catalogStaleHours);
  const all = `<a class="btn-s" href="/produkt/${h(product.s)}/#nabidky">Všechny nabídky</a>`;
  if (!best) return `<p class="muted">Bez aktuální nabídky k nákupu.</p>${all}`;
  const name = shopsCache[best.s]?.name || best.s;
  return `<div class="comparison-offer" data-primary-offer data-price-at="${h(best.at)}"><p data-offer-price><strong class="price">${L.czk(best.p)}</strong> za balení</p>
    <p class="hint" data-offer-status>Cena bez dopravy. Záznam ceny ${new Date(best.at).toLocaleString("cs-CZ", { timeZone: "Europe/Prague" })}.</p>
    <div class="row-btns">${merchantLink(best, "Do obchodu " + name, placement, true)}${all}</div></div>`;
}
function dataTools() {
  return `<section class="data-tools"><h2>Moje uložená data</h2><p class="hint">Seznamy, mazlíčci, výdaje, deník, hlídání, zkušenosti a uložené checklisty zůstávají v tomto prohlížeči. Mezi zařízeními je přenesete exportem. Soubor může obsahovat vaše osobní poznámky.</p><div class="row-btns"><button type="button" class="btn alt" id="ls-exp">Exportovat vše</button><label class="btn alt file">Importovat a spojit<input type="file" id="ls-imp" accept="application/json,.json" class="sr"></label><button type="button" class="btn danger" id="ls-clear">Smazat všechna lokální data</button></div></section>`;
}
function download(text, type, filename) {
  const url = URL.createObjectURL(new Blob([text], { type }));
  const a = Object.assign(document.createElement("a"), { href: url, download: filename });
  document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(url), 2000);
}
function bindData(root, rerender) {
  $("#ls-exp", root)?.addEventListener("click", () => {
    download(storageBlocked ? stored(L.STORE_KEY) || "{}" : L.exportData(load()), "application/json", "zviratkum-data.json");
  });
  $("#ls-imp", root)?.addEventListener("change", async (e) => {
    const f = e.target.files[0]; if (!f) return;
    try { if (f.size > L.MAX_IMPORT_BYTES) throw new Error("Soubor je příliš velký (nejvýš 2 MB)."); const dd = L.mergeData(load(), L.importData(await f.text())); if (confirm("Přidat data z exportu ke stávajícím? Původní záznamy zachováme. U stejného výrobku v seznamu zůstane vyšší počet balení. Porovnání pojme nejvýš 4 produkty.")) { if (save(dd)) { toast("Data spojena s exportem."); rerender(root); } } }
    catch (err) { toast(err.message); }
  });
  $("#ls-clear", root)?.addEventListener("click", () => { if (confirm("Smazat ze zařízení všechny seznamy, mazlíčky, výdaje, deník, hlídání, zkušenosti i checklisty? Před smazáním si můžete stáhnout export.")) { try { localStorage.removeItem(L.STORE_KEY); localStorage.removeItem("zv-cmp-daily"); memoryData = L.emptyData(); storageBlocked = false; $("#storage-warning")?.remove(); counters(memoryData); toast("Lokální data smazána."); rerender(root); } catch { toast("Prohlížeč nedovolil data smazat."); } } });
}

// ---------- pets + stock estimate + .ics
async function appPets(root) {
  const d = load();
  const all = d.pets.flatMap((p) => p.products.map((x) => x.slug));
  const P = await products(all);
  const petCard = (p) => {
    const prods = p.products.map((x, i) => {
      const pr = P[x.slug];
      const est = L.supplyEstimate({ opened: x.opened, packG: x.packG, dailyG: x.dailyG, reserveDays: x.reserveDays });
      return `<li><b>${pr ? `<a href="/produkt/${h(x.slug)}/">${h(pr.t)}</a>` : h(x.slug)}</b>
        <div class="pet-stock-fields"><div><label for="o-${p.id}-${i}">Otevřeno</label><input id="o-${p.id}-${i}" type="date" value="${h(x.opened || "")}" data-f="opened" data-p="${p.id}" data-i="${i}"></div>
        <div><label for="g-${p.id}-${i}">Balení (g)</label><input id="g-${p.id}-${i}" type="number" min="1" value="${h(x.packG ?? "")}" data-f="packG" data-p="${p.id}" data-i="${i}"></div>
        <div><label for="d-${p.id}-${i}">Denní dávka (g)</label><input id="d-${p.id}-${i}" type="number" min="0.1" step="1" value="${h(x.dailyG ?? "")}" data-f="dailyG" data-p="${p.id}" data-i="${i}"></div>
        <div><label for="r-${p.id}-${i}">Rezerva na doručení (dny)</label><input id="r-${p.id}-${i}" type="number" min="0" max="60" value="${h(x.reserveDays ?? 3)}" data-f="reserveDays" data-p="${p.id}" data-i="${i}"></div></div>
        ${est ? `<p>Při zadané spotřebě vydrží přibližně do <b>${new Date(est.runOut).toLocaleDateString("cs-CZ")}</b> (${est.days} dní). Objednat nejpozději <b>${new Date(est.orderBy).toLocaleDateString("cs-CZ")}</b>.
          <button type="button" class="btn-s" data-ics="${p.id}" data-i="${i}">Stáhnout připomínku (.ics)</button></p>` : '<p class="hint">Vyplňte datum otevření, velikost balení a denní dávku. Spočítáme, kdy přibližně dojde.</p>'}
        <div class="row-btns">${pr ? `<a class="btn-s" href="/produkt/${h(x.slug)}/#nabidky">Objednat znovu</a>` : ""}<button type="button" class="btn-s" data-rmprod="${p.id}" data-i="${i}">Odebrat produkt</button></div></li>`;
    }).join("");
    return `<section class="pet panel"><h2>${h(p.nick || (p.species ? lab("sp", p.species) : "Nový mazlíček"))}</h2>
      <div class="pet-fields"><div><label for="n-${p.id}">Jméno nebo přezdívka<span class="field-optional">Nepovinné</span></label><input id="n-${p.id}" value="${h(p.nick)}" maxlength="40" data-pf="nick" data-p="${p.id}"></div>
      <div><label for="s-${p.id}">Druh</label><select id="s-${p.id}" data-pf="species" data-p="${p.id}"><option value="">Vyberte druh</option>${L.SPECIES.map((s) => `<option value="${s}"${s === p.species ? " selected" : ""}>${lab("sp", s)}</option>`).join("")}</select></div>
      <div><label for="st-${p.id}">Fáze života</label><select id="st-${p.id}" data-pf="stage" data-p="${p.id}"><option value="">Vyberte fázi</option>${L.STAGES.map((s) => `<option value="${s}"${s === p.stage ? " selected" : ""}>${lab("ls", s)}</option>`).join("")}</select></div>
      <div><label for="w-${p.id}">Hmotnost (kg)<span class="field-optional">Nepovinné</span></label><input id="w-${p.id}" type="number" min="0.01" step="0.1" value="${h(p.weightKg ?? "")}" data-pf="weightKg" data-p="${p.id}"></div>
      <div><label for="b-${p.id}">Měsíční rozpočet (Kč)<span class="field-optional">Nepovinné</span></label><input id="b-${p.id}" type="number" min="0" step="1" value="${p.budgetH != null ? p.budgetH / 100 : ""}" data-pf="budgetH" data-p="${p.id}"></div></div>
      <h3>Používané produkty</h3><ul class="pet-prods">${prods || `<li class="pet-products-empty"><p>${d.list.length ? 'Zatím žádný produkt. Přidejte ho z nákupního seznamu pomocí pole níže.' : 'Nejdřív si uložte produkt do nákupního seznamu. Potom ho tady přiřadíte k mazlíčkovi.'}</p>${d.list.length ? '' : '<a class="text-link" href="/#druhy">Vybrat produkty</a>'}</li>`}</ul>
      ${d.list.length ? `<div class="pet-add-product"><label for="add-${p.id}">Přidat produkt z nákupního seznamu</label><select id="add-${p.id}" data-addprod="${p.id}"><option value="">Vyberte produkt</option>${d.list.map((x) => `<option value="${h(x.slug)}">${h(x.slug)}</option>`).join("")}</select></div>` : ""}
      <p class="pet-actions"><button type="button" class="btn danger" data-rmpet="${p.id}">Smazat tohoto mazlíčka</button></p></section>`;
  };
  root.innerHTML = `${d.pets.map(petCard).join("") || '<p class="empty">Zatím tu nemáte žádného mazlíčka.</p>'}
    <p><button type="button" class="btn" id="pet-add">Přidat mazlíčka</button></p>
    <p class="hint">Nechceme jméno majitele, adresu ani zdravotní údaje. Připomínku si stáhnete do kalendáře; e‑maily ani oznámení neposíláme.</p>
    ${dataTools()}`;
  // product names in the "add" selects
  const LP = await products(d.list.map((x) => x.slug));
  $$("select[data-addprod] option[value]").forEach((o) => { if (o.value && LP[o.value]) o.textContent = LP[o.value].t; });
  const upd = (fn) => { const dd = load(); fn(dd); save(dd); };
  root.onchange = (e) => {
    const t = e.target, id = t.dataset.p;
    if (!t.dataset.pf && !t.dataset.f && !t.dataset.addprod) return;
    if (t.dataset.pf) upd((dd) => { const p = dd.pets.find((x) => x.id === id); if (!p) return; const f = t.dataset.pf; p[f] = f === "budgetH" ? (t.value ? Math.round(+t.value * 100) : null) : f === "weightKg" ? (t.value ? +t.value : null) : t.value || null; if (f === "nick") p.nick = t.value; });
    if (t.dataset.f) upd((dd) => { const p = dd.pets.find((x) => x.id === id); const x = p?.products[+t.dataset.i]; if (!x) return; x[t.dataset.f] = t.dataset.f === "opened" ? t.value || null : t.value === "" ? null : +t.value; });
    if (t.dataset.addprod && t.value) upd((dd) => { const p = dd.pets.find((x) => x.id === t.dataset.addprod); const pr = LP[t.value]; if (p && !p.products.some((x) => x.slug === t.value)) p.products.push({ slug: t.value, packG: pr?.z?.unit === "g" ? pr.z.total : null, dailyG: null, opened: null, reserveDays: 3 }); });
    if (t.dataset.pf === "nick") {
      const p = load().pets.find((x) => x.id === id);
      const heading = t.closest(".pet")?.querySelector("h2");
      if (p && heading) heading.textContent = p.nick || (p.species ? lab("sp", p.species) : "Nový mazlíček");
      return;
    }
    appPets(root);
  };
  root.onclick = (e) => {
    const t = e.target;
    if (t.id === "pet-add") { if (load().pets.length >= L.DATA_LIMITS.pets) { toast("Uložit lze nejvýš 12 mazlíčků."); return; } upd((dd) => dd.pets.push({ id: newId(), nick: "", species: null, stage: null, weightKg: null, budgetH: null, products: [] })); appPets(root); }
    if (t.dataset.rmpet && confirm("Smazat tohoto mazlíčka?")) { upd((dd) => { dd.pets = dd.pets.filter((x) => x.id !== t.dataset.rmpet); dd.list = dd.list.map((x) => (x.pet === t.dataset.rmpet ? { ...x, pet: null } : x)); }); appPets(root); }
    if (t.dataset.rmprod) { upd((dd) => { const p = dd.pets.find((x) => x.id === t.dataset.rmprod); p && p.products.splice(+t.dataset.i, 1); }); appPets(root); }
    if (t.dataset.ics) {
      const p = load().pets.find((x) => x.id === t.dataset.ics), x = p?.products[+t.dataset.i]; if (!x) return;
      const est = L.supplyEstimate({ opened: x.opened, packG: x.packG, dailyG: x.dailyG, reserveDays: x.reserveDays }); if (!est) return;
      const name = P[x.slug]?.t || "krmivo";
      const ics = L.icsEvent({ date: est.orderBy, title: `Objednat: ${name}`, description: `Podle zadané spotřeby dojde kolem ${est.runOut}. https://zviratkum.cz/produkt/${x.slug}/`, uid: `${x.slug}-${est.orderBy}@zviratkum.cz` });
      const a = Object.assign(document.createElement("a"), { href: URL.createObjectURL(new Blob([ics], { type: "text/calendar" })), download: "zviratkum-pripominka.ics" });
      a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 2000);
    }
  };
  bindData(root, appPets);
}

// ---------- guide
async function appGuide(root) {
  const [allRows, M] = await Promise.all([catalogFetch("/data/guide.json").then((r) => r.json()).catch(() => []), meta()]);
  const rows = allRows.map((r) => liveRow(r, M.stale_after_hours || 72));
  if (!rows.length) { root.innerHTML = '<section class="empty empty-state"><h2>Průvodce se nepodařilo načíst</h2><p>Kategorie můžete procházet dál. Průvodce zkuste znovu za chvíli.</p><a class="btn" href="/#druhy">Vybrat podle zvířete</a></section>'; return; }
  const sp = [...new Set(rows.map((r) => r.sp).filter(Boolean))];
  const pet = load().pets.find((p) => p.species);
  root.innerHTML = `<form class="panel guide" novalidate>
    <fieldset><legend>1. Pro koho</legend>${sp.map((s) => `<label class="radio"><input type="radio" name="species" value="${s}"${pet?.species === s ? " checked" : ""}> ${lab("sp", s)}</label>`).join("")}</fieldset>
    <fieldset><legend>2. Co hledáte</legend>${["granule", "mokre-krmivo", "krmivo", "pamlsky", "stelivo"].map((c) => `<label class="radio"><input type="radio" name="kind" value="${c}"> ${lab("c", c)}</label>`).join("")}</fieldset>
    <fieldset data-guide-stage><legend>3. Fáze života</legend><label class="radio"><input type="radio" name="stage" value="" checked> Nerozhoduje</label>${L.STAGES.map((s) => `<label class="radio"><input type="radio" name="stage" value="${s}"${pet?.stage === s ? " checked" : ""}> ${lab("ls", s)}</label>`).join("")}</fieldset>
    <fieldset class="dog-size" hidden><legend>Velikost psa</legend><label class="radio"><input type="radio" name="size" value="" checked> Nerozhoduje</label>${["male", "stredni", "velke"].map((s) => `<label class="radio"><input type="radio" name="size" value="${s}"> ${lab("ds", s)}</label>`).join("")}</fieldset>
    <fieldset><legend>4. Rozpočet a typ</legend><div class="field"><label for="g-max">Nejvýš Kč za kg / l / ks (nepovinné)</label><input id="g-max" name="max" type="number" min="1" step="1"></div>
      <label class="radio"><input type="checkbox" name="complete"> Jen kompletní krmivo (ne doplňkové)</label></fieldset>
    <button class="btn" type="submit">Ukázat výběr</button></form><div id="g-out" aria-live="polite"></div>
    <p class="hint">Průvodce neposuzuje zdravotní vhodnost a nenahrazuje veterináře. Veterinární diety do výběru nezařazujeme.</p><p class="tool-return"><a href="/#druhy">Prohlédnout všechny kategorie</a></p>`;
  const form = $("form", root);
  const syncOptions = () => {
    const species = form.species.value;
    $$('input[name="kind"]', form).forEach((input) => {
      const available = rows.some((row) => row.c === input.value && (!species || row.sp === species));
      input.closest("label").hidden = !available; input.disabled = !available;
      if (!available) input.checked = false;
    });
    const litter = form.kind.value === "stelivo";
    $("[data-guide-stage]", form).hidden = litter;
    $(".dog-size", form).hidden = species !== "pes" || litter;
    form.complete.closest("label").hidden = litter;
  };
  form.addEventListener("change", syncOptions);
  syncOptions();
  form.addEventListener("submit", (e) => {
    e.preventDefault();
    const litter = form.kind.value === "stelivo";
    const ans = { species: form.species.value || null, kind: form.kind.value || null, stage: litter ? null : form.stage.value || null, size: litter ? null : form.size?.value || null,
                  maxUnitH: form.max.value ? Math.round(+form.max.value * 100) : null, complete: !litter && form.complete.checked };
    if (!ans.species || !ans.kind) {
      $("#g-out", root).innerHTML = '<p class="warn" role="alert">Vyberte druh zvířete a co hledáte.</p>';
      $(`input[name="${!ans.species ? "species" : "kind"}"]`, form)?.focus(); return;
    }
    if (form.max.value && (!(Number(form.max.value) > 0) || !Number.isFinite(Number(form.max.value)))) {
      $("#g-out", root).innerHTML = '<p class="warn" role="alert">Rozpočet vyplňte jako kladnou částku, nebo pole nechte prázdné.</p>';
      form.max.focus(); return;
    }
    const r = L.guide(allRows.map((row) => liveRow(row, M.stale_after_hours || L.STALE_HOURS_DEFAULT)), ans);
    const speciesPath = { pes: "/psi/", kocka: "/kocky/", hlodavci: "/hlodavci/", ptaci: "/ptaci/", ryby: "/akvaristika/", teraristika: "/teraristika/" }[ans.species] || "/#druhy";
    track("guide_done", { kind: ans.kind, results: r.total });
    $("#g-out", root).innerHTML = `<h2 tabindex="-1">Výběr (${r.total})</h2>${r.reasons.map((x) => `<p class="warn">${h(x)}</p>`).join("")}
      <ul class="guide-res">${r.items.map(({ row, ok, lim }) => `<li class="panel"><a href="/produkt/${h(row.s)}/"><b>${h(row.t)}</b></a> <span class="muted" data-price-at="${h(L.offerFor(row, null, Date.now(), catalogStaleHours)?.at || "")}" data-expiring-price>${sizeTxt(row.z)} · od ${L.czk(row.m)}${row.u ? ` · ${L.czk(row.u)}/${h(row.ul)}` : ""}</span>
        <p>${ok.length ? "Odpovídá: " + h(ok.join(", ")) + "." : ""} ${lim.length ? "Omezení: " + h(lim.join(", ")) + "." : ""}</p>
        <div class="row-btns"><a class="btn" href="/produkt/${h(row.s)}/#nabidky">Zobrazit nabídky</a><button type="button" class="btn-s" data-compare="${h(row.s)}">Porovnat</button></div></li>`).join("")}</ul>
      ${r.total > 12 ? '<p class="hint">Ukazujeme prvních 12. Pro užší výběr upravte rozpočet nebo fázi života.</p>' : ""}
      <p class="tool-return"><a href="${speciesPath}">${r.items.length ? "Další produkty pro vybrané zvíře" : "Prohlédnout produkty bez omezení průvodce"}</a></p>`;
    const heading = $("#g-out h2", root);
    heading?.focus({ preventScroll: true }); heading?.scrollIntoView({ block: "start", behavior: "instant" });
    counters();
  });
}

// ---------- personal tools (no account, no server writes, no external notification service)
const today = () => new Intl.DateTimeFormat("sv-SE", { timeZone: "Europe/Prague" }).format(new Date());
const newId = () => crypto.randomUUID ? crypto.randomUUID().replace(/-/g, "") : Date.now().toString(36) + Math.random().toString(36).slice(2, 10);
const dateText = (date) => L.validDate(date) ? new Date(date + "T12:00:00Z").toLocaleDateString("cs-CZ", { timeZone: "Europe/Prague" }) : "neuvedeno";
const petName = (d, id) => { const p = d.pets.find((x) => x.id === id); return p ? p.nick || lab("sp", p.species) : "Bez přiřazení"; };
function petSelect(d, selected = null, id = "tool-pet") {
  return `<label for="${h(id)}">Pro mazlíčka</label><select id="${h(id)}" name="pet"><option value="">Bez přiřazení / společné</option>${d.pets.map((p) => `<option value="${h(p.id)}"${p.id === selected ? " selected" : ""}>${h(petName(d, p.id))}</option>`).join("")}</select>`;
}
function limitReached(d, key, editing = false) {
  if (!editing && d[key].length >= L.DATA_LIMITS[key]) { toast(`Dosáhli jste limitu ${L.DATA_LIMITS[key]} záznamů. Exportujte data a odeberte nepotřebné záznamy.`); return true; }
  return false;
}
function toolError(root, message) {
  const out = $("[data-form-error]", root);
  if (out) { out.textContent = message; out.hidden = !message; if (message) out.focus(); } else toast(message);
}
function focusEditField(root, selector) {
  const field = $(selector, root); if (!field) return;
  // Editing starts from a record below the form. Bring the newly rendered
  // field into view immediately, without an animated scroll racing the input.
  field.focus({ preventScroll: true });
  field.scrollIntoView({ block: "center", inline: "nearest", behavior: "instant" });
}
function productPickerHTML(id, slug = "", title = "") {
  return `<div class="product-picker" data-picker><label for="${id}-q">Produkt z našeho katalogu</label><input id="${id}-q" type="search" data-product-search autocomplete="off" placeholder="Napište název a vyberte výsledek" value="${h(title)}"><input type="hidden" name="slug" value="${h(slug)}"><ul class="pick" data-product-pick aria-label="Výsledky hledání"></ul><p class="hint" data-picker-status>${slug ? "Vybraný produkt je připravený." : "Začněte alespoň dvěma písmeny názvu."}</p></div>`;
}
function bindProductPicker(root) {
  const box = $("[data-picker]", root); if (!box) return;
  const q = $("[data-product-search]", box), hidden = $('input[name="slug"]', box), list = $("[data-product-pick]", box), status = $("[data-picker-status]", box);
  let version = 0;
  q.oninput = async () => {
    const v = ++version; hidden.value = ""; const text = q.value.trim();
    if (text.length < 2) { list.innerHTML = ""; status.textContent = "Začněte alespoň dvěma písmeny názvu."; return; }
    const hits = matches(await searchIndex(), text).slice(0, 8);
    if (v !== version) return;
    list.innerHTML = hits.map((r) => `<li><button type="button" data-pick-slug="${h(r[0])}">${h(r[1])}</button></li>`).join("");
    status.textContent = hits.length ? "Vyberte přesnou variantu včetně velikosti balení." : "Nic jsme nenašli. Zkuste značku nebo kratší název.";
  };
  list.onclick = (e) => { const b = e.target.closest("[data-pick-slug]"); if (!b) return; hidden.value = b.dataset.pickSlug; q.value = b.textContent; list.innerHTML = ""; status.textContent = "Vybraný produkt je připravený."; };
}

async function appExpenses(root, month = today().slice(0, 7), editId = null) {
  const d = load(), editing = d.expenses.find((x) => x.id === editId), totals = L.expenseTotals(d, month);
  root.innerHTML = `<section class="panel"><h2>${editing ? "Upravit výdaj" : "Přidat skutečný výdaj"}</h2><form id="expense-form" class="tool-form">
    <div class="row3"><div><label for="expense-date">Datum</label><input id="expense-date" name="date" type="date" min="1900-01-01" max="2199-12-31" required value="${h(editing?.date || today())}"></div><div><label for="expense-amount">Částka (Kč)</label><input id="expense-amount" name="amount" inputmode="decimal" type="text" placeholder="např. 249,90" required value="${editing ? h(String(editing.amountH / 100).replace(".", ",")) : ""}"></div><div>${petSelect(d, editing?.pet, "expense-pet")}</div></div>
    <div class="row2"><div><label for="expense-category">Kategorie</label><select id="expense-category" name="category">${Object.entries(L.EXPENSE_CATEGORIES).map(([v, t]) => `<option value="${v}"${editing?.category === v ? " selected" : ""}>${t}</option>`).join("")}</select></div><div><label for="expense-title">Co jste koupili (nepovinné)</label><input id="expense-title" name="title" maxlength="120" value="${h(editing?.title || "")}"></div></div>
    <p class="warn" data-form-error role="alert" tabindex="-1" hidden></p><div class="row-btns"><button class="btn" type="submit">${editing ? "Uložit změnu" : "Uložit výdaj"}</button>${editing ? '<button class="btn alt" type="button" data-cancel-edit>Zrušit úpravu</button>' : ""}</div></form></section>
    <section><h2>Přehled za měsíc</h2><label for="expense-month">Měsíc</label> <input id="expense-month" type="month" min="1900-01" max="2199-12" value="${h(month)}">
    <dl class="calc-res"><div><dt>Celkem za ${h(month)}</dt><dd>${L.czk(totals.totalH)}</dd></div>${Object.entries(totals.byPet).map(([id, amount]) => `<div><dt>${h(petName(d, id))}</dt><dd>${L.czk(amount)}</dd></div>`).join("")}</dl>
    ${totals.rows.length ? `<h3>Podle kategorie</h3><ul class="tool-breakdown">${Object.entries(totals.byCategory).map(([key, amount]) => `<li><span>${h(L.EXPENSE_CATEGORIES[key])}</span><b>${L.czk(amount)}</b></li>`).join("")}</ul><ul class="tool-records">${totals.rows.slice().sort((a, b) => b.date.localeCompare(a.date)).map((x) => `<li><div><b>${h(x.title || L.EXPENSE_CATEGORIES[x.category])}</b><p class="hint">${dateText(x.date)} · ${h(petName(d, x.pet))} · ${h(L.EXPENSE_CATEGORIES[x.category])}</p></div><strong>${L.czk(x.amountH)}</strong><div class="row-btns"><button class="btn-s" type="button" data-exp-edit="${h(x.id)}">Upravit</button><button class="btn-s" type="button" data-exp-delete="${h(x.id)}">Smazat</button></div></li>`).join("")}</ul>` : '<p class="empty">V tomto měsíci zatím nemáte žádné výdaje.</p>'}</section>
    <p class="hint">Přehled vychází pouze z částek, které sami zadáte. Nečteme bankovní účet ani nákupy u obchodů. Společný výdaj započítáváme jednou.</p>${dataTools()}`;
  $("#expense-form", root).onsubmit = (e) => {
    e.preventDefault(); const f = new FormData(e.target), date = f.get("date"), amountH = L.parseMoney(f.get("amount"));
    if (!L.validDate(date) || !amountH) { toolError(root, "Zadejte platné datum a kladnou částku, nejvýš se dvěma desetinnými místy."); return; }
    const dd = load(); if (limitReached(dd, "expenses", !!editing)) return;
    const item = { id: editing?.id || newId(), date, amountH, pet: f.get("pet") || null, category: f.get("category"), title: f.get("title") };
    dd.expenses = editing ? dd.expenses.map((x) => x.id === editing.id ? item : x) : [...dd.expenses, item];
    if (save(dd)) { toast("Výdaj uložen."); appExpenses(root, date.slice(0, 7)); }
  };
  $("#expense-month", root).onchange = (e) => { if (/^\d{4}-\d{2}$/.test(e.target.value)) appExpenses(root, e.target.value); };
  root.onclick = (e) => {
    const t = e.target.closest("button"); if (!t) return;
    if (t.hasAttribute("data-cancel-edit")) appExpenses(root, month);
    if (t.dataset.expEdit) appExpenses(root, month, t.dataset.expEdit);
    if (t.dataset.expDelete && confirm("Smazat tento výdaj?")) { const dd = load(); dd.expenses = dd.expenses.filter((x) => x.id !== t.dataset.expDelete); if (save(dd)) appExpenses(root, month); }
  };
  bindData(root, (r) => appExpenses(r, month));
  if (editing) focusEditField(root, "#expense-amount");
}

async function appDiary(root, editId = null) {
  const d = load(), editing = d.diary.find((x) => x.id === editId), current = today();
  const entries = d.diary.slice().sort((a, b) => Number(a.done) - Number(b.done) || a.date.localeCompare(b.date));
  root.innerHTML = `<section class="panel"><h2>${editing ? "Upravit záznam" : "Přidat vlastní termín nebo poznámku"}</h2><form id="diary-form" class="tool-form"><div class="row2"><div><label for="diary-date">Datum</label><input id="diary-date" name="date" type="date" min="1900-01-01" max="2199-12-31" required value="${h(editing?.date || current)}"></div><div>${petSelect(d, editing?.pet, "diary-pet")}</div></div><label for="diary-title">Název</label><input id="diary-title" name="title" maxlength="120" required placeholder="Například návštěva salonu" value="${h(editing?.title || "")}"><label for="diary-note">Poznámka (nepovinná)</label><textarea id="diary-note" name="note" rows="3" maxlength="2000">${h(editing?.note || "")}</textarea><p class="warn" data-form-error role="alert" tabindex="-1" hidden></p><div class="row-btns"><button type="submit" class="btn">${editing ? "Uložit změnu" : "Uložit záznam"}</button>${editing ? '<button type="button" class="btn alt" data-cancel-edit>Zrušit úpravu</button>' : ""}</div></form></section>
    <h2>Moje záznamy (${d.diary.length})</h2><p class="hint">Termíny určujete vy. Nenavrhujeme léčbu ani intervaly zdravotní péče. Soubor .ics vloží událost do vašeho kalendáře; upozornění záleží na jeho nastavení. Web neposílá e-maily ani upozornění na pozadí.</p>
    <ul class="tool-records">${entries.map((x) => `<li class="diary-entry${x.done ? " is-done" : ""}"><div><b>${h(x.title)}</b><p class="hint">${dateText(x.date)} · ${h(petName(d, x.pet))} · ${x.done ? "Hotovo" : x.date < current ? "Datum již uplynulo" : x.date === current ? "Dnes" : "Naplánováno"}</p>${x.note ? `<p class="tool-note">${h(x.note)}</p>` : ""}</div><div class="row-btns"><button type="button" class="btn-s" data-diary-done="${h(x.id)}">${x.done ? "Označit jako nehotové" : "Hotovo"}</button><button type="button" class="btn-s" data-diary-ics="${h(x.id)}">Do kalendáře (.ics)</button><button type="button" class="btn-s" data-diary-edit="${h(x.id)}">Upravit</button><button type="button" class="btn-s" data-diary-delete="${h(x.id)}">Smazat</button></div></li>`).join("") || '<li class="empty">Zatím žádný záznam. Přidejte termín, který si chcete pamatovat.</li>'}</ul>${dataTools()}`;
  $("#diary-form", root).onsubmit = (e) => {
    e.preventDefault(); const f = new FormData(e.target), date = f.get("date"), title = f.get("title").trim();
    if (!L.validDate(date) || !title) { toolError(root, "Vyplňte platné datum a název."); return; }
    const dd = load(); if (limitReached(dd, "diary", !!editing)) return;
    const item = { id: editing?.id || newId(), date, title, note: f.get("note"), pet: f.get("pet") || null, done: editing?.done || false };
    dd.diary = editing ? dd.diary.map((x) => x.id === editing.id ? item : x) : [...dd.diary, item];
    if (save(dd)) { toast("Záznam uložen."); appDiary(root); }
  };
  root.onclick = (e) => {
    const t = e.target.closest("button"); if (!t) return;
    if (t.hasAttribute("data-cancel-edit")) appDiary(root);
    if (t.dataset.diaryEdit) appDiary(root, t.dataset.diaryEdit);
    if (t.dataset.diaryDone) { const dd = load(), x = dd.diary.find((x) => x.id === t.dataset.diaryDone); if (x) { x.done = !x.done; if (save(dd)) appDiary(root); } }
    if (t.dataset.diaryDelete && confirm("Smazat tento záznam?")) { const dd = load(); dd.diary = dd.diary.filter((x) => x.id !== t.dataset.diaryDelete); if (save(dd)) appDiary(root); }
    if (t.dataset.diaryIcs) { const dd = load(), x = dd.diary.find((x) => x.id === t.dataset.diaryIcs); if (x) download(L.icsEvent({ date: x.date, title: x.title, description: [x.pet ? petName(dd, x.pet) : "", x.note].filter(Boolean).join(". "), uid: `${x.id}@zviratkum.cz` }), "text/calendar;charset=utf-8", "zviratkum-termin.ics"); }
  };
  bindData(root, appDiary);
  if (editing) focusEditField(root, "#diary-title");
}

async function appWatch(root) {
  const d = load(), focus = new URLSearchParams(location.search).get("p"), [P, S, M] = await Promise.all([products(d.watch.map((x) => x.slug)), shops(), meta()]);
  const hours = M.stale_after_hours || 72;
  const cards = d.watch.map((w) => {
    const p = P[w.slug], status = L.watchStatus(w, p, Date.now(), hours);
    const statusText = { missing: "Produkt se nepodařilo načíst z aktuálního katalogu.", unavailable: "Nemáme aktuální nabídku skladem.", target: "Cílová cena je splněna.", above: "Cena je zatím vyšší než nastavený cíl.", available: "Podle posledních dat je skladem." }[status.state];
    return `<section class="panel watch-item${status.ready ? " watch-ready" : ""}" id="watch-${h(w.slug)}"><h2>${p ? `<a href="/produkt/${h(w.slug)}/">${h(p.t)}</a>` : h(w.slug)}</h2><p class="watch-status" role="status">${status.ready ? '<span class="tool-badge">Podmínka splněna</span> ' : ""}${statusText}</p>${status.offer ? `<p><b>${L.czk(status.offer.p)}</b> · ${h(S[status.offer.s]?.name || status.offer.s)} · za konkrétní balení</p><p class="hint">Zdroj nabídky aktualizován ${new Date(status.offer.at).toLocaleString("cs-CZ", { timeZone: "Europe/Prague" })}. Doprava není započtená.</p>${merchantLink(status.offer, "Do obchodu " + (S[status.offer.s]?.name || status.offer.s), "watch")}` : ""}
      <form class="watch-settings" data-watch-form="${h(w.slug)}"><label for="target-${h(w.slug)}">Cílová cena za balení v Kč (nepovinné)</label><input id="target-${h(w.slug)}" name="target" inputmode="decimal" type="text" placeholder="např. 999" value="${w.targetH ? h(String(w.targetH / 100).replace(".", ",")) : ""}"><p class="hint">Bez cílové ceny hlídáme dostupnost skladem. S cílem musí být zboží skladem i pod cílovou cenou.</p><div class="row-btns"><button type="submit" class="btn-s">Uložit podmínku</button><button type="button" class="btn-s" data-watch-remove="${h(w.slug)}">Zrušit hlídání</button></div></form></section>`;
  }).join("");
  root.innerHTML = `<p class="note">Hlídání se kontroluje při návštěvě této stránky podle posledních získaných cen. Není nepřetržité a neposílá e-maily, SMS ani oznámení na pozadí. Dostupnost ověřte v obchodě.</p><section class="panel"><h2>Přidat produkt k hlídání</h2><form id="watch-add" class="tool-form">${productPickerHTML("watch")}<p class="warn" data-form-error role="alert" tabindex="-1" hidden></p><button type="submit" class="btn">Hlídat produkt</button></form></section>${cards || '<p class="empty">Zatím nic nehlídáte. Vyberte produkt nebo na jeho stránce použijte tlačítko hlídání.</p>'}${dataTools()}`;
  bindProductPicker(root);
  $("#watch-add", root).onsubmit = (e) => {
    e.preventDefault(); const slug = new FormData(e.target).get("slug");
    if (!/^[a-z0-9-]{1,90}$/.test(slug || "")) { toolError(root, "Vyberte produkt z výsledků hledání."); return; }
    const dd = load(); if (dd.watch.some((x) => x.slug === slug)) { toast("Tento produkt už hlídáte."); return; }
    if (limitReached(dd, "watch")) return;
    dd.watch.push({ slug, targetH: null, stock: true }); if (save(dd)) appWatch(root);
  };
  $$("[data-watch-form]", root).forEach((form) => form.onsubmit = (e) => {
    e.preventDefault(); const val = new FormData(form).get("target").trim(), amount = val ? L.parseMoney(val) : null;
    if (val && !amount) { toast("Cílová cena musí být kladná částka, nejvýš se dvěma desetinnými místy."); return; }
    const dd = load(), rule = dd.watch.find((x) => x.slug === form.dataset.watchForm); if (!rule) return;
    rule.targetH = amount; rule.stock = true; if (save(dd)) { toast("Podmínka uložena."); appWatch(root); }
  });
  root.onclick = (e) => { const b = e.target.closest("[data-watch-remove]"); if (b) { const dd = load(); dd.watch = dd.watch.filter((x) => x.slug !== b.dataset.watchRemove); if (save(dd)) appWatch(root); } };
  bindData(root, appWatch);
  if (focus && /^[a-z0-9-]{1,90}$/.test(focus)) $("#target-" + CSS.escape(focus), root)?.focus();
}

async function appNotes(root, editId = null) {
  const d = load(), editing = d.notes.find((x) => x.id === editId);
  const query = new URLSearchParams(location.search).get("p"), chosen = editing?.slug || (/^[a-z0-9-]{1,90}$/.test(query || "") ? query : "");
  const P = await products([...d.notes.map((x) => x.slug), ...(chosen ? [chosen] : [])]);
  root.innerHTML = `<p class="note">Toto jsou vaše soukromé poznámky. Nezveřejňujeme je jako zákaznické recenze, nepočítáme z nich veřejné hodnocení a neposíláme je obchodům.</p><section class="panel"><h2>${editing ? "Upravit zkušenost" : "Zapsat vlastní zkušenost"}</h2><form id="note-form" class="tool-form">${productPickerHTML("note", chosen, P[chosen]?.t || chosen)}<div class="row2"><div><label for="note-date">Datum záznamu</label><input id="note-date" name="date" type="date" min="1900-01-01" max="2199-12-31" required value="${h(editing?.date || today())}"></div><div>${petSelect(d, editing?.pet, "note-pet")}</div></div><label for="note-text">Co se vám osvědčilo a co ne?</label><textarea id="note-text" name="text" required maxlength="2000" rows="4" placeholder="Například velikost sedí, potah se dobře pere.">${h(editing?.text || "")}</textarea><label for="note-again">Koupili byste znovu?</label><select id="note-again" name="again">${[["nevim", "Zatím nevím"], ["ano", "Ano"], ["ne", "Ne"]].map(([v, t]) => `<option value="${v}"${editing?.again === v ? " selected" : ""}>${t}</option>`).join("")}</select><p class="hint">Zapisujete vlastní pozorování. Poznámka neposuzuje zdravotní vhodnost výrobku pro jiné zvíře.</p><p class="warn" data-form-error role="alert" tabindex="-1" hidden></p><div class="row-btns"><button class="btn" type="submit">${editing ? "Uložit změnu" : "Uložit zkušenost"}</button>${editing ? '<button type="button" class="btn alt" data-cancel-edit>Zrušit úpravu</button>' : ""}</div></form></section>
    <h2>Moje zkušenosti (${d.notes.length})</h2><ul class="tool-records">${d.notes.slice().sort((a, b) => b.date.localeCompare(a.date)).map((n) => `<li><div><b><a href="/produkt/${h(n.slug)}/">${h(P[n.slug]?.t || n.slug)}</a></b><p class="hint">${dateText(n.date)} · ${h(petName(d, n.pet))} · Koupit znovu: ${{ ano: "ano", ne: "ne", nevim: "zatím nevím" }[n.again]}</p><p class="tool-note">${h(n.text)}</p></div><div class="row-btns"><button type="button" class="btn-s" data-note-edit="${h(n.id)}">Upravit</button><button type="button" class="btn-s" data-note-delete="${h(n.id)}">Smazat</button></div></li>`).join("") || '<li class="empty">Zatím žádné zkušenosti. Zapište si postřeh, ke kterému se chcete při dalším nákupu vrátit.</li>'}</ul>${dataTools()}`;
  bindProductPicker(root);
  $("#note-form", root).onsubmit = (e) => {
    e.preventDefault(); const f = new FormData(e.target), slug = f.get("slug"), date = f.get("date"), text = f.get("text").trim();
    if (!/^[a-z0-9-]{1,90}$/.test(slug || "") || !L.validDate(date) || !text) { toolError(root, "Vyberte produkt z hledání, datum a napište zkušenost."); return; }
    const dd = load(); if (limitReached(dd, "notes", !!editing)) return;
    const item = { id: editing?.id || newId(), slug, date, text, pet: f.get("pet") || null, again: f.get("again") };
    dd.notes = editing ? dd.notes.map((n) => n.id === editing.id ? item : n) : [...dd.notes, item];
    if (save(dd)) { toast("Zkušenost uložena jen u vás."); appNotes(root); }
  };
  root.onclick = (e) => {
    const t = e.target.closest("button"); if (!t) return;
    if (t.hasAttribute("data-cancel-edit")) appNotes(root);
    if (t.dataset.noteEdit) appNotes(root, t.dataset.noteEdit);
    if (t.dataset.noteDelete && confirm("Smazat tuto zkušenost?")) { const dd = load(); dd.notes = dd.notes.filter((n) => n.id !== t.dataset.noteDelete); if (save(dd)) appNotes(root); }
  };
  bindData(root, appNotes);
  if (editing) focusEditField(root, "#note-text");
}

async function appScan(root) {
  root.innerHTML = `<section class="panel"><form id="scan-form" class="tool-form"><label for="scan-code">EAN / čárový kód z obalu</label><input id="scan-code" name="code" type="text" inputmode="numeric" autocomplete="off" maxlength="24" placeholder="8, 12, 13 nebo 14 číslic" required><button type="submit" class="btn">Najít přesnou variantu</button></form><p class="hint">Kód hledáme pouze v našem katalogu. Stejná značka s jiným balením nemusí mít stejný EAN.</p></section>
    <section class="panel"><h2>Naskenovat kamerou</h2><p>Kamera se zapne až po stisknutí tlačítka a vašem povolení. Obraz zpracovává prohlížeč na zařízení, nikam jej neodesíláme. V některých prohlížečích skenování není podporované, kód můžete vždy opsat.</p><div class="row-btns"><button type="button" class="btn alt" id="scan-start">Zapnout kameru</button><button type="button" class="btn alt" id="scan-stop" hidden>Zastavit kameru</button></div><video id="scan-video" playsinline muted hidden aria-label="Náhled kamery pro skenování čárového kódu"></video><p id="scan-status" role="status" aria-live="polite"></p></section><div id="scan-results" aria-live="polite"></div>`;
  const code = $("#scan-code", root), out = $("#scan-results", root), status = $("#scan-status", root), video = $("#scan-video", root), start = $("#scan-start", root), stopButton = $("#scan-stop", root);
  let stream = null, timer = null, generation = 0, indexP = null, lookupGeneration = 0;
  const stop = () => { generation++; clearTimeout(timer); timer = null; stream?.getTracks().forEach((t) => t.stop()); stream = null; video.pause(); video.srcObject = null; video.hidden = true; start.disabled = false; stopButton.hidden = true; };
  const lookup = async (value) => {
    const gtin = L.normalizeGtin(value), current = ++lookupGeneration;
    if (!gtin) { out.innerHTML = '<p class="warn">Kód má neplatnou délku nebo kontrolní číslici. Opište číslice pod čárovým kódem.</p>'; return; }
    out.innerHTML = '<p>Hledáme přesnou variantu v katalogu…</p>';
    try {
      indexP ||= catalogFetch("/data/ean.json").then((r) => { if (!r.ok) throw new Error("index"); return r.json(); });
      const idx = await indexP, value = idx[gtin], slugs = (Array.isArray(value) ? value : typeof value === "string" ? [value] : []).filter((s) => typeof s === "string" && /^[a-z0-9-]{1,90}$/.test(s)).slice(0, 20);
      const [P, M] = await Promise.all([products(slugs), meta()]); if (current !== lookupGeneration) return;
      const found = slugs.map((s) => P[s]).filter(Boolean).map((p) => liveRow(p, M.stale_after_hours || 72));
      out.innerHTML = found.length ? `<h2>Nalezené varianty (${found.length})</h2><ul class="grid">${found.map(cardHTML).join("")}</ul>` : '<section class="empty empty-state"><h2>Tento kód v katalogu nemáme</h2><p>Výrobek můžete hledat podle názvu nebo vybrat kategorii svého zvířete.</p><div class="row-btns"><a class="btn" href="/hledat/">Hledat podle názvu</a><a class="btn alt" href="/#druhy">Vybrat podle zvířete</a></div></section>';
      counters();
    } catch { indexP = null; if (current === lookupGeneration) out.innerHTML = '<p class="warn">Číselník se nepodařilo načíst. Zkuste to znovu nebo hledejte podle názvu produktu.</p>'; }
  };
  $("#scan-form", root).onsubmit = (e) => { e.preventDefault(); stop(); status.textContent = ""; lookup(code.value); };
  stopButton.onclick = () => { stop(); status.textContent = "Kamera je vypnutá."; };
  start.onclick = async () => {
    if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia || !window.BarcodeDetector) { status.textContent = "Tento prohlížeč skenování nepodporuje. Kód opište do pole nahoře."; code.focus(); return; }
    stop(); const token = generation; start.disabled = true; stopButton.hidden = false; status.textContent = "Čekáme na povolení kamery…";
    try {
      const supported = await BarcodeDetector.getSupportedFormats(), formats = ["ean_13", "ean_8", "upc_a"].filter((f) => supported.includes(f));
      if (!formats.length) throw new Error("unsupported");
      const detector = new BarcodeDetector({ formats });
      const acquired = await navigator.mediaDevices.getUserMedia({ audio: false, video: { facingMode: { ideal: "environment" } } });
      if (token !== generation) { acquired.getTracks().forEach((t) => t.stop()); return; }
      stream = acquired; video.srcObject = stream; video.hidden = false; await video.play();
      if (token !== generation) return;
      status.textContent = "Namiřte kameru na čárový kód. Po 30 sekundách se kamera sama vypne.";
      const deadline = Date.now() + 30000;
      const detect = async () => {
        if (token !== generation) return;
        if (Date.now() > deadline) { stop(); status.textContent = "Kód se nepodařilo přečíst. Zkuste lepší světlo nebo ho opište."; return; }
        try {
          const codes = await detector.detect(video); if (token !== generation) return;
          const found = codes.find((x) => L.normalizeGtin(x.rawValue));
          if (found) { code.value = found.rawValue; stop(); status.textContent = "Kód přečten, kamera je vypnutá."; lookup(code.value); return; }
        } catch { /* Frame not ready. Retry locally until deadline. */ }
        timer = setTimeout(detect, 350);
      };
      detect();
    } catch (error) {
      if (token !== generation) return;
      stop(); status.textContent = error.name === "NotAllowedError" ? "Kamera nebyla povolena. Kód můžete opsat ručně." : "Kameru se nepodařilo spustit. Zkuste kód opsat ručně.";
    }
  };
  window.addEventListener("pagehide", stop, { once: true });
  document.addEventListener("visibilitychange", () => { if (document.hidden) { stop(); status.textContent = "Kamera byla při opuštění stránky vypnuta."; } });
}

function initChecklists() {
  $$("[data-checklist]").forEach((box) => {
    const key = box.dataset.checklist, opt = $("[data-checklist-persist]", box), status = $("[data-checklist-status]", box), boxes = $$("[data-checklist-item]", box), notes = $$("[data-checklist-note]", box);
    if (!/^[a-z0-9-]{1,90}$/.test(key || "") || !opt) return;
    const saved = load().checklists.find((x) => x.key === key); opt.checked = !!saved;
    boxes.forEach((b) => b.checked = !!saved?.items.includes(b.dataset.checklistItem));
    notes.forEach((n) => n.value = saved?.notes?.[n.dataset.checklistNote] || "");
    const updateStatus = () => { if (status) status.textContent = `${boxes.filter((b) => b.checked).length} z ${boxes.length} položek zaškrtnuto. ${opt.checked ? "Stav ukládáme na tomto zařízení." : "Stav se po obnovení stránky neuchová."}`; };
    box.addEventListener("change", (e) => {
      if (e.target !== opt && !e.target.hasAttribute("data-checklist-item") && !e.target.hasAttribute("data-checklist-note")) return;
      const d = load(); d.checklists = d.checklists.filter((x) => x.key !== key);
      if (opt.checked) d.checklists.push({ key, items: boxes.filter((b) => b.checked).map((b) => b.dataset.checklistItem), notes: Object.fromEntries(notes.map((n) => [n.dataset.checklistNote, n.value])) });
      save(d); updateStatus();
    });
    $("[data-checklist-clear]", box)?.addEventListener("click", () => { opt.checked = false; boxes.forEach((b) => b.checked = false); notes.forEach((n) => n.value = ""); const d = load(); d.checklists = d.checklists.filter((x) => x.key !== key); save(d); updateStatus(); });
    updateStatus();
  });
}

let freshnessMeta = null, refreshPurchaseDock = null;
function initPurchaseDock() {
  const dock = $("[data-purchase-dock]"), panel = $(".purchase-panel[data-primary-offer]"), footer = $("footer");
  if (!dock || !panel || !window.IntersectionObserver) return;
  const mobile = matchMedia("(max-width: 640px)");
  const update = () => {
    const panelAbove = panel.getBoundingClientRect().bottom <= 0;
    const footerNear = footer && footer.getBoundingClientRect().top <= window.innerHeight + 104;
    const editing = document.activeElement?.matches("input, select, textarea, [contenteditable=true]");
    const current = dock.dataset.expired !== "1" && !L.isStale({ at: dock.dataset.priceAt }, Date.now(), catalogStaleHours);
    const visible = mobile.matches && panelAbove && !footerNear && !$(".consent") && !editing && current;
    dock.hidden = !visible;
    document.body.classList.toggle("has-purchase-dock", visible);
    if (visible) document.body.style.setProperty("--purchase-dock-height", dock.offsetHeight + "px");
  };
  refreshPurchaseDock = update;
  const observer = new IntersectionObserver(update, { rootMargin: "0px 0px 104px 0px" });
  observer.observe(panel); if (footer) observer.observe(footer);
  // Consent is created/removed at body level; observing that level avoids
  // coupling the purchase UI to an analytics provider or personal form data.
  new MutationObserver(update).observe(document.body, { childList: true });
  if (window.ResizeObserver) new ResizeObserver(update).observe(dock);
  mobile.addEventListener("change", update);
  window.addEventListener("resize", update);
  document.addEventListener("focusin", update);
  document.addEventListener("focusout", () => queueMicrotask(update));
  update();
}
function applyPriceFreshness(M) {
  const hours = M.stale_after_hours || 72, now = Date.now();
  const built = document.querySelector('meta[name="zv-built"]')?.content || M.built;
  const oldBuild = !!built && L.isStale({ at: built }, now, hours);
  let expired = 0;
  const targets = new Set([...$$("[data-price-at], [data-offer-at]"), ...(oldBuild ? $$(".card, .offers tbody tr, [data-calc], .p-main") : [])]);
  for (const node of targets) {
    const at = node.dataset.offerAt || node.dataset.priceAt || built;
    if (!at || !L.isStale({ at }, now, hours)) continue;
    expired++;
    if (node.dataset.expired === "1") continue;
    node.dataset.expired = "1"; node.classList.add("price-expired");
    if (node.matches("[data-primary-offer]")) {
      $$("a.go", node).forEach((link) => { link.hidden = true; link.removeAttribute("href"); link.setAttribute("aria-disabled", "true"); });
      $$("[data-offer-price]", node).forEach((price) => (price.hidden = true));
      const label = $(".purchase-label", node); if (label) label.textContent = "Dřívější nabídka";
      const status = $("[data-offer-status]", node); if (status) status.textContent = "Nabídka potřebuje nové ověření. Prohlédněte si všechny nabídky a aktuální cenu ověřte v obchodě.";
      if (node.matches("[data-purchase-dock]")) node.hidden = true;
    }
    if (node.matches("a.go[data-offer-at]")) {
      node.hidden = true; node.removeAttribute("href"); node.setAttribute("aria-disabled", "true");
      if (!node.closest("[data-primary-offer]")) node.insertAdjacentHTML("afterend", '<span class="hint">Nabídka potřebuje nové ověření. Otevřete detail produktu.</span>');
    }
    if (node.matches("[data-expiring-price]")) node.textContent = "Údaj potřebuje nové ověření";
    if (node.matches(".offers tbody tr")) {
      node.classList.add("stale");
      const status = $('[data-l="Dostupnost"]', node); if (status) status.textContent = "Starší údaje, ověřte v obchodě";
    }
    if (node.matches(".card")) {
      const price = $(".price", node); if (price && !price.classList.contains("muted")) price.textContent = "Dříve " + price.textContent;
      const count = $(".shops", node); if (count) count.textContent = "Aktuální cenu a dostupnost ověřte";
    }
    if (node.matches("[data-calc]")) {
      node.dataset.price = "0";
      const input = $("input", node); if (input) input.disabled = true;
      const hint = $(".hint", node); if (hint) hint.textContent = "Uložená cena už není aktuální. Náklady můžete spočítat z ceny, kterou sami ověříte v obchodě.";
      const output = $(".calc-out", node); if (output) output.innerHTML = '<p><a href="/kalkulacka-krmeni/">Spočítat z vlastní ceny</a></p>';
    }
  }
  if ((expired || oldBuild) && ($(".price, .offers, .big-price, [data-app=guide]")) && !$("#price-freshness-warning")) {
    const warning = document.createElement("p"); warning.id = "price-freshness-warning"; warning.className = "warn"; warning.setAttribute("role", "status");
    warning.textContent = "Některé zobrazené nabídky jsou starší než " + hours + " hodin. U takto označených výrobků jde o cenu při poslední aktualizaci. Před nákupem ověřte cenu a dostupnost přímo v obchodě.";
    const main = $("main"); if (main) main.prepend(warning);
  }
  // JSON-LD belongs to the HTML snapshot, not to the separately cached catalogue metadata.
  // Never leave an empty Product when all prices expire, and preserve the separate breadcrumbs.
  const offerRows = $$(".offers tbody tr[data-price-h]");
  if (offerRows.some(row => row.dataset.expired === "1")) {
    const rows = offerRows.map(row => ({ p: Number(row.dataset.priceH), at: row.dataset.offerAt,
      st: row.dataset.expired === "1" }));
    for (const script of $$('script[type="application/ld+json"]')) {
      try {
        const original = JSON.parse(script.textContent);
        const updated = L.currentProductSchema(original, rows, now, hours);
        if (!updated) script.remove();
        else if (updated !== original) script.textContent = JSON.stringify(updated).replaceAll("<", "\\u003c");
      } catch { /* Leave unrelated structured data alone. */ }
    }
  }
  refreshPurchaseDock?.();
}
async function initPriceFreshness() {
  if (!$(".price, .offers, .big-price, [data-price-at], [data-app]")) return;
  freshnessMeta = await meta(); applyPriceFreshness(freshnessMeta);
  initPurchaseDock();
  document.addEventListener("visibilitychange", () => { if (!document.hidden) applyPriceFreshness(freshnessMeta); });
  setInterval(() => { if (!document.hidden) applyPriceFreshness(freshnessMeta); }, 60000);
}

// ---------- boot
// a shop image that fails (moved, blocked) becomes a neutral placeholder instead of a broken icon
document.addEventListener("error", (e) => {
  const i = e.target;
  if (i.tagName === "IMG" && /\bpimg/.test(i.className)) { const d = document.createElement("div"); d.className = i.className + " noimg"; d.setAttribute("aria-hidden", "true"); i.replaceWith(d); }
}, true);
counters();
initNavigation();
initShopStrip();
initHeaderSearch();
initCalcWidget();
initFilters();
consentBar(false);
initChecklists();
initPriceFreshness();
window.addEventListener("storage", (e) => { if (e.key === L.STORE_KEY) { memoryData = null; counters(); } });
const app = $("#app");
if (app) {
  const handler = { calc: appCalc, compare: appCompare, list: appList, pets: appPets, guide: appGuide, search: appSearch, expenses: appExpenses, diary: appDiary, watch: appWatch, scan: appScan, notes: appNotes }[app.dataset.app];
  if (handler) handler(app).catch(() => { app.innerHTML = '<p class="warn">Nástroj se nepodařilo načíst. Vaše uložená data zůstala zachována. Obnovte stránku nebo to zkuste později.</p>'; });
}
