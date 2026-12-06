// Zvířátkům UI. Everything personal (list, compare, pets) stays in localStorage on this device.
import * as L from "./lib.js";

const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const h = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
document.documentElement.classList.add("js");

// ---------- storage
function load() {
  try { return L.sanitizeData(JSON.parse(localStorage.getItem(L.STORE_KEY) || "null")); } catch { return L.emptyData(); }
}
function save(d) {
  try { localStorage.setItem(L.STORE_KEY, JSON.stringify(L.sanitizeData(d))); } catch { toast("Prohlížeč nedovolil uložit data (soukromý režim?)."); }
  counters(d);
}
function counters(d = load()) {
  $$('[data-count="compare"]').forEach((e) => (e.textContent = d.compare.length));
  $$('[data-count="list"]').forEach((e) => (e.textContent = d.list.length));
  $$("[data-compare]").forEach((b) => b.setAttribute("aria-pressed", d.compare.includes(b.dataset.compare)));
  $$("[data-list]").forEach((b) => { const on = d.list.some((x) => x.slug === b.dataset.list); b.setAttribute("aria-pressed", on); if (on) b.textContent = "V seznamu ✓"; });
}
let toastEl;
function toast(msg) {
  if (!toastEl) { toastEl = document.createElement("div"); toastEl.className = "toast"; toastEl.setAttribute("role", "status"); toastEl.setAttribute("aria-live", "polite"); document.body.append(toastEl); }
  toastEl.textContent = msg; toastEl.classList.add("on"); clearTimeout(toastEl.t); toastEl.t = setTimeout(() => toastEl.classList.remove("on"), 3200);
}

// ---------- measurement (only after consent; never profile data)
const GA = document.querySelector('meta[name="zv-ga"]')?.content || "";
function track(name, params = {}) { if (window.gtag) window.gtag("event", name, params); else if (window.dataLayer && GA.startsWith("GTM-")) window.dataLayer.push({ event: name, ...params }); }
function startGA() {
  if (!GA || window.__zvGA) return; window.__zvGA = 1;
  window.dataLayer = window.dataLayer || [];
  window.gtag = function () { window.dataLayer.push(arguments); };
  window.gtag("consent", "default", { ad_storage: "denied", ad_user_data: "denied", ad_personalization: "denied", analytics_storage: "denied" });
  if (localStorage.getItem("zv-consent") === "yes") window.gtag("consent", "update", { analytics_storage: "granted" });
  const s = document.createElement("script"); s.async = true;
  s.src = GA.startsWith("GTM-") ? `https://www.googletagmanager.com/gtm.js?id=${encodeURIComponent(GA)}` : `https://www.googletagmanager.com/gtag/js?id=${encodeURIComponent(GA)}`;
  document.head.append(s);
  if (!GA.startsWith("GTM-")) { window.gtag("js", new Date()); window.gtag("config", GA, { anonymize_ip: true }); }
  else window.dataLayer.push({ "gtm.start": Date.now(), event: "gtm.js" });
}
function consentBar(force) {
  if (!GA) return;
  const c = localStorage.getItem("zv-consent");
  if (c && !force) { startGA(); return; }
  const bar = document.createElement("div"); bar.className = "consent"; bar.setAttribute("role", "dialog"); bar.setAttribute("aria-label", "Souhlas s měřením");
  bar.innerHTML = '<p>Smíme měřit návštěvnost (Google Analytics)? Údaje z vašeho seznamu ani o mazlíčcích neposíláme.</p><div><button class="btn" data-c="yes">Povolit</button> <button class="btn alt" data-c="no">Odmítnout</button></div>';
  bar.addEventListener("click", (e) => { const v = e.target.dataset.c; if (!v) return; localStorage.setItem("zv-consent", v); bar.remove(); startGA(); if (v === "yes" && window.gtag) window.gtag("consent", "update", { analytics_storage: "granted" }); });
  document.body.append(bar); bar.querySelector("button").focus();
}

// ---------- product data (sharded JSON, loaded on demand)
const shardCache = {};
async function shardOf(slug) {
  const buf = await crypto.subtle.digest("SHA-1", new TextEncoder().encode(slug));
  const last = new Uint8Array(buf).at(-1) & 15;
  return "0" + last.toString(16);
}
async function products(slugs) {
  const out = {};
  const need = {};
  for (const s of slugs) (need[await shardOf(s)] ||= []).push(s);
  await Promise.all(Object.keys(need).map(async (k) => {
    if (!shardCache[k]) shardCache[k] = fetch(`/data/p/${k}.json`).then((r) => (r.ok ? r.json() : {})).catch(() => ({}));
    const rows = await shardCache[k];
    for (const s of need[k]) if (rows[s]) out[s] = rows[s];
  }));
  return out;
}
let shopsP, metaP;
const shops = () => (shopsP ||= fetch("/data/shops.json").then((r) => r.json()).catch(() => ({})));
const meta = () => (metaP ||= fetch("/data/meta.json").then((r) => r.json()).catch(() => ({ stale_after_hours: 72 })));
const sizeTxt = (z) => {
  if (!z) return "neuvedeno";
  const f = (x, u) => (u === "g" && x >= 1000 ? `${String(+(x / 1000).toFixed(3)).replace(".", ",")} kg` : u === "ml" && x >= 1000 ? `${String(+(x / 1000).toFixed(3)).replace(".", ",")} l` : `${String(x).replace(".", ",")} ${u}`);
  return (z.count > 1 ? `${z.count} × ${f(z.each, z.unit)} = ` : "") + f(z.total, z.unit) + (z.alt ? ` / ${f(z.alt.total, z.alt.unit)}` : "");
};
const LABEL = {
  sp: { pes: "Psi", kocka: "Kočky", hlodavci: "Hlodavci a králíci", ptaci: "Ptáci", ryby: "Akvaristika", teraristika: "Teraristika" },
  c: { granule: "Granule", "mokre-krmivo": "Konzervy a kapsičky", krmivo: "Krmiva", pamlsky: "Pamlsky", stelivo: "Steliva", misky: "Misky a fontány", pelisky: "Pelíšky a škrabadla", hracky: "Hračky", venceni: "Obojky a postroje", pece: "Péče" },
  ft: { kompletni: "Kompletní krmivo", doplnkove: "Doplňkové krmivo", pamlsek: "Pamlsek" },
  ls: { mlady: "Mládě", dospely: "Dospělý", senior: "Senior" },
  ds: { male: "Malá plemena", stredni: "Střední plemena", velke: "Velká plemena" },
};
const lab = (k, v) => (v ? LABEL[k][v] || v : "neuvedeno");
const fresh = (p) => p.o.filter((o) => o.e);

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
  if (l) { save(L.addToList(load(), l.dataset.list, 1)); toast("Přidáno do nákupního seznamu."); track("list_saved", { items: load().list.length }); return; }
  const go = e.target.closest("a.go");
  if (go) track("click_shop", { shop: go.dataset.shop || "" });
  if (e.target.id === "consent-open") consentBar(true);
});

// ---------- calculator widget (product page) + standalone calculator
function calcOut(priceH, packG, dailyG) {
  const r = L.feedingCost(priceH, packG, dailyG);
  if (!r) return '<p class="muted">Zadejte denní dávku v gramech (víc než 0).</p>';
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
      <label for="cf-q">Najít krmivo v našem srovnání (nepovinné)</label><input id="cf-q" type="search" autocomplete="off" placeholder="např. Brit Care 3 kg">
      <ul class="pick" id="cf-pick" role="listbox"></ul>
      <div class="row2"><div><label for="cf-p">Cena balení (Kč)</label><input id="cf-p" type="number" inputmode="decimal" min="0.01" step="0.01" required></div>
      <div><label for="cf-w">Hmotnost balení (g)</label><input id="cf-w" type="number" inputmode="decimal" min="1" step="1" required></div></div>
    </fieldset>
    <label for="cf-d">Denní dávka (g)</label><input id="cf-d" type="number" inputmode="decimal" min="0.1" step="1" required>
    <p class="hint">Dávku vezměte z obalu nebo z toho, kolik zvíře skutečně sní. Za vás ji nedopočítáváme.</p></form>
    <output id="cf-out" aria-live="polite"></output></div>`;
  const p = $("#cf-p", root), w = $("#cf-w", root), d = $("#cf-d", root), out = $("#cf-out", root);
  let used = false;
  const upd = () => { const ph = Math.round(parseFloat(p.value.replace(",", ".")) * 100); out.innerHTML = calcOut(ph, w.value.replace(",", "."), d.value.replace(",", ".")); if (!used && L.feedingCost(ph, w.value, d.value)) { used = true; track("calc_used", { where: "calculator" }); } };
  [p, w, d].forEach((x) => x.addEventListener("input", upd));
  const idx = await searchIndex();
  const q = $("#cf-q", root), pick = $("#cf-pick", root);
  q.addEventListener("input", () => {
    const t = norm(q.value); if (t.length < 2) { pick.innerHTML = ""; return; }
    const hits = idx.filter((r) => norm(r[1]).includes(t)).slice(0, 8);
    pick.innerHTML = hits.map((r) => `<li><button type="button" data-s="${h(r[0])}">${h(r[1])} ${r[2] ? "· " + L.czk(r[2]) : ""}</button></li>`).join("");
  });
  pick.addEventListener("click", async (e) => {
    const b = e.target.closest("button[data-s]"); if (!b) return;
    const pr = (await products([b.dataset.s]))[b.dataset.s]; if (!pr) return;
    if (pr.m) p.value = (pr.m / 100).toFixed(2);
    if (pr.z && pr.z.unit === "g") w.value = pr.z.total; else { w.value = ""; toast("U tohoto produktu neznáme hmotnost balení v gramech, doplňte ji."); }
    q.value = pr.t; pick.innerHTML = ""; d.focus(); upd();
  });
  const pre = new URLSearchParams(location.search).get("p");
  if (pre && /^[a-z0-9-]+$/.test(pre)) { const pr = (await products([pre]))[pre]; if (pr) { q.value = pr.t; if (pr.m) p.value = (pr.m / 100).toFixed(2); if (pr.z?.unit === "g") w.value = pr.z.total; } }
}

// ---------- search
let idxP;
const searchIndex = () => (idxP ||= fetch("/data/search.json").then((r) => r.json()).catch(() => []));
const norm = (s) => String(s).toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/\s+/g, " ").trim();
function matches(idx, q) { const ws = norm(q).split(" ").filter(Boolean); return idx.filter((r) => { const t = norm(r[1]); return ws.every((w) => t.includes(w)); }); }
function initHeaderSearch() {
  const q = $("#q"), box = $("#sugg"); if (!q) return;
  q.addEventListener("input", async () => {
    if (q.value.trim().length < 2) { box.hidden = true; q.setAttribute("aria-expanded", "false"); return; }
    const hits = matches(await searchIndex(), q.value).slice(0, 8);
    box.innerHTML = hits.map((r) => `<li role="option"><a href="/produkt/${h(r[0])}/">${h(r[1])}${r[2] ? ` <b>${L.czk(r[2])}</b>` : ""}</a></li>`).join("");
    box.hidden = !hits.length; q.setAttribute("aria-expanded", String(!!hits.length));
  });
  q.addEventListener("keydown", (e) => { if (e.key === "ArrowDown" && !box.hidden) { e.preventDefault(); box.querySelector("a")?.focus(); } if (e.key === "Escape") box.hidden = true; });
  box.addEventListener("keydown", (e) => { const a = $$("a", box), i = a.indexOf(document.activeElement); if (e.key === "ArrowDown") { e.preventDefault(); a[Math.min(i + 1, a.length - 1)]?.focus(); } if (e.key === "ArrowUp") { e.preventDefault(); (i <= 0 ? q : a[i - 1]).focus(); } if (e.key === "Escape") { box.hidden = true; q.focus(); } });
}
async function appSearch(root) {
  const q = new URLSearchParams(location.search).get("q") || "";
  $("#q") && ($("#q").value = q);
  const hits = q.trim().length >= 2 ? matches(await searchIndex(), q) : [];
  root.innerHTML = q ? `<p>${hits.length ? `Nalezeno ${hits.length} produktů pro „${h(q)}“.` : `Pro „${h(q)}“ jsme nic nenašli. Zkuste kratší slovo nebo jen značku.`}</p>
    <ul class="grid">${hits.slice(0, 60).map((r) => `<li class="card"><a class="card-a" href="/produkt/${h(r[0])}/">${r[3] ? `<img class="pimg" src="${h(r[3])}" alt="" width="240" height="240" loading="lazy" referrerpolicy="no-referrer">` : '<div class="pimg noimg"></div>'}<span class="ttl">${h(r[1])}</span></a><span class="meta"><span class="price">${r[2] ? "od " + L.czk(r[2]) : "bez aktuální nabídky"}</span></span></li>`).join("")}</ul>`
    : "<p>Napište do pole nahoře, co hledáte.</p>";
}

// ---------- listing filters (hash state = no new indexable URLs)
async function initFilters() {
  const box = $(".filters[data-list-key]"); if (!box) return;
  const rows = await fetch(`/data/l/${box.dataset.listKey}.json`).then((r) => r.json()).catch(() => null);
  if (!rows) return;
  const brands = [...new Set(rows.map((r) => r.b).filter(Boolean))].sort((a, b) => a.localeCompare(b, "cs"));
  const stages = [...new Set(rows.map((r) => r.ls).filter(Boolean))];
  const pets = load().pets.filter((p) => p.species);
  box.innerHTML = `<form class="fl" aria-label="Filtry">
    <div><label for="f-b">Značka</label><select id="f-b"><option value="">Všechny</option>${brands.map((b) => `<option>${h(b)}</option>`).join("")}</select></div>
    ${stages.length ? `<div><label for="f-l">Fáze života</label><select id="f-l"><option value="">Všechny</option>${stages.map((s) => `<option value="${s}">${lab("ls", s)}</option>`).join("")}</select></div>` : ""}
    <div><label for="f-s">Řazení</label><select id="f-s"><option value="">Doporučené (obchody, cena za jednotku)</option><option value="u">Cena za kg / l / ks</option><option value="p">Cena</option></select></div>
    <div class="chk"><input id="f-f" type="checkbox"><label for="f-f">Jen s aktuální nabídkou</label></div>
    ${pets.length ? `<div><label for="f-pet">Podle mazlíčka</label><select id="f-pet"><option value="">–</option>${pets.map((p) => `<option value="${h(p.id)}">${h(p.nick || lab("sp", p.species))}</option>`).join("")}</select></div>` : ""}
    <p class="fl-n" aria-live="polite"></p></form>`;
  const grid = $("#grid"), pager = $(".pager"), html0 = grid.innerHTML;
  const st = Object.fromEntries(new URLSearchParams(location.hash.slice(1)));
  const el = { b: $("#f-b", box), l: $("#f-l", box), s: $("#f-s", box), f: $("#f-f", box), pet: $("#f-pet", box) };
  if (st.b && el.b) el.b.value = st.b; if (st.l && el.l) el.l.value = st.l; if (st.s) el.s.value = st.s; if (st.f) el.f.checked = true;
  const apply = () => {
    const pet = el.pet && pets.find((p) => p.id === el.pet.value);
    if (pet && el.l && pet.stage) el.l.value = pet.stage;
    const f = { b: el.b.value, l: el.l?.value || "", s: el.s.value, f: el.f.checked ? "1" : "" };
    const active = Object.values(f).some(Boolean);
    history.replaceState(null, "", active ? "#" + new URLSearchParams(Object.entries(f).filter(([, v]) => v)) : location.pathname + location.search);
    if (!active) { grid.innerHTML = html0; pager && (pager.hidden = false); $(".fl-n", box).textContent = ""; counters(); return; }
    let r = rows.filter((x) => (!f.b || x.b === f.b) && (!f.l || x.ls === f.l) && (!f.f || x.f));
    if (f.s === "u") r = r.slice().sort((a, b) => (a.u ?? Infinity) - (b.u ?? Infinity));
    if (f.s === "p") r = r.slice().sort((a, b) => (a.m ?? Infinity) - (b.m ?? Infinity));
    grid.innerHTML = r.slice(0, 120).map(cardHTML).join("") || '<li class="empty">Žádný produkt neodpovídá filtrům. Zkuste některý zrušit.</li>';
    pager && (pager.hidden = true);
    $(".fl-n", box).textContent = `${r.length} z ${rows.length} produktů` + (r.length > 120 ? " (zobrazujeme prvních 120)" : "");
    counters();
  };
  box.addEventListener("change", apply);
  if (Object.keys(st).length) apply();
}
function cardHTML(r) {
  const n = r.n;
  return `<li class="card"><a href="/produkt/${h(r.s)}/" class="card-a">${r.i ? `<img class="pimg" src="${h(r.i)}" alt="${h(r.t)}" width="240" height="240" loading="lazy" referrerpolicy="no-referrer">` : '<div class="pimg noimg"></div>'}<span class="ttl">${h(r.t)}</span></a>
    <span class="meta">${n ? `<span class="price">od ${L.czk(r.m)}</span>` : '<span class="price muted">bez aktuální nabídky</span>'}${n && r.u ? `<span class="unit">${L.czk(r.u)}/${h(r.ul)}</span>` : ""}<span class="shops">${n ? n + (n === 1 ? " obchod" : n < 5 ? " obchody" : " obchodů") : "nabídky zastaralé"}</span></span>
    <span class="acts"><button type="button" class="btn-s" data-compare="${h(r.s)}">Porovnat</button><button type="button" class="btn-s" data-list="${h(r.s)}">Do seznamu</button></span></li>`;
}

// ---------- compare (max 4)
async function appCompare(root) {
  const d = load();
  if (!d.compare.length) { root.innerHTML = '<p class="empty">Zatím nic neporovnáváte. U produktu klikněte na „Porovnat“ (nejvýš 4).</p>'; return; }
  const P = await products(d.compare);
  const items = d.compare.map((s) => P[s]).filter(Boolean);
  const daily = Number(localStorage.getItem("zv-cmp-daily")) || "";
  const row = (label, f) => `<tr><th scope="row">${label}</th>${items.map((p) => `<td>${f(p)}</td>`).join("")}</tr>`;
  const render = (dg) => {
    root.innerHTML = `<div class="panel"><label for="cmp-d">Denní dávka pro výpočet nákladů (g, nepovinné)</label> <input id="cmp-d" type="number" min="0.1" step="1" value="${h(dg)}">
      <p class="hint">Stejná gramová dávka u různých krmiv neznamená stejnou výživu; dávku berte z obalu konkrétního krmiva.</p></div>
      <div class="tbl-wrap" data-scroll><table class="cmp"><caption class="sr">Porovnání produktů</caption><thead><tr><td></td>${items.map((p) => `<th scope="col"><a href="/produkt/${h(p.s)}/">${h(p.t)}</a><br><button type="button" class="btn-s" data-rm="${h(p.s)}">Odebrat</button></th>`).join("")}</tr></thead><tbody>
      ${row("Druh zvířete", (p) => lab("sp", p.sp))}${row("Kategorie", (p) => lab("c", p.c))}${row("Typ krmiva", (p) => (["granule", "mokre-krmivo", "krmivo", "pamlsky"].includes(p.c) ? lab("ft", p.ft) : "–"))}
      ${row("Životní fáze", (p) => lab("ls", p.ls))}${row("Balení", (p) => sizeTxt(p.z))}${row("Nejnižší aktuální cena", (p) => (p.n ? L.czk(p.m) : "bez aktuální nabídky"))}
      ${row("Cena za jednotku", (p) => (p.u ? `${L.czk(p.u)}/${h(p.ul)}` : "neuvedeno"))}${row("Obchodů s aktuální nabídkou", (p) => p.n)}
      ${row("Náklad za 30 dní při zadané dávce", (p) => { const r = p.z?.unit === "g" && p.m ? L.feedingCost(p.m, p.z.total, dg) : null; return r ? L.czk(r.monthH) : dg ? "nelze spočítat" : "zadejte dávku"; })}
      ${row("Složení", () => "uvádí obal; srovnáváme jen údaje obchodů")}
      </tbody></table></div><p><button type="button" class="btn alt" id="cmp-clear">Vyprázdnit porovnání</button></p>`;
    $("#cmp-d", root).addEventListener("change", (e) => { localStorage.setItem("zv-cmp-daily", e.target.value); render(e.target.value); });
  };
  render(daily);
  root.addEventListener("click", (e) => {
    const rm = e.target.closest("[data-rm]");
    if (rm) { save(L.toggleCompare(load(), rm.dataset.rm).data); appCompare(root); }
    if (e.target.id === "cmp-clear") { save({ ...load(), compare: [] }); appCompare(root); }
  });
}

// ---------- shopping list
async function appList(root) {
  const d = load();
  const [P, S, M] = await Promise.all([products(d.list.map((x) => x.slug)), shops(), meta()]);
  const tools = `<div class="row-btns"><button type="button" class="btn alt" id="ls-exp">Exportovat (soubor)</button>
    <label class="btn alt file">Importovat<input type="file" id="ls-imp" accept="application/json,.json" class="sr"></label>
    <button type="button" class="btn danger" id="ls-clear">Smazat vše</button></div>
    <p class="hint">Export obsahuje seznam, porovnání i mazlíčky. Bez exportu se data mezi zařízeními nepřenesou.</p>`;
  if (!d.list.length) { root.innerHTML = `<p class="empty">Seznam je prázdný. U produktu klikněte na „Přidat do seznamu“.</p>${tools}`; bindData(root, appList); return; }
  const pets = d.pets;
  const rows = d.list.map((it) => {
    const p = P[it.slug];
    return `<li class="li-row"><div class="li-t">${p ? `<a href="/produkt/${h(it.slug)}/">${h(p.t)}</a> <span class="muted">${sizeTxt(p.z)}</span>` : `<span class="muted">Produkt už v nabídce není (${h(it.slug)})</span>`}</div>
      <label class="sr" for="q-${h(it.slug)}">Množství</label><input id="q-${h(it.slug)}" type="number" min="1" max="99" value="${it.qty}" data-qty="${h(it.slug)}">
      ${pets.length ? `<label class="sr" for="pt-${h(it.slug)}">Pro koho</label><select id="pt-${h(it.slug)}" data-pet="${h(it.slug)}"><option value="">–</option>${pets.map((pt) => `<option value="${h(pt.id)}"${pt.id === it.pet ? " selected" : ""}>${h(pt.nick || lab("sp", pt.species))}</option>`).join("")}</select>` : ""}
      <button type="button" class="btn-s" data-del="${h(it.slug)}">Odebrat</button></li>`;
  }).join("");
  const T = L.listTotals(d.list, P, S, Date.now(), M.stale_after_hours || 72);
  const shopRows = T.shops.map((r) => r.complete
    ? `<tr><th scope="row">${h(r.name)}</th><td class="num">${L.czk(r.goodsH)}</td><td>${r.shipping.known ? L.czk(r.shipping.h) + (r.shipping.note ? ` (${h(r.shipping.note)})` : "") : h(r.shipping.note)}</td><td class="num">${r.totalH !== null ? `<b>${L.czk(r.totalH)}</b>` : "–"}</td><td>${r.oldest ? new Date(r.oldest).toLocaleString("cs-CZ", { timeZone: "Europe/Prague" }) : "–"}</td></tr>`
    : `<tr class="muted"><th scope="row">${h(r.name)}</th><td colspan="4">Nemá ${r.missing.length} z ${d.list.length} položek (nebo nejsou aktuálně skladem) – celý nákup tu neuděláte</td></tr>`).join("");
  root.innerHTML = `<ul class="li">${rows}</ul>
    <h2>Kde koupíte celý seznam</h2>
    <div class="tbl-wrap" data-scroll><table class="spec"><thead><tr><th>Obchod</th><th>Zboží</th><th>Doprava</th><th>Celkem</th><th>Ceny z</th></tr></thead><tbody>${shopRows}</tbody></table></div>
    <p class="hint">${T.cheapestFinal ? "" : "Dopravu zatím u žádného obchodu nemáme ověřenou, proto neurčujeme nejlevnější konečný nákup. "}Kupóny, klubové ceny a slevy pro nové zákazníky nezapočítáváme. Nákup dokončíte u každého obchodu zvlášť.</p>
    ${tools}`;
  root.addEventListener("change", (e) => {
    const q = e.target.dataset.qty, pt = e.target.dataset.pet;
    if (q) { const v = Math.max(1, Math.min(99, parseInt(e.target.value, 10) || 1)); const dd = load(); save({ ...dd, list: dd.list.map((x) => (x.slug === q ? { ...x, qty: v } : x)) }); appList(root); }
    if (pt) { const dd = load(); save({ ...dd, list: dd.list.map((x) => (x.slug === pt ? { ...x, pet: e.target.value || null } : x)) }); }
  }, { once: true });
  root.addEventListener("click", (e) => { const del = e.target.dataset.del; if (del) { const dd = load(); save({ ...dd, list: dd.list.filter((x) => x.slug !== del) }); appList(root); } }, { once: true });
  bindData(root, appList);
}
function bindData(root, rerender) {
  $("#ls-exp", root)?.addEventListener("click", () => {
    const blob = new Blob([L.exportData(load())], { type: "application/json" });
    const a = Object.assign(document.createElement("a"), { href: URL.createObjectURL(blob), download: "zviratkum-data.json" });
    a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 2000);
  });
  $("#ls-imp", root)?.addEventListener("change", async (e) => {
    const f = e.target.files[0]; if (!f) return;
    try { const dd = L.importData(await f.text()); if (confirm("Import nahradí data uložená v tomto prohlížeči. Pokračovat?")) { save(dd); toast("Data importována."); rerender(root); } }
    catch (err) { toast(err.message); }
  });
  $("#ls-clear", root)?.addEventListener("click", () => { if (confirm("Smazat seznam, porovnání i mazlíčky z tohoto prohlížeče?")) { localStorage.removeItem(L.STORE_KEY); counters(L.emptyData()); toast("Smazáno."); rerender(root); } });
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
        <div class="row3"><div><label for="o-${p.id}-${i}">Otevřeno</label><input id="o-${p.id}-${i}" type="date" value="${h(x.opened || "")}" data-f="opened" data-p="${p.id}" data-i="${i}"></div>
        <div><label for="g-${p.id}-${i}">Balení (g)</label><input id="g-${p.id}-${i}" type="number" min="1" value="${h(x.packG ?? "")}" data-f="packG" data-p="${p.id}" data-i="${i}"></div>
        <div><label for="d-${p.id}-${i}">Denně (g)</label><input id="d-${p.id}-${i}" type="number" min="0.1" step="1" value="${h(x.dailyG ?? "")}" data-f="dailyG" data-p="${p.id}" data-i="${i}"></div>
        <div><label for="r-${p.id}-${i}">Rezerva na doručení (dny)</label><input id="r-${p.id}-${i}" type="number" min="0" max="60" value="${h(x.reserveDays ?? 3)}" data-f="reserveDays" data-p="${p.id}" data-i="${i}"></div></div>
        ${est ? `<p>Při zadané spotřebě vydrží přibližně do <b>${new Date(est.runOut).toLocaleDateString("cs-CZ")}</b> (${est.days} dní). Objednat nejpozději <b>${new Date(est.orderBy).toLocaleDateString("cs-CZ")}</b>.
          <button type="button" class="btn-s" data-ics="${p.id}" data-i="${i}">Stáhnout připomínku (.ics)</button></p>` : '<p class="hint">Vyplňte datum otevření, velikost balení a denní dávku – spočítáme, kdy přibližně dojde.</p>'}
        <button type="button" class="btn-s" data-rmprod="${p.id}" data-i="${i}">Odebrat produkt</button></li>`;
    }).join("");
    return `<section class="pet panel"><h2>${h(p.nick || lab("sp", p.species) || "Mazlíček")}</h2>
      <div class="row3"><div><label for="n-${p.id}">Přezdívka (nepovinná)</label><input id="n-${p.id}" value="${h(p.nick)}" maxlength="40" data-pf="nick" data-p="${p.id}"></div>
      <div><label for="s-${p.id}">Druh</label><select id="s-${p.id}" data-pf="species" data-p="${p.id}"><option value="">–</option>${L.SPECIES.map((s) => `<option value="${s}"${s === p.species ? " selected" : ""}>${lab("sp", s)}</option>`).join("")}</select></div>
      <div><label for="st-${p.id}">Fáze života</label><select id="st-${p.id}" data-pf="stage" data-p="${p.id}"><option value="">–</option>${L.STAGES.map((s) => `<option value="${s}"${s === p.stage ? " selected" : ""}>${lab("ls", s)}</option>`).join("")}</select></div>
      <div><label for="w-${p.id}">Hmotnost (kg, nepovinná)</label><input id="w-${p.id}" type="number" min="0.01" step="0.1" value="${h(p.weightKg ?? "")}" data-pf="weightKg" data-p="${p.id}"></div>
      <div><label for="b-${p.id}">Měsíční rozpočet (Kč, nepovinný)</label><input id="b-${p.id}" type="number" min="0" step="1" value="${p.budgetH ? p.budgetH / 100 : ""}" data-pf="budgetH" data-p="${p.id}"></div></div>
      <h3>Používané produkty</h3><ul class="pet-prods">${prods || '<li class="muted">Zatím žádný. Přidejte produkt ze seznamu níže nebo z nákupního seznamu.</li>'}</ul>
      ${d.list.length ? `<label for="add-${p.id}">Přidat produkt z nákupního seznamu</label><select id="add-${p.id}" data-addprod="${p.id}"><option value="">–</option>${d.list.map((x) => `<option value="${h(x.slug)}">${h(x.slug)}</option>`).join("")}</select>` : ""}
      <p><button type="button" class="btn danger" data-rmpet="${p.id}">Smazat tohoto mazlíčka</button></p></section>`;
  };
  root.innerHTML = `${d.pets.map(petCard).join("") || '<p class="empty">Zatím tu nemáte žádného mazlíčka.</p>'}
    <p><button type="button" class="btn" id="pet-add">Přidat mazlíčka</button></p>
    <p class="hint">Nechceme jméno majitele, adresu ani zdravotní údaje. Připomínku si stáhnete do kalendáře; e‑maily ani oznámení neposíláme.</p>
    <div class="row-btns"><button type="button" class="btn alt" id="ls-exp">Exportovat (soubor)</button><label class="btn alt file">Importovat<input type="file" id="ls-imp" accept="application/json,.json" class="sr"></label><button type="button" class="btn danger" id="ls-clear">Smazat vše</button></div>`;
  // product names in the "add" selects
  const LP = await products(d.list.map((x) => x.slug));
  $$("select[data-addprod] option[value]").forEach((o) => { if (o.value && LP[o.value]) o.textContent = LP[o.value].t; });
  const upd = (fn) => { const dd = load(); fn(dd); save(dd); };
  root.onchange = (e) => {
    const t = e.target, id = t.dataset.p;
    if (t.dataset.pf) upd((dd) => { const p = dd.pets.find((x) => x.id === id); if (!p) return; const f = t.dataset.pf; p[f] = f === "budgetH" ? (t.value ? Math.round(+t.value * 100) : null) : f === "weightKg" ? (t.value ? +t.value : null) : t.value || null; if (f === "nick") p.nick = t.value; });
    if (t.dataset.f) upd((dd) => { const p = dd.pets.find((x) => x.id === id); const x = p?.products[+t.dataset.i]; if (!x) return; x[t.dataset.f] = t.dataset.f === "opened" ? t.value || null : t.value === "" ? null : +t.value; });
    if (t.dataset.addprod && t.value) upd((dd) => { const p = dd.pets.find((x) => x.id === t.dataset.addprod); const pr = LP[t.value]; if (p && !p.products.some((x) => x.slug === t.value)) p.products.push({ slug: t.value, packG: pr?.z?.unit === "g" ? pr.z.total : null, dailyG: null, opened: null, reserveDays: 3 }); });
    if (t.dataset.pf === "nick") return;
    appPets(root);
  };
  root.onclick = (e) => {
    const t = e.target;
    if (t.id === "pet-add") { upd((dd) => dd.pets.push({ id: Math.random().toString(36).slice(2, 10), nick: "", species: null, stage: null, weightKg: null, budgetH: null, products: [] })); appPets(root); }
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
  const rows = await fetch("/data/guide.json").then((r) => r.json()).catch(() => []);
  const sp = [...new Set(rows.map((r) => r.sp).filter(Boolean))];
  const pet = load().pets.find((p) => p.species);
  root.innerHTML = `<form class="panel guide" novalidate>
    <fieldset><legend>1. Pro koho</legend>${sp.map((s) => `<label class="radio"><input type="radio" name="species" value="${s}"${pet?.species === s ? " checked" : ""}> ${lab("sp", s)}</label>`).join("")}</fieldset>
    <fieldset><legend>2. Co hledáte</legend>${["granule", "mokre-krmivo", "pamlsky", "stelivo"].map((c) => `<label class="radio"><input type="radio" name="kind" value="${c}"> ${lab("c", c)}</label>`).join("")}</fieldset>
    <fieldset><legend>3. Fáze života</legend><label class="radio"><input type="radio" name="stage" value="" checked> Nerozhoduje</label>${L.STAGES.map((s) => `<label class="radio"><input type="radio" name="stage" value="${s}"${pet?.stage === s ? " checked" : ""}> ${lab("ls", s)}</label>`).join("")}</fieldset>
    <fieldset class="dog-size" hidden><legend>Velikost psa</legend><label class="radio"><input type="radio" name="size" value="" checked> Nerozhoduje</label>${["male", "stredni", "velke"].map((s) => `<label class="radio"><input type="radio" name="size" value="${s}"> ${lab("ds", s)}</label>`).join("")}</fieldset>
    <fieldset><legend>4. Rozpočet a typ</legend><label for="g-max">Nejvýš Kč za kilogram/litr (nepovinné)</label><input id="g-max" name="max" type="number" min="1" step="1">
      <label class="radio"><input type="checkbox" name="complete"> Jen kompletní krmivo (ne doplňkové)</label></fieldset>
    <button class="btn" type="submit">Ukázat výběr</button></form><div id="g-out" aria-live="polite"></div>
    <p class="hint">Průvodce neposuzuje zdravotní vhodnost a nenahrazuje veterináře. Veterinární diety do výběru nezařazujeme.</p>`;
  const form = $("form", root);
  form.addEventListener("change", () => { $(".dog-size", form).hidden = form.species.value !== "pes"; });
  $(".dog-size", form).hidden = form.species.value !== "pes";
  form.addEventListener("submit", (e) => {
    e.preventDefault();
    const ans = { species: form.species.value || null, kind: form.kind.value || null, stage: form.stage.value || null, size: form.size?.value || null,
                  maxUnitH: form.max.value ? Math.round(+form.max.value * 100) : null, complete: form.complete.checked };
    if (!ans.species || !ans.kind) { $("#g-out", root).innerHTML = '<p class="warn">Vyberte druh zvířete a co hledáte.</p>'; return; }
    const r = L.guide(rows, ans);
    track("guide_done", { kind: ans.kind, results: r.total });
    $("#g-out", root).innerHTML = `<h2>Výběr (${r.total})</h2>${r.reasons.map((x) => `<p class="warn">${h(x)}</p>`).join("")}
      <ul class="guide-res">${r.items.map(({ row, ok, lim }) => `<li class="panel"><a href="/produkt/${h(row.s)}/"><b>${h(row.t)}</b></a> <span class="muted">${sizeTxt(row.z)} · od ${L.czk(row.m)}${row.u ? ` · ${L.czk(row.u)}/${h(row.ul)}` : ""}</span>
        <p>${ok.length ? "Odpovídá: " + h(ok.join(", ")) + "." : ""} ${lim.length ? "Omezení: " + h(lim.join(", ")) + "." : ""}</p></li>`).join("")}</ul>
      ${r.total > 12 ? '<p class="hint">Ukazujeme prvních 12; upřesněte rozpočet nebo fázi života.</p>' : ""}`;
    $("#g-out h2", root)?.focus?.();
  });
}

// ---------- boot
// a shop image that fails (moved, blocked) becomes a neutral placeholder instead of a broken icon
document.addEventListener("error", (e) => {
  const i = e.target;
  if (i.tagName === "IMG" && /\bpimg/.test(i.className)) { const d = document.createElement("div"); d.className = i.className + " noimg"; d.setAttribute("aria-hidden", "true"); i.replaceWith(d); }
}, true);
counters();
initHeaderSearch();
initCalcWidget();
initFilters();
consentBar(false);
const app = $("#app");
if (app) ({ calc: appCalc, compare: appCompare, list: appList, pets: appPets, guide: appGuide, search: appSearch })[app.dataset.app]?.(app);
