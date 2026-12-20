// Pure logic shared by the UI and the tests (node --test tests/js). No DOM, no network, no storage here.
// Money is integer haléře (1 Kč = 100 h). Unknown stays null, never 0.

export const STALE_HOURS_DEFAULT = 72;

// New HTML must not reuse a previous build's browser-cached catalogue JSON.
// The build timestamp also changes when only the catalogue, not the JS, changes.
export function catalogURL(path, built = "") {
  if (!/^\/data\/(?:[a-z0-9_-]+\/)*[a-z0-9_-]+\.json$/i.test(path)) throw new TypeError("Invalid catalogue data path");
  const version = typeof built === "string" ? built.trim() : "";
  return version ? `${path}?v=${encodeURIComponent(version)}` : path;
}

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
  return !Number.isFinite(t) || t > now + 300e3 || now - t > hours * 3600e3 || !!offer.st;
}

// A Product without offers or genuine reviews cannot qualify for a product snippet.
// The input contains only offers originally eligible in the server-rendered table.
export function currentProductSchema(product, rows, now, hours) {
  if (product?.["@type"] !== "Product" || product.offers?.["@type"] !== "AggregateOffer") return product;
  const prices = rows.filter(row => !isStale(row, now, hours) && Number.isSafeInteger(row.p) && row.p > 0)
    .map(row => row.p);
  if (!prices.length) return null;
  if (prices.length === rows.length && prices.length === product.offers.offerCount) return product;
  const updated = { ...product, offers: { ...product.offers, offerCount: prices.length,
    lowPrice: (Math.min(...prices) / 100).toFixed(2), highPrice: (Math.max(...prices) / 100).toFixed(2) } };
  // The original summary names the previous cheapest merchant and price range.
  delete updated.description;
  return updated;
}

export const CJ_PID = "101951839";
const CJ_HOSTS = new Set(["anrdoezrs.net", "jdoqocy.com", "tkqlhce.com", "dpbolvw.net", "kqzyfj.com"]);
export function cjUrl(value) {
  try {
    const u = new URL(value);
    const host = u.hostname.replace(/^www\./, "");
    return u.protocol === "https:" && !u.username && !u.password && !u.port && CJ_HOSTS.has(host)
      && new RegExp(`^/click-${CJ_PID}-[0-9]+(?:[/?]|$)`).test(u.pathname) ? u.href : null;
  } catch { return null; }
}

// eHub: our publisher's click link (a_aid is public, in every eHub link) with an 8-hex campaign id and an https destination.
export const EHUB_AID = "052443b7";
export function ehubUrl(value) {
  try {
    const u = new URL(value);
    if (u.protocol !== "https:" || u.username || u.password || u.port || u.hostname !== "ehub.cz" || u.pathname !== "/system/scripts/click.php") return null;
    if (u.searchParams.get("a_aid") !== EHUB_AID || !/^[0-9a-f]{8}$/.test(u.searchParams.get("a_bid") || "")) return null;
    const dest = new URL(u.searchParams.get("desturl") || "");
    return dest.protocol === "https:" && !dest.username && !dest.password ? u.href : null;
  } catch { return null; }
}
// AffiliatePort: our partner id 5453, a numeric offer id and an https deep link.
export const AP_PARTNER = "5453";
export function apUrl(value) {
  try {
    const u = new URL(value);
    if (u.protocol !== "https:" || u.username || u.password || u.port || u.hostname !== "tracking.affiliateport.eu" || u.pathname !== "/click") return null;
    if (u.searchParams.get("a") !== AP_PARTNER || !/^[0-9]{2,6}$/.test(u.searchParams.get("o") || "")) return null;
    const dest = new URL(u.searchParams.get("deep_link") || "");
    return dest.protocol === "https:" && !dest.username && !dest.password ? u.href : null;
  } catch { return null; }
}
// Dognet: our channel's deep link with an https destination (Dognet picks the campaign by its domain).
export const DOGNET_CHID = "FJnvipXS";
export function dognetUrl(value) {
  try {
    const u = new URL(value);
    if (u.protocol !== "https:" || u.username || u.password || u.port || u.hostname !== "go.dognet.com" || u.pathname !== "/") return null;
    if (u.searchParams.get("chid") !== DOGNET_CHID) return null;
    const dest = new URL(u.searchParams.get("url") || "");
    return dest.protocol === "https:" && !dest.username && !dest.password ? u.href : null;
  } catch { return null; }
}
// Tradedoubler: our site id, a numeric program, our epi tag and an https destination.
export const TD_SITE = "3038439";
const TD_CLICK = /^\?a\((\d+)\)p\(\d+\)product\([\w.-]+\)ttid\(\d+\)epi\(zviratkum\)url\(([^()\s]+)\)$/;
export function tdUrl(value) {
  try {
    const u = new URL(value);
    if (u.protocol !== "https:" || u.username || u.password || u.port || u.hostname !== "pdt.tradedoubler.com" || u.pathname !== "/click") return null;
    const m = TD_CLICK.exec(u.search);
    if (!m || m[1] !== TD_SITE) return null;
    const dest = new URL(decodeURIComponent(m[2]));
    return dest.protocol === "https:" && !dest.username && !dest.password ? u.href : null;
  } catch { return null; }
}
// Alza: an https product URL on alza.cz whose only query is our affiliate id and the zviratkum.cz banner.
export const ALZA_QUERY = "?idp=9648&banner_id=145719";
export function alzaUrl(value) {
  try {
    const u = new URL(value);
    if (u.protocol !== "https:" || u.username || u.password || u.port || u.hash) return null;
    if (u.hostname !== "alza.cz" && !u.hostname.endsWith(".alza.cz")) return null;
    return u.search === ALZA_QUERY ? u.href : null;
  } catch { return null; }
}
export const partnerUrl = (value) => cjUrl(value) || ehubUrl(value) || apUrl(value) || dognetUrl(value) || tdUrl(value) || alzaUrl(value);
export function offerFor(product, shop = null, now = Date.now(), hours = STALE_HOURS_DEFAULT) {
  return (product?.o || []).filter((o) => (!shop || o.s === shop) && o.a === "in_stock"
    && Number.isSafeInteger(o.p) && o.p > 0 && !isStale(o, now, hours)).sort((a, b) => a.p - b.p)[0] || null;
}

// Purchase actions need both a current offer and a verified partner link. Keep
// this separate from price comparisons, which may also show an unlinked offer.
export function partnerOffer(product, shop = null, now = Date.now(), hours = STALE_HOURS_DEFAULT) {
  return offerFor({ o: (product?.o || []).filter((offer) => offer.e === true && partnerUrl(offer.g)) }, shop, now, hours);
}

const SHOP_PLACEMENTS = new Set(["product_primary", "product_offer", "product_sticky", "compare", "calculator", "shopping_list", "watch", "listing_extra"]);
export function shopClickParams(shop, placement) {
  const params = {};
  if (typeof shop === "string" && /^[a-z0-9][a-z0-9_-]{0,80}$/.test(shop)) params.shop = shop;
  if (SHOP_PLACEMENTS.has(placement)) params.placement = placement;
  return params;
}

// Recompute all price-derived fields together: a build-time low price cannot survive
// after its offer expires while another (more expensive) shop remains current.
export function liveProductRow(product, now = Date.now(), hours = STALE_HOURS_DEFAULT) {
  const p = product || {};
  const offers = (Array.isArray(p.o) ? p.o : []).filter((o) => o.a === "in_stock"
    && Number.isSafeInteger(o.p) && o.p > 0 && !isStale(o, now, hours));
  const m = offers.length ? Math.min(...offers.map((o) => o.p)) : null;
  return { ...p, n: new Set(offers.map((o) => o.s)).size, f: !!offers.length, m, u: m ? unitPriceH(m, p.z) : null };
}

// Filter before paginating, using today's eligible prices throughout. Returning
// the whole result lets the UI reveal more pages without losing the selection.
export function listingResults(rows, filters = {}, now = Date.now(), hours = STALE_HOURS_DEFAULT) {
  const result = rows.map((row) => liveProductRow(row, now, hours)).filter((row) =>
    (!filters.b || row.b === filters.b) && (!filters.l || row.ls === filters.l) && (!filters.f || row.f));
  if (filters.s === "u") result.sort((a, b) => (a.u ?? Infinity) - (b.u ?? Infinity));
  else if (filters.s === "p") result.sort((a, b) => (a.m ?? Infinity) - (b.m ?? Infinity));
  else result.sort((a, b) => b.n - a.n || (a.u ?? Infinity) - (b.u ?? Infinity));
  return result;
}

export function calculatorProductValues(product, now = Date.now(), hours = STALE_HOURS_DEFAULT) {
  const p = liveProductRow(product, now, hours);
  return { price: p.m !== null ? (p.m / 100).toFixed(2) : "", pack: p.z?.unit === "g" && Number.isFinite(p.z.total) && p.z.total > 0 ? String(p.z.total) : "" };
}

// Published shipping tariffs are indicative: packing, dimensions and the final
// basket can change the charge. They must never become an exact comparison total.
export function shippingSourceUrl(value) {
  try {
    const url = new URL(value);
    return url.protocol === "https:" && !url.username && !url.password && !url.port ? url.href : null;
  } catch { return null; }
}

export function shippingFor(shipping, goodsH, weightG, title = "") {
  if (shipping && typeof shipping === "object" && ("methods" in shipping || !Number.isFinite(shipping.priceH))) {
    const amount = (value) => Number.isFinite(value) && value >= 0;
    const goodsKnown = amount(goodsH), weightKnown = amount(weightG);
    const pricingGoods = goodsKnown ? goodsH : amount(shipping.minOrderH) ? shipping.minOrderH : 0;
    const sourceUrl = shippingSourceUrl(shipping.sourceUrl);
    const verified = validDate(shipping.verified) ? shipping.verified : null;
    const provenance = { ...(sourceUrl ? { sourceUrl } : {}), ...(verified ? { verified } : {}),
      ...(amount(shipping.minOrderH) ? { minOrderH: shipping.minOrderH } : {}) };
    const note = (...parts) => [...parts, shipping.note].filter((part) => typeof part === "string" && part.trim()).join("; ");
    const unknown = (reason) => ({ known: false, h: null, fromH: null, note: note(reason), ...provenance });
    if (!verified || !Array.isArray(shipping.methods)) return unknown("dopravu ověřte v obchodě");
    if (goodsKnown && amount(shipping.minOrderH) && goodsH < shipping.minOrderH) {
      return unknown("minimální objednávka je " + czk(shipping.minOrderH));
    }
    if (shipping.excludedTitlePattern) {
      try {
        if (new RegExp(shipping.excludedTitlePattern, "i").test(String(title))) {
          return unknown(shipping.excludedNote || "speciální dopravu tohoto zboží ověřte v obchodě");
        }
      } catch { return unknown("podmínky dopravy ověřte v obchodě"); }
    }
    let best = null, freeOption = null;
    for (const method of shipping.methods) {
      if (!method || typeof method !== "object") continue;
      if ((amount(method.minGoodsH) && pricingGoods < method.minGoodsH)
        || (amount(method.maxGoodsH) && pricingGoods > method.maxGoodsH)) continue;
      if (weightKnown && ((amount(method.minWeightG) && weightG < method.minWeightG)
        || (amount(method.maxWeightG) && weightG >= method.maxWeightG))) continue;
      if (amount(method.freeFromH) && (!freeOption || method.freeFromH < freeOption.freeFromH)) freeOption = method;
      const free = goodsKnown && amount(method.freeFromH)
        && (method.freeAbove ? goodsH > method.freeFromH : goodsH >= method.freeFromH);
      // Some merchants publish only their free-shipping threshold, not a base rate.
      if (!free && !amount(method.priceH)) continue;
      let price = free ? 0 : method.priceH;
      if (weightKnown && Array.isArray(method.surcharges)) {
        price += method.surcharges.reduce((highest, surcharge) => surcharge
          && amount(surcharge.aboveG) && weightG >= surcharge.aboveG && amount(surcharge.priceH)
          ? Math.max(highest, surcharge.priceH) : highest, 0);
      }
      if (!best || price < best.price) best = { method, price };
    }
    if (!best) return { ...unknown("dopravu pro tento nákup ověřte v obchodě"),
      ...(freeOption ? { freeFromH: freeOption.freeFromH, freeAbove: !!freeOption.freeAbove } : {}) };
    const { method, price } = best;
    const weightLimit = amount(method.maxWeightG)
      ? "balík do " + (method.maxWeightG / 1000).toLocaleString("cs-CZ") + " kg včetně obalu" : "";
    return {
      known: false, h: null, fromH: price,
      note: note(method.label, weightLimit, !weightKnown ? "hmotnost nákupu neznáme" : "", method.note),
      ...(typeof method.label === "string" ? { label: method.label } : {}),
      ...(amount(method.freeFromH) ? { freeFromH: method.freeFromH, freeAbove: !!method.freeAbove } : {}),
      ...(amount(method.maxWeightG) ? { maxWeightG: method.maxWeightG } : {}),
      ...provenance,
    };
  }
  // Keep the legacy verified, exact-price shape working for existing consumers.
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
  const titles = valid.map((it) => products[it.slug]?.t || "").join(" ");
  for (const [sid, shop] of Object.entries(shops)) {
    let goods = 0, missing = [], oldest = null, weight = 0, weightKnown = true;
    for (const it of valid) {
      const p = products[it.slug];
      const o = offerFor(p, sid, now, staleHours);
      if (!o) { missing.push(it.slug); continue; }
      goods += o.p * it.qty;
      const at = Date.parse(o.at);
      oldest = oldest === null ? at : Math.min(oldest, at);
      if (p.z && p.z.unit === "g" && Number.isFinite(p.z.total)) weight += p.z.total * it.qty; else weightKnown = false;
    }
    const complete = valid.length > 0 && missing.length === 0;
    const ship = complete ? shippingFor(shop.shipping, goods, weightKnown ? weight : null, titles) : { known: false, h: null, note: "" };
    res.push({ shop: sid, name: shop.name, complete, missing, goodsH: complete ? goods : null, shipping: ship,
               totalH: complete && ship.known ? goods + ship.h : null,
               totalFromH: complete && Number.isFinite(ship.fromH) ? goods + ship.fromH : null, oldest });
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
  if (!(g > 0) || !(d > 0) || !Number.isFinite(g + d) || !validDate(opened) || !Number.isFinite(t)) return null;
  const days = Math.floor(g / d);
  const runOut = new Date(t + days * 86400e3);
  const orderBy = new Date(runOut.getTime() - r * 86400e3);
  if (!Number.isFinite(runOut.getTime()) || !Number.isFinite(orderBy.getTime())) return null;
  const iso = (x) => x.toISOString().slice(0, 10);
  return { days, runOut: iso(runOut), orderBy: iso(orderBy) };
}

const icsEsc = (s) => String(s).replace(/\\/g, "\\\\").replace(/;/g, "\\;").replace(/,/g, "\\,").replace(/[\r\n]+/g, " ");

export function icsEvent({ date, title, description = "", uid }) {
  if (!validDate(date)) throw new Error("Neplatné datum připomínky.");
  const d = date.replace(/-/g, "");
  const next = new Date(Date.parse(date + "T00:00:00Z") + 86400e3).toISOString().slice(0, 10).replace(/-/g, "");
  const stamp = new Date().toISOString().replace(/[-:]/g, "").replace(/\.\d+Z$/, "Z");
  return ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//zviratkum.cz//zasoby//CS", "CALSCALE:GREGORIAN", "BEGIN:VEVENT",
    `UID:${icsEsc(uid || d + "@zviratkum.cz")}`, `DTSTAMP:${stamp}`, `DTSTART;VALUE=DATE:${d}`, `DTEND;VALUE=DATE:${next}`,
    `SUMMARY:${icsEsc(title)}`, `DESCRIPTION:${icsEsc(description)}`, "BEGIN:VALARM", "TRIGGER:PT9H", "ACTION:DISPLAY",
    `DESCRIPTION:${icsEsc(title)}`, "END:VALARM", "END:VEVENT", "END:VCALENDAR", ""].map(foldIcs).join("\r\n");
}

function foldIcs(line) {
  // RFC 5545 folds at 75 UTF-8 bytes, not JS characters; never split a multibyte character.
  let out = "", n = 0;
  for (const c of line) {
    const bytes = new TextEncoder().encode(c).length;
    if (n + bytes > 75) { out += "\r\n "; n = 1; }
    out += c; n += bytes;
  }
  return out;
}

export function validDate(value) {
  if (typeof value !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(value) || +value.slice(0, 4) < 1900 || +value.slice(0, 4) > 2199) return false;
  const t = Date.parse(value + "T00:00:00Z");
  return Number.isFinite(t) && new Date(t).toISOString().slice(0, 10) === value;
}

// ---- local data: one versioned object in localStorage; import validates strictly (untrusted file)
export const STORE_KEY = "zv-data-v1";
export const DATA_VERSION = 2;
export const MAX_IMPORT_BYTES = 2_000_000;
export const DATA_LIMITS = { pets: 12, list: 100, compare: 4, expenses: 2000, diary: 1000, watch: 100, notes: 1000, checklists: 30 };
export const EXPENSE_CATEGORIES = { krmivo: "Krmivo a pamlsky", vybava: "Výbava", hygiena: "Hygiena a stelivo", veterina: "Veterinář", sluzby: "Služby", ostatni: "Ostatní" };
export const SPECIES = ["pes", "kocka", "hlodavci", "ptaci", "ryby", "teraristika"];
export const STAGES = ["mlady", "dospely", "senior"];
const SLUG = /^[a-z0-9-]{1,90}$/;

export function emptyData() { return { v: DATA_VERSION, list: [], compare: [], pets: [], expenses: [], diary: [], watch: [], notes: [], checklists: [], compareDailyG: null }; }

const str = (x, n) => (typeof x === "string" ? x.replace(/[\u0000-\u001f<>]/g, "").trim().slice(0, n) : "");
const num = (x, lo, hi) => { if (x === null || x === undefined || x === "" || typeof x === "boolean" || typeof x === "object") return null; const n = Number(x); return Number.isFinite(n) && n >= lo && n <= hi ? n : null; };
const int = (x, lo, hi) => { const n = num(x, lo, hi); return Number.isInteger(n) ? n : null; };
const slug = (x) => typeof x === "string" && SLUG.test(x) ? x : null;
const idOf = (x, fallback) => str(x, 64).replace(/[^a-z0-9_-]/gi, "") || fallback;
const records = (d, key) => Array.isArray(d[key]) ? d[key] : [];
const uniqueId = (id, rows) => { let candidate = id, n = 1; while (rows.some((x) => x.id === candidate)) candidate = `${id.slice(0, 48)}_${n++}`; return candidate; };

export function parseMoney(value) {
  if (typeof value !== "string" && typeof value !== "number") return null;
  const s = String(value).trim().replace(/\s/g, "").replace(",", ".");
  if (!/^\d{1,7}(?:\.\d{1,2})?$/.test(s)) return null;
  const [whole, fraction = ""] = s.split(".");
  const h = Number(whole) * 100 + Number(fraction.padEnd(2, "0"));
  return h > 0 && h <= 100_000_000 ? h : null;
}

export function sanitizeData(d) {
  const out = emptyData();
  if (!d || typeof d !== "object" || ![1, DATA_VERSION].includes(d.v)) return out;
  const pets = records(d, "pets").slice(0, DATA_LIMITS.pets);
  for (const [i, p] of pets.entries()) {
    if (!p || typeof p !== "object") continue;
    let id = idOf(p.id, `pet${i}`);
    while (out.pets.some((x) => x.id === id)) id += "x";
    const products = (Array.isArray(p.products) ? p.products : []).slice(0, 100).map((x) => ({
      slug: slug(x && x.slug), dailyG: num(x && x.dailyG, 0.1, 5000), opened: validDate(x && x.opened) ? x.opened : null,
      packG: num(x && x.packG, 1, 100000), reserveDays: num(x && x.reserveDays, 0, 60) ?? 3 })).filter((x) => x.slug);
    out.pets.push({ id, nick: str(p.nick, 40), species: SPECIES.includes(p.species) ? p.species : null,
      stage: STAGES.includes(p.stage) ? p.stage : null, weightKg: num(p.weightKg, 0.01, 150), budgetH: num(p.budgetH, 0, 10_000_000), products });
  }
  const list = records(d, "list").slice(0, DATA_LIMITS.list);
  for (const it of list) {
    if (!it || !slug(it.slug)) continue;
    const qty = num(it.qty, 1, 99);
    const pet = typeof it.pet === "string" && out.pets.some((p) => p.id === it.pet) ? it.pet : null;
    if (qty && !out.list.some((x) => x.slug === it.slug)) out.list.push({ slug: it.slug, qty: Math.floor(qty), pet });
  }
  out.compare = [...new Set(records(d, "compare").filter((s) => slug(s)))].slice(0, 4);
  const petRef = (p) => typeof p === "string" && out.pets.some((x) => x.id === p) ? p : null;
  for (const [i, e] of records(d, "expenses").slice(0, DATA_LIMITS.expenses).entries()) {
    if (!e || !validDate(e.date) || !int(e.amountH, 1, 100_000_000)) continue;
    out.expenses.push({ id: uniqueId(idOf(e.id, `expense${i}`), out.expenses), date: e.date, amountH: int(e.amountH, 1, 100_000_000), pet: petRef(e.pet),
      title: str(e.title, 120), category: Object.hasOwn(EXPENSE_CATEGORIES, e.category) ? e.category : "ostatni" });
  }
  for (const [i, e] of records(d, "diary").slice(0, DATA_LIMITS.diary).entries()) {
    if (!e || !validDate(e.date) || !str(e.title, 120)) continue;
    out.diary.push({ id: uniqueId(idOf(e.id, `diary${i}`), out.diary), date: e.date, title: str(e.title, 120), note: str(e.note, 2000), pet: petRef(e.pet), done: e.done === true });
  }
  for (const w of records(d, "watch").slice(0, DATA_LIMITS.watch)) {
    if (!w || !slug(w.slug) || out.watch.some((x) => x.slug === w.slug)) continue;
    out.watch.push({ slug: w.slug, targetH: int(w.targetH, 1, 100_000_000), stock: w.stock !== false });
  }
  for (const [i, n] of records(d, "notes").slice(0, DATA_LIMITS.notes).entries()) {
    if (!n || !slug(n.slug) || !validDate(n.date) || !str(n.text, 2000)) continue;
    out.notes.push({ id: uniqueId(idOf(n.id, `note${i}`), out.notes), slug: n.slug, pet: petRef(n.pet), date: n.date,
      text: str(n.text, 2000), again: ["ano", "ne", "nevim"].includes(n.again) ? n.again : "nevim" });
  }
  out.compareDailyG = num(d.compareDailyG, 0.1, 5000);
  for (const c of records(d, "checklists").slice(0, DATA_LIMITS.checklists)) if (c && slug(c.key) && Array.isArray(c.items) && !out.checklists.some((x) => x.key === c.key)) {
    const notes = {};
    if (c.notes && typeof c.notes === "object" && !Array.isArray(c.notes)) for (const [key, value] of Object.entries(c.notes).slice(0, 100)) if (slug(key) && str(value, 240)) Object.defineProperty(notes, key, { value: str(value, 240), enumerable: true });
    out.checklists.push({ key: c.key, items: [...new Set(c.items.filter((x) => slug(x)))].slice(0, 100), notes });
  }
  return out;
}

export function exportData(d) { return JSON.stringify({ ...sanitizeData(d), exported: new Date().toISOString().slice(0, 10) }, null, 1); }

export function importData(text) {
  if (typeof text !== "string" || !text.length || new TextEncoder().encode(text).length > MAX_IMPORT_BYTES) throw new Error("Soubor je příliš velký nebo prázdný (nejvýš 2 MB).");
  let d;
  try { d = JSON.parse(text); } catch { throw new Error("Soubor není platný export ze Zvířátkům."); }
  if (!d || ![1, DATA_VERSION].includes(d.v) || !Array.isArray(d.list) || !Array.isArray(d.pets)) throw new Error("Soubor není podporovaný export ze Zvířátkům.");
  for (const [key, limit] of Object.entries(DATA_LIMITS)) if (records(d, key).length > (key === "compare" ? 100 : limit)) throw new Error(`Export obsahuje příliš mnoho záznamů (${key}). Stávající data zůstala zachována.`);
  return sanitizeData(d);
}

// Additive import: preserve current records, clone conflicting IDs and remap their pet references.
export function mergeData(current, incoming) {
  const a = sanitizeData(current), b = sanitizeData(incoming), mapped = Object.create(null);
  const identicalImport = (x, y) => (x.id === y.id || x.id.startsWith(y.id.slice(0, 48) + "_import")) && JSON.stringify({ ...x, id: "" }) === JSON.stringify({ ...y, id: "" });
  for (const p of b.pets) {
    const same = a.pets.find((x) => identicalImport(x, p));
    if (same) { mapped[p.id] = same.id; continue; }
    let id = p.id, n = 1;
    while (a.pets.some((x) => x.id === id)) id = `${p.id.slice(0, 48)}_import${n++}`;
    mapped[p.id] = id; a.pets.push({ ...p, id });
  }
  const withPet = (x) => ({ ...x, pet: mapped[x.pet] || null });
  for (const item of b.list.map(withPet)) {
    const old = a.list.find((x) => x.slug === item.slug);
    if (!old) a.list.push(item); else { old.qty = Math.max(old.qty, item.qty); old.pet ||= item.pet; }
  }
  a.compare = [...new Set([...a.compare, ...b.compare])].slice(0, 4);
  for (const key of ["expenses", "diary", "notes"]) for (const row of b[key].map(withPet)) {
    if (a[key].some((x) => identicalImport(x, row))) continue;
    let id = row.id, n = 1;
    while (a[key].some((x) => x.id === id)) id = `${row.id.slice(0, 48)}_import${n++}`;
    a[key].push({ ...row, id });
  }
  for (const w of b.watch) if (!a.watch.some((x) => x.slug === w.slug)) a.watch.push(w);
  for (const c of b.checklists) { const old = a.checklists.find((x) => x.key === c.key); if (old) { old.items = [...new Set([...old.items, ...c.items])]; old.notes = { ...c.notes, ...old.notes }; } else a.checklists.push(c); }
  a.compareDailyG ??= b.compareDailyG;
  for (const [key, limit] of Object.entries(DATA_LIMITS)) if (a[key].length > limit) throw new Error(`Po spojení by bylo příliš mnoho záznamů (${key}). Nic jsme nezměnili.`);
  return sanitizeData(a);
}

export function expenseTotals(data, month) {
  const rows = sanitizeData(data).expenses.filter((e) => e.date.slice(0, 7) === month);
  const byPet = Object.create(null), byCategory = Object.create(null);
  for (const e of rows) { byPet[e.pet || "unassigned"] = (byPet[e.pet || "unassigned"] || 0) + e.amountH; byCategory[e.category] = (byCategory[e.category] || 0) + e.amountH; }
  return { totalH: rows.reduce((sum, e) => sum + e.amountH, 0), byPet, byCategory, rows };
}

export function watchStatus(rule, product, now = Date.now(), hours = STALE_HOURS_DEFAULT) {
  if (!product) return { state: "missing", ready: false, offer: null };
  const offer = offerFor(product, null, now, hours);
  if (!offer) return { state: "unavailable", ready: false, offer: null };
  const priceMet = rule.targetH !== null && rule.targetH !== undefined && offer.p <= rule.targetH;
  return { state: priceMet ? "target" : rule.targetH ? "above" : "available", ready: rule.targetH ? priceMet : rule.stock === true, offer };
}

export function normalizeGtin(value) {
  if (typeof value !== "string") return null;
  const s = value.trim().replace(/[\s-]/g, "");
  if (!/^(?:\d{8}|\d{12}|\d{13}|\d{14})$/.test(s) || /^0+$/.test(s)) return null;
  let sum = 0;
  for (let i = s.length - 2, weight = 3; i >= 0; i--, weight = weight === 3 ? 1 : 3) sum += Number(s[i]) * weight;
  return (10 - sum % 10) % 10 === Number(s.at(-1)) ? s.padStart(14, "0") : null;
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
