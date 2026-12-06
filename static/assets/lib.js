// Pure logic shared by the UI and the tests (node --test tests/js). No DOM, no network, no storage here.
// Money is integer haléře (1 Kč = 100 h). Unknown stays null, never 0.

export const STALE_HOURS_DEFAULT = 72;

export function czk(h) {
  if (h === null || h === undefined || !Number.isFinite(h)) return "neuvedeno";
  const neg = h < 0;
  const a = Math.round(Math.abs(h));
  const kc = Math.floor(a / 100), hal = a % 100;
  const s = String(kc).replace(/\B(?=(\d{3})+(?!\d))/g, "\u00a0") + (hal ? "," + String(hal).padStart(2, "0") : "");
  return (neg ? "−" : "") + s + "\u00a0Kč";
}

const roundHalfUp = (x) => Math.sign(x) * Math.round(Math.abs(x) + 1e-9);

// Same formula as scripts/zv/units.py feeding_cost():
// per day = price / pack grams * daily grams; 30 days = day * 30; year = day * 365; lasts = pack grams / daily grams
export function feedingCost(priceH, packG, dailyG) {
  const p = Number(priceH), g = Number(packG), d = Number(dailyG);
  if (!(p > 0) || !(g > 0) || !(d > 0) || !Number.isFinite(p + g + d)) return null;
  const day = (p / g) * d;
  return { dayH: roundHalfUp(day), monthH: roundHalfUp(day * 30), yearH: roundHalfUp(day * 365), lastsDays: Math.round((g / d) * 10) / 10,
           // whole packs actually bought for 30 days / a year (you cannot buy 0.4 of a bag)
           packsMonth: Math.ceil((d * 30) / g - 1e-9), packsYear: Math.ceil((d * 365) / g - 1e-9) };
}

export function unitPriceH(priceH, size) {
  if (!priceH || !size || !(size.total > 0)) return null;
  const base = size.unit === "ks" ? 1 : 1000;
  return roundHalfUp((priceH * base) / size.total);
}

export function isStale(offer, now = Date.now(), hours = STALE_HOURS_DEFAULT) {
  const t = Date.parse(offer.at);
  return !Number.isFinite(t) || now - t > hours * 3600e3 || !!offer.st;
}

// Shipping for one shop and a goods total. shipping = null (unknown) or a VERIFIED object
// {priceH, freeFromH (null = no free shipping), maxWeightG (null = no known limit), verified: "YYYY-MM-DD"}.
export function shippingFor(shipping, goodsH, weightG) {
  if (!shipping || !shipping.verified || !Number.isFinite(shipping.priceH)) return { known: false, h: null, note: "dopravu ověřte v obchodě" };
  if (shipping.maxWeightG && weightG !== null && weightG > shipping.maxWeightG) return { known: false, h: null, note: "nad známý limit hmotnosti – ověřte v obchodě" };
  if (shipping.maxWeightG && weightG === null) return { known: false, h: null, note: "hmotnost nákupu neznáme – ověřte v obchodě" };
  if (shipping.freeFromH && goodsH >= shipping.freeFromH) return { known: true, h: 0, note: "doprava zdarma od " + czk(shipping.freeFromH) };
  return { known: true, h: shipping.priceH, note: "" };
}

// Whole list in each shop. items: [{slug, qty}], products: {slug: row}, shops: {id: {name, shipping}}
// Only shops that have EVERY item with a fresh in-stock offer are "complete"; the others are listed as incomplete.
export function listTotals(items, products, shops, now = Date.now(), staleHours = STALE_HOURS_DEFAULT) {
  const res = [];
  const valid = items.filter((it) => it.qty > 0);
  for (const [sid, shop] of Object.entries(shops)) {
    let goods = 0, missing = [], oldest = null, weight = 0, weightKnown = true;
    for (const it of valid) {
      const p = products[it.slug];
      const o = p && p.o.find((x) => x.s === sid && x.a === "in_stock" && !isStale(x, now, staleHours));
      if (!o) { missing.push(it.slug); continue; }
      goods += o.p * it.qty;
      const at = Date.parse(o.at);
      oldest = oldest === null ? at : Math.min(oldest, at);
      if (p.z && p.z.unit === "g") weight += p.z.total * it.qty; else weightKnown = false;
    }
    const complete = valid.length > 0 && missing.length === 0;
    const ship = complete ? shippingFor(shop.shipping, goods, weightKnown ? weight : null) : { known: false, h: null, note: "" };
    res.push({ shop: sid, name: shop.name, complete, missing, goodsH: complete ? goods : null, shipping: ship,
               totalH: complete && ship.known ? goods + ship.h : null, oldest });
  }
  // complete first; among them by known total, then goods; never call an unknown-shipping total "the cheapest"
  res.sort((a, b) => (b.complete - a.complete) || ((a.totalH ?? Infinity) - (b.totalH ?? Infinity)) || ((a.goodsH ?? Infinity) - (b.goodsH ?? Infinity)));
  // "cheapest final" only when provable: a known total that is not above any other complete shop's goods price
  // (goods alone are a lower bound for a shop whose shipping we do not know)
  const cheapestKnown = res.find((r) => r.complete && r.totalH !== null);
  const provable = cheapestKnown && res.filter((r) => r.complete && r !== cheapestKnown)
    .every((r) => (r.totalH !== null ? r.totalH >= cheapestKnown.totalH : r.goodsH >= cheapestKnown.totalH));
  return { shops: res, cheapestFinal: provable ? cheapestKnown.shop : null };
}

// Stock estimate: date the pack runs out from the opening date and the daily amount the user entered.
export function supplyEstimate({ opened, packG, dailyG, reserveDays = 0 }) {
  const g = Number(packG), d = Number(dailyG), r = Math.max(0, Math.floor(Number(reserveDays) || 0));
  const t = Date.parse(opened + "T00:00:00Z");
  if (!(g > 0) || !(d > 0) || !Number.isFinite(t)) return null;
  const days = Math.floor(g / d);
  const runOut = new Date(t + days * 86400e3);
  const orderBy = new Date(runOut.getTime() - r * 86400e3);
  const iso = (x) => x.toISOString().slice(0, 10);
  return { days, runOut: iso(runOut), orderBy: iso(orderBy) };
}

const icsEsc = (s) => String(s).replace(/\\/g, "\\\\").replace(/;/g, "\\;").replace(/,/g, "\\,").replace(/[\r\n]+/g, " ");

export function icsEvent({ date, title, description = "", uid }) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(date)) throw new Error("bad date");
  const d = date.replace(/-/g, "");
  const next = new Date(Date.parse(date + "T00:00:00Z") + 86400e3).toISOString().slice(0, 10).replace(/-/g, "");
  const stamp = new Date().toISOString().replace(/[-:]/g, "").replace(/\.\d+Z$/, "Z");
  return ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//zviratkum.cz//zasoby//CS", "CALSCALE:GREGORIAN", "BEGIN:VEVENT",
    `UID:${icsEsc(uid || d + "@zviratkum.cz")}`, `DTSTAMP:${stamp}`, `DTSTART;VALUE=DATE:${d}`, `DTEND;VALUE=DATE:${next}`,
    `SUMMARY:${icsEsc(title)}`, `DESCRIPTION:${icsEsc(description)}`, "BEGIN:VALARM", "TRIGGER:-PT9H", "ACTION:DISPLAY",
    `DESCRIPTION:${icsEsc(title)}`, "END:VALARM", "END:VEVENT", "END:VCALENDAR", ""].join("\r\n");
}

// ---- local data: one versioned object in localStorage; import validates strictly (untrusted file)
export const STORE_KEY = "zv-data-v1";
export const SPECIES = ["pes", "kocka", "hlodavci", "ptaci", "ryby", "teraristika"];
export const STAGES = ["mlady", "dospely", "senior"];
const SLUG = /^[a-z0-9-]{1,90}$/;

export function emptyData() { return { v: 1, list: [], compare: [], pets: [] }; }

const str = (x, n) => (typeof x === "string" ? x.replace(/[\u0000-\u001f<>]/g, "").trim().slice(0, n) : "");
const num = (x, lo, hi) => { const n = Number(x); return Number.isFinite(n) && n >= lo && n <= hi ? n : null; };

export function sanitizeData(d) {
  const out = emptyData();
  if (!d || typeof d !== "object" || d.v !== 1) return out;
  const pets = Array.isArray(d.pets) ? d.pets.slice(0, 12) : [];
  for (const p of pets) {
    if (!p || typeof p !== "object") continue;
    const id = str(p.id, 20) || Math.random().toString(36).slice(2, 10);
    const products = (Array.isArray(p.products) ? p.products : []).slice(0, 20).map((x) => ({
      slug: SLUG.test(x && x.slug) ? x.slug : null, dailyG: num(x && x.dailyG, 0.1, 5000), opened: /^\d{4}-\d{2}-\d{2}$/.test(x && x.opened) ? x.opened : null,
      packG: num(x && x.packG, 1, 100000), reserveDays: num(x && x.reserveDays, 0, 60) ?? 3 })).filter((x) => x.slug);
    out.pets.push({ id: id.replace(/[^a-z0-9]/gi, ""), nick: str(p.nick, 40), species: SPECIES.includes(p.species) ? p.species : null,
      stage: STAGES.includes(p.stage) ? p.stage : null, weightKg: num(p.weightKg, 0.01, 150), budgetH: num(p.budgetH, 0, 10_000_000), products });
  }
  const list = Array.isArray(d.list) ? d.list.slice(0, 100) : [];
  for (const it of list) {
    if (!it || !SLUG.test(it.slug)) continue;
    const qty = num(it.qty, 1, 99);
    const pet = typeof it.pet === "string" && out.pets.some((p) => p.id === it.pet) ? it.pet : null;
    if (qty && !out.list.some((x) => x.slug === it.slug)) out.list.push({ slug: it.slug, qty: Math.floor(qty), pet });
  }
  out.compare = (Array.isArray(d.compare) ? d.compare : []).filter((s) => SLUG.test(s)).slice(0, 4);
  return out;
}

export function exportData(d) { return JSON.stringify({ ...sanitizeData(d), exported: new Date().toISOString().slice(0, 10) }, null, 1); }

export function importData(text) {
  if (typeof text !== "string" || text.length > 200_000) throw new Error("Soubor je příliš velký nebo prázdný.");
  let d;
  try { d = JSON.parse(text); } catch { throw new Error("Soubor není platný export ze Zvířátkům."); }
  if (!d || d.v !== 1) throw new Error("Soubor není platný export ze Zvířátkům.");
  return sanitizeData(d);
}

export function toggleCompare(d, slug) {
  const c = d.compare.includes(slug) ? d.compare.filter((s) => s !== slug) : [...d.compare, slug];
  if (c.length > 4) return { data: d, ok: false };
  return { data: { ...d, compare: c }, ok: true };
}

export function addToList(d, slug, qty = 1, pet = null) {
  const list = d.list.some((x) => x.slug === slug) ? d.list.map((x) => (x.slug === slug ? { ...x, qty: Math.min(99, x.qty + qty) } : x))
    : [...d.list, { slug, qty, pet }];
  return { ...d, list: list.slice(0, 100) };
}

// ---- rule-based guide: filters + plain-language reasons; no score
export function guide(rows, ans) {
  const reasons = [];
  const out = [];
  for (const r of rows) {
    if (!r.f) continue;
    if (ans.species && r.sp !== ans.species) continue;
    if (ans.kind && r.c !== ans.kind) continue;
    if (ans.complete && r.c !== "stelivo" && r.ft !== "kompletni") continue;
    if (r.vd) continue;                       // veterinary diets never as a general recommendation
    const ok = [], lim = [];
    if (ans.species) ok.push("je pro zvolený druh");
    if (ans.stage) { if (r.ls === ans.stage) ok.push("odpovídá fázi života"); else if (r.ls) continue; else lim.push("fázi života obchod neuvádí"); }
    if (ans.size && r.sp === "pes") { if (r.ds === ans.size) ok.push("odpovídá velikosti psa"); else if (r.ds) continue; else lim.push("velikost psa neuvedena"); }
    if (ans.complete && r.ft === "kompletni") ok.push("je označené jako kompletní krmivo");
    if (ans.maxUnitH) { if (r.u !== null && r.u !== undefined) { if (r.u > ans.maxUnitH) continue; ok.push("je v rozpočtu za " + (r.ul || "jednotku")); } else lim.push("cenu za jednotku nespočítáme, balení neuvedeno"); }
    if (r.n > 1) ok.push(`srovnáno u ${r.n} obchodů`);
    out.push({ row: r, ok, lim });
  }
  out.sort((a, b) => (a.lim.length - b.lim.length) || ((a.row.u ?? Infinity) - (b.row.u ?? Infinity)));
  if (!out.length) reasons.push("Nic neodpovídá všem odpovědím. Zkuste uvolnit rozpočet nebo fázi života.");
  return { items: out.slice(0, 12), total: out.length, reasons };
}
