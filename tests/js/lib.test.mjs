// node --test tests/js
import test from "node:test";
import assert from "node:assert/strict";
import * as L from "../../static/assets/lib.js";

const NOW = Date.parse("2026-12-06T12:00:00Z");
const AT = "2026-12-06T08:00:00Z";
const off = (s, p, a = "in_stock", at = AT) => ({ s, p, a, at, e: a === "in_stock", st: false });
const P = {
  brit: { s: "brit", z: { unit: "g", total: 3000, count: 1, each: 3000 }, o: [off("a", 50000), off("b", 47000)] },
  kaps: { s: "kaps", z: { unit: "g", total: 1020, count: 12, each: 85 }, o: [off("a", 20000), off("b", 21000, "out_of_stock")] },
  bowl: { s: "bowl", z: null, o: [off("a", 12900), off("b", 9900)] },
};

test("catalogue URLs invalidate old browser cache on a data-only build and stay stable within a build", () => {
  const previous = "2026-12-06T15:00:00+00:00", current = "2026-12-06T16:05:00+00:00";
  for (const path of ["/data/guide.json", "/data/p/0a.json", "/data/l/psi-granule.json", "/data/shops.json", "/data/meta.json", "/data/search.json", "/data/ean.json"]) {
    const url = new URL(L.catalogURL(path, current), "https://zviratkum.cz");
    assert.equal(url.origin, "https://zviratkum.cz");
    assert.equal(url.pathname, path, "query version keeps the static file path intact");
    assert.equal(url.searchParams.get("v"), current, "timestamp including timezone survives encoding");
    assert.notEqual(L.catalogURL(path, previous), L.catalogURL(path, current), "new catalogue build gets a new browser cache key");
  }
  assert.equal(L.catalogURL("/data/guide.json"), "/data/guide.json", "legacy HTML without build metadata still works");
  assert.throws(() => L.catalogURL("https://example.com/data/guide.json", current));
  assert.throws(() => L.catalogURL("/data/../private.json", current));
});

test("czk formatting", () => {
  assert.equal(L.czk(129990), "1 299,90 Kč");
  assert.equal(L.czk(20900), "209 Kč");
  assert.equal(L.czk(null), "neuvedeno");
});

test("feeding cost matches the Python formula and rejects bad input", () => {
  const r = L.feedingCost(49900, 3000, 60);
  assert.deepEqual([r.dayH, r.monthH, r.yearH, r.lastsDays], [998, 29940, 364270, 50]);
  assert.equal(r.packsMonth, 1);
  assert.equal(r.packsYear, 8);         // 21 900 g a year / 3 000 g = 7.3 -> 8 whole bags
  for (const a of [[0, 3000, 60], [49900, 0, 60], [49900, 3000, 0], [49900, 3000, -5], [NaN, 3000, 60], ["", 3000, 60]]) assert.equal(L.feedingCost(...a), null);
});

test("unit price", () => {
  assert.equal(L.unitPriceH(21900, { unit: "g", total: 1020 }), 21471);
  assert.equal(L.unitPriceH(1000, null), null);
  assert.equal(L.unitPriceH(0, { unit: "g", total: 1 }), null);
});

test("list: only shops with every item fresh and in stock are complete", () => {
  const shops = { a: { name: "A", shipping: null }, b: { name: "B", shipping: null } };
  const t = L.listTotals([{ slug: "brit", qty: 2 }, { slug: "kaps", qty: 1 }], P, shops, NOW);
  const a = t.shops.find((x) => x.shop === "a"), b = t.shops.find((x) => x.shop === "b");
  assert.equal(a.complete, true);
  assert.equal(a.goodsH, 120000);
  assert.equal(b.complete, false);           // kapsička is out of stock at B
  assert.deepEqual(b.missing, ["kaps"]);
  assert.equal(a.shipping.known, false);
  assert.equal(a.shipping.note, "dopravu ověřte v obchodě");
  assert.equal(t.cheapestFinal, null);       // unknown shipping -> never "the cheapest final purchase"
});

test("list: missing product and stale offer", () => {
  const shops = { a: { name: "A", shipping: null } };
  assert.equal(L.listTotals([{ slug: "gone", qty: 1 }], P, shops, NOW).shops[0].complete, false);
  const stale = { x: { s: "x", z: null, o: [off("a", 100, "in_stock", "2026-12-01T00:00:00Z")] } };
  assert.equal(L.listTotals([{ slug: "x", qty: 1 }], stale, shops, NOW, 72).shops[0].complete, false);
});

test("shipping: free-shipping threshold, weight limit, unknown", () => {
  const s = { priceH: 8900, freeFromH: 150000, maxWeightG: 20000, verified: "2026-12-06" };
  assert.deepEqual(L.shippingFor(s, 149999, 1000), { known: true, h: 8900, note: "" });
  assert.equal(L.shippingFor(s, 150000, 1000).h, 0);
  assert.equal(L.shippingFor(s, 150000, 25000).known, false);
  assert.equal(L.shippingFor(s, 150000, null).known, false);
  assert.equal(L.shippingFor({ priceH: 8900 }, 1, 1).known, false);   // not verified = unknown
  assert.equal(L.shippingFor(null, 1, 1).known, false);
  const shops = { a: { name: "A", shipping: s }, b: { name: "B", shipping: { priceH: 0, freeFromH: null, maxWeightG: null, verified: "2026-12-06" } } };
  const t = L.listTotals([{ slug: "bowl", qty: 1 }], P, shops, NOW);
  assert.equal(t.cheapestFinal, "b");                                  // 99 Kč + 0 < 129 Kč + 89 Kč (no weight -> A unknown)
});

const tariff = (methods, extra = {}) => ({ verified: "2026-12-06", sourceUrl: "https://www.example.cz/doprava/", methods, ...extra });

test("indicative shipping: use a carrier that can carry the product and leave room for packaging", () => {
  const s = tariff([
    { label: "Zásilkovna", priceH: 5900, maxWeightG: 5000 },
    { label: "PPL", priceH: 8900, maxWeightG: 30000 },
  ], { note: "Rozměrné zboží má vlastní tarif." });
  const light = L.shippingFor(s, 40000, 4900);
  assert.equal(light.fromH, 5900);
  assert.equal(light.known, false);
  assert.equal(light.h, null);
  assert.equal(L.shippingFor(s, 40000, 5000).fromH, 8900, "5 kg net weight needs a larger parcel allowance");
  const heavy = L.shippingFor(s, 40000, 15000);
  assert.equal(heavy.fromH, 8900, "15 kg food cannot use the 5 kg rate");
  assert.equal(heavy.label, "PPL");
  assert.equal(L.shippingFor(s, 40000, 30000).fromH, null);
  const unknownWeight = L.shippingFor(s, 40000, null);
  assert.equal(unknownWeight.fromH, 5900);
  assert.match(unknownWeight.note, /Zásilkovna.*5 kg.*obalu.*neznáme.*Rozměrné/);
  assert.equal(unknownWeight.sourceUrl, s.sourceUrl);
  assert.equal(unknownWeight.verified, "2026-12-06");
});

test("indicative shipping: price tiers, strict free threshold and parcel surcharges", () => {
  const tiers = tariff([
    { label: "Základní sazba", priceH: 7900, maxGoodsH: 99899 },
    { label: "Vyšší objednávka", priceH: 0, minGoodsH: 99900 },
  ]);
  assert.equal(L.shippingFor(tiers, 99899, 1000).fromH, 7900);
  assert.equal(L.shippingFor(tiers, 99900, 1000).fromH, 0);
  assert.equal(L.shippingFor(tiers, null, null).fromH, 7900, "unknown basket must not select a discounted order tier");
  assert.equal(L.shippingFor({ ...tiers, minOrderH: 99900 }, null, null).fromH, 0, "a published minimum order supplies the baseline tier");

  const strict = tariff([{ label: "PPL", priceH: 7900, freeFromH: 99900, freeAbove: true, maxWeightG: 31000,
    surcharges: [{ aboveG: 20000, priceH: 3000 }, { aboveG: 30000, priceH: 6000 }] }]);
  assert.equal(L.shippingFor(strict, 99900, 1000).fromH, 7900, "nad 999 Kč is strictly above the threshold");
  assert.equal(L.shippingFor(strict, 99901, 1000).fromH, 0);
  assert.equal(L.shippingFor(strict, 99901, 20000).fromH, 3000, "a weight surcharge still applies when the base rate is free");
  assert.equal(L.shippingFor(strict, 99901, 30000).fromH, 6000, "use the largest surcharge, not the sum of all bands");
  const inclusive = tariff([{ label: "PPL", priceH: 7900, freeFromH: 99900 }]);
  assert.equal(L.shippingFor(inclusive, 99900, 1000).fromH, 0);

  const weightTiers = tariff([
    { label: "Malý balík", priceH: 6900, maxWeightG: 10000 },
    { label: "Střední balík", priceH: 7900, minWeightG: 10000, maxWeightG: 15000 },
  ]);
  assert.equal(L.shippingFor(weightTiers, 40000, 9999).label, "Malý balík");
  assert.equal(L.shippingFor(weightTiers, 40000, 10000).label, "Střední balík");
  assert.equal(L.shippingFor(weightTiers, 40000, 15000).fromH, null);
});

test("indicative shipping: a free-only published tariff stays unknown below its threshold", () => {
  const s = tariff([{ label: "PPL", priceH: null, freeFromH: 129900, freeAbove: true, maxWeightG: 30000 }]);
  for (const goods of [null, 10000, 129900]) {
    const r = L.shippingFor(s, goods, 1000);
    assert.equal(r.fromH, null);
    assert.equal(r.freeFromH, 129900);
    assert.equal(r.freeAbove, true);
  }
  assert.equal(L.shippingFor(s, 129901, 1000).fromH, 0);
  assert.equal(L.shippingFor(s, 129901, 30000).fromH, null);
});

test("indicative shipping: minimum orders, special goods and unpublished prices preserve honest unknowns", () => {
  const s = tariff([{ label: "PPL", priceH: 7900 }], {
    minOrderH: 30000, excludedTitlePattern: "mražen|živé krmivo", note: "Přesnou cenu potvrdí obchod.",
  });
  const tooSmall = L.shippingFor(s, 29999, 1000);
  assert.equal(tooSmall.fromH, null);
  assert.match(tooSmall.note, /minimální objednávka.*300/);
  assert.equal(L.shippingFor(s, 30000, 1000).fromH, 7900);
  assert.equal(L.shippingFor(s, 30000, 1000, "MRAŽENÉ maso 1 kg").fromH, null);
  assert.equal(L.shippingFor(s, 30000, 1000, "Živé krmivo").fromH, null);
  assert.equal(L.shippingFor({ ...s, excludedTitlePattern: "[" }, 30000, 1000).fromH, null);
  for (const methods of [[], [{}], [{ priceH: -100 }], undefined]) {
    const r = L.shippingFor({ ...s, methods }, 30000, 1000);
    assert.equal(r.fromH, null);
    assert.match(r.note, /Přesnou cenu potvrdí obchod/);
    assert.equal(r.sourceUrl, s.sourceUrl);
    assert.equal(r.verified, s.verified);
  }
  assert.equal(L.shippingFor({ ...s, verified: undefined }, 30000, 1000).fromH, null);
  assert.equal(L.shippingFor(tariff([{ label: "První", priceH: 7900 }, { label: "Druhý", priceH: 7900 }]), 30000, 1000).label, "První");
});

test("list: indicative totals never become exact or the cheapest final purchase", () => {
  const s = tariff([{ label: "Zásilkovna", priceH: 5900, maxWeightG: 5000 }, { label: "PPL", priceH: 8900, maxWeightG: 30000 }]);
  const shops = { a: { name: "A", shipping: s }, b: { name: "B", shipping: s } };
  const t = L.listTotals([{ slug: "brit", qty: 5 }], P, shops, NOW);
  assert.equal(t.cheapestFinal, null);
  for (const r of t.shops) {
    assert.equal(r.shipping.fromH, 8900);
    assert.equal(r.totalFromH, r.goodsH + 8900);
    assert.equal(r.totalH, null);
    assert.equal(r.shipping.known, false);
  }
  const unknownWeight = L.listTotals([{ slug: "bowl", qty: 1 }], P, shops, NOW).shops[0];
  assert.equal(unknownWeight.shipping.fromH, 5900);
  assert.equal(unknownWeight.totalFromH, unknownWeight.goodsH + 5900);
  const free = L.listTotals([{ slug: "brit", qty: 1 }], P,
    { a: { name: "A", shipping: tariff([{ label: "PPL", priceH: 7900, freeFromH: 40000 }]) } }, NOW);
  assert.equal(free.shops[0].totalFromH, 50000, "zero is a valid indicative shipping price");
  assert.equal(free.cheapestFinal, null);
  const incomplete = L.listTotals([{ slug: "kaps", qty: 1 }], P, shops, NOW).shops.find((r) => r.shop === "b");
  assert.equal(incomplete.totalFromH, null);

  const titled = { ...P, brit: { ...P.brit, t: "Mražené maso 3 kg" } };
  const excluded = L.listTotals([{ slug: "kaps", qty: 1 }, { slug: "brit", qty: 1 }], titled,
    { a: { name: "A", shipping: { ...s, excludedTitlePattern: "mražen" } } }, NOW);
  assert.equal(excluded.shops[0].shipping.fromH, null, "all product titles must reach the special-goods exclusion");
  assert.equal(excluded.shops[0].totalFromH, null);
});

test("shipping sources accept only HTTPS links without credentials", () => {
  assert.equal(L.shippingSourceUrl("https://www.example.cz/doprava/"), "https://www.example.cz/doprava/");
  for (const url of [null, "", "/doprava/", "javascript:alert(1)", "data:text/html,test", "http://example.cz/", "https://user:password@example.cz/"]) {
    assert.equal(L.shippingSourceUrl(url), null);
    const r = L.shippingFor(tariff([{ priceH: 7900 }], { sourceUrl: url }), 40000, 1000);
    assert.equal(r.sourceUrl, undefined);
  }
});

test("supply estimate + ics", () => {
  const e = L.supplyEstimate({ opened: "2026-12-01", packG: 3000, dailyG: 60, reserveDays: 3 });
  assert.deepEqual(e, { days: 50, runOut: "2027-01-20", orderBy: "2027-01-17" });
  assert.equal(L.supplyEstimate({ opened: "", packG: 3000, dailyG: 60 }), null);
  assert.equal(L.supplyEstimate({ opened: "2026-12-01", packG: 3000, dailyG: 0 }), null);
  const ics = L.icsEvent({ date: e.orderBy, title: "Objednat: Brit, 3 kg; test", description: "a\nb" });
  assert.match(ics, /DTSTART;VALUE=DATE:20270117/);
  assert.match(ics, /SUMMARY:Objednat: Brit\\, 3 kg\\; test/);
  assert.doesNotMatch(ics, /\nb/);
  assert.throws(() => L.icsEvent({ date: "17.1.2027", title: "x" }));
});

test("profile without registration: export, import, delete", () => {
  let d = L.emptyData();
  d = L.addToList(d, "brit", 2);
  d.pets.push({ id: "p1", nick: "Micka", species: "kocka", stage: "dospely", weightKg: 4, budgetH: 80000, products: [{ slug: "kaps", dailyG: 85, opened: "2026-12-01", packG: 1020, reserveDays: 2 }] });
  const back = L.importData(L.exportData(d));
  assert.equal(back.list[0].qty, 2);
  assert.equal(back.pets[0].nick, "Micka");
  assert.equal(back.pets[0].products[0].dailyG, 85);
  assert.deepEqual(L.sanitizeData(null), L.emptyData());
});

test("import rejects foreign or hostile files", () => {
  assert.throws(() => L.importData("not json"));
  assert.throws(() => L.importData(JSON.stringify({ v: 2 })));
  assert.throws(() => L.importData("x".repeat(300000)));
  const d = L.importData(JSON.stringify({ v: 1, list: [{ slug: "../../etc", qty: 1 }, { slug: "ok-slug", qty: 1e9 }, { slug: "ok", qty: 3 }],
    pets: [{ nick: "<img src=x onerror=alert(1)>", species: "drak", products: [] }], compare: ["a", "b", "c", "d", "e"] }));
  assert.deepEqual(d.list, [{ slug: "ok", qty: 3, pet: null }]);
  assert.doesNotMatch(d.pets[0].nick, /[<>]/);
  assert.equal(d.pets[0].species, null);
  assert.equal(d.compare.length, 4);
});

test("compare holds at most four", () => {
  let d = L.emptyData();
  for (const s of ["a", "b", "c", "d"]) d = L.toggleCompare(d, s).data;
  assert.equal(L.toggleCompare(d, "e").ok, false);
  assert.equal(L.toggleCompare(d, "a").data.compare.length, 3);
});

test("guide: rules with reasons, no score, no vet diets", () => {
  const rows = [
    { s: "a", f: true, sp: "pes", c: "granule", ft: "kompletni", ls: "dospely", ds: "male", vd: false, u: 15000, ul: "kg", n: 2 },
    { s: "b", f: true, sp: "pes", c: "granule", ft: "kompletni", ls: null, ds: null, vd: false, u: null, ul: null, n: 1 },
    { s: "c", f: true, sp: "pes", c: "granule", ft: "kompletni", ls: "dospely", ds: "male", vd: true, u: 10000, ul: "kg", n: 3 },
    { s: "d", f: true, sp: "pes", c: "granule", ft: "kompletni", ls: "senior", ds: "male", vd: false, u: 9000, ul: "kg", n: 1 },
  ];
  const r = L.guide(rows, { species: "pes", kind: "granule", stage: "dospely", size: "male", maxUnitH: 20000, complete: true });
  assert.deepEqual(r.items.map((x) => x.row.s), ["a", "b"]);
  assert.ok(r.items[0].ok.includes("odpovídá fázi života"));
  assert.ok(r.items[1].lim.includes("fázi života obchod neuvádí"));
  assert.ok(!JSON.stringify(r).match(/%|skóre/));
  assert.equal(L.guide(rows, { species: "kocka", kind: "granule" }).total, 0);
});

test("v1 exports migrate without dropping pets, list quantities or stock settings", () => {
  const legacy = { v: 1, list: [{ slug: "brit", qty: 3, pet: "p1" }], compare: ["brit"], pets: [{ id: "p1", nick: "Max", species: "pes", stage: "dospely", weightKg: 20, budgetH: null, products: [{ slug: "brit", dailyG: 200, opened: "2026-12-01", packG: 3000, reserveDays: 4 }] }] };
  const migrated = L.importData(JSON.stringify(legacy));
  assert.equal(migrated.v, 2);
  assert.equal(migrated.list[0].qty, 3);
  assert.equal(migrated.pets[0].products[0].reserveDays, 4);
  assert.equal(migrated.pets[0].budgetH, null);
  assert.deepEqual(migrated.expenses, []);
  assert.deepEqual(L.importData(L.exportData(migrated)), migrated);
});

test("additive import of a legacy backup preserves new private tool records", () => {
  const current = L.emptyData();
  current.pets = [{ id: "p1", nick: "Max", species: "pes", products: [] }];
  current.list = [{ slug: "brit", qty: 3, pet: "p1" }];
  current.expenses = [{ id: "ex1", date: "2026-12-04", amountH: 99900, category: "krmivo", title: "Granule", pet: "p1" }];
  current.diary = [{ id: "d1", date: "2026-12-09", title: "Salon", note: "Moje poznámka", pet: "p1", done: false }];
  current.watch = [{ slug: "brit", targetH: 45000, stock: true }];
  current.notes = [{ id: "n1", slug: "brit", date: "2026-12-05", text: "Malé balení se osvědčilo", pet: "p1", again: "ano" }];
  current.checklists = [{ key: "pro-psa", items: ["misky"], notes: { misky: "Dvě misky" } }];
  const imported = L.importData(JSON.stringify({ v: 1, list: [{ slug: "kaps", qty: 1 }], pets: [], compare: [] }));
  const merged = L.mergeData(current, imported);
  assert.equal(merged.list.length, 2);
  for (const key of ["expenses", "diary", "watch", "notes", "checklists"]) assert.deepEqual(merged[key], L.sanitizeData(current)[key]);
  assert.deepEqual(L.importData(L.exportData(merged)), merged);
  assert.deepEqual(L.mergeData(merged, imported), merged);
});

test("conflicting imported IDs preserve both records and remap pet assignments", () => {
  const a = L.emptyData(), b = L.emptyData();
  a.pets = [{ id: "pet", nick: "Max", species: "pes", products: [] }];
  b.pets = [{ id: "pet", nick: "Micka", species: "kocka", products: [] }];
  a.expenses = [{ id: "one", date: "2026-12-01", amountH: 10000, category: "krmivo", pet: "pet" }];
  b.expenses = [{ id: "one", date: "2026-12-02", amountH: 20000, category: "krmivo", pet: "pet" }];
  const m = L.mergeData(a, b);
  assert.equal(m.pets.length, 2);
  assert.equal(m.expenses.length, 2);
  assert.notEqual(m.pets[0].id, m.pets[1].id);
  assert.equal(m.expenses[1].pet, m.pets[1].id);
  assert.notEqual(m.expenses[0].id, m.expenses[1].id);
  assert.deepEqual(L.mergeData(m, b), m);
});

test("money input stays in integer halere and rejects ambiguous or invalid inputs", () => {
  assert.equal(L.parseMoney("1 249,90"), 124990);
  assert.equal(L.parseMoney("0.10"), 10);
  assert.equal(L.parseMoney("1000"), 100000);
  for (const value of ["", "-1", "0", "NaN", "1e4", "1.001", "12,3,4", null, {}, "1000001"]) assert.equal(L.parseMoney(value), null);
});

test("monthly expenses count shared expenses once and keep separate pet totals", () => {
  const d = L.emptyData();
  d.pets = [{ id: "p1", products: [] }, { id: "p2", products: [] }];
  d.expenses = [
    { id: "1", date: "2026-12-01", amountH: 10001, category: "krmivo", pet: "p1" },
    { id: "2", date: "2026-12-02", amountH: 20002, category: "krmivo", pet: "p2" },
    { id: "3", date: "2026-12-03", amountH: 30003, category: "hygiena", pet: null },
    { id: "4", date: "2026-11-30", amountH: 90000, category: "krmivo", pet: "p1" },
  ];
  const t = L.expenseTotals(d, "2026-12");
  assert.equal(t.totalH, 60006);
  assert.equal(t.byPet.p1, 10001);
  assert.equal(t.byPet.p2, 20002);
  assert.equal(t.byPet.unassigned, 30003);
  assert.equal(t.byCategory.krmivo, 30003);
  assert.equal(L.expenseTotals(d, "2027-01").totalH, 0);
});

test("sanitizer rejects invalid dates, malicious markup, negative amounts and unsafe targets", () => {
  const d = L.emptyData();
  d.pets = [{ id: "constructor", nick: '<svg onload="alert(1)">', products: [] }];
  d.list = [{ qty: 1 }, { slug: "../../bad", qty: 1 }];
  d.expenses = [{ id: "ok", date: "2026-12-06", amountH: 100, pet: "constructor" }, { id: "bad", date: "2026-02-31", amountH: 100 }, { id: "negative", date: "2026-12-06", amountH: -1 }];
  d.diary = [{ id: "diary", date: "2026-12-09", title: '<script>alert(1)</script>', note: "x\r\nBEGIN:VEVENT" }];
  d.watch = [{ slug: "brit", targetH: -1 }, { slug: "../../bad", targetH: 100 }];
  d.notes = [{ id: "note", slug: "brit", date: "2026-12-06", text: '<img src=x onerror=alert(1)>', again: "bad" }];
  const s = L.sanitizeData(d);
  assert.equal(s.expenses.length, 1);
  assert.equal(s.list.length, 0);
  assert.equal(s.watch.length, 1);
  assert.equal(s.watch[0].targetH, null);
  assert.doesNotMatch(s.notes[0].text, /[<>]/);
  assert.doesNotMatch(s.diary[0].title, /[<>]/);
  assert.equal(L.expenseTotals(s, "2026-12").byPet.constructor, 100);
});

test("dates and calendar output reject impossible days and fold Czech UTF-8 safely", () => {
  for (const date of ["2026-02-29", "2026-04-31", "2026-13-01", "2026-00-01", "2026-1-01", "not-a-date"]) {
    assert.equal(L.validDate(date), false);
    assert.throws(() => L.icsEvent({ date, title: "Termín" }));
  }
  assert.equal(L.validDate("2028-02-29"), true);
  assert.equal(L.supplyEstimate({ opened: "2026-02-31", packG: 1000, dailyG: 50 }), null);
  const title = "Připomenout návštěvu salonu pro zvířátko ".repeat(4);
  const ics = L.icsEvent({ date: "2026-12-31", title, description: "text\r\nEND:VEVENT\r\nBEGIN:VEVENT" });
  assert.match(ics, /DTEND;VALUE=DATE:20270101/);
  assert.equal(ics.split("\r\nBEGIN:VEVENT").length, 2);
  assert.ok(ics.split("\r\n").every((line) => new TextEncoder().encode(line).length <= 75));
  assert.ok(ics.replace(/\r\n /g, "").includes(title));
});

test("GTIN validation normalizes EAN and UPC and rejects a bad checksum", () => {
  assert.equal(L.normalizeGtin("4006381333931"), "04006381333931");
  assert.equal(L.normalizeGtin("96385074"), "00000096385074");
  assert.equal(L.normalizeGtin("036000291452"), "00036000291452");
  assert.equal(L.normalizeGtin("04006381333931"), "04006381333931");
  for (const value of ["4006381333932", "123", "0000000000000", "https://bad.example/", null, "<img>"]) assert.equal(L.normalizeGtin(value), null);
});

test("merchant links only accept expected CJ click hosts and this site's publisher ID", () => {
  const url = "https://www.anrdoezrs.net/click-101951839-1234567?url=https%3A%2F%2Fexample.cz%2Fprodukt";
  assert.equal(L.cjUrl(url), url);
  for (const bad of ["javascript:alert(1)", "https://evil.example/click-101951839-123", "https://www.anrdoezrs.net.evil.example/click-101951839-123", "https://www.anrdoezrs.net/click-999-123", "http://www.anrdoezrs.net/click-101951839-123", "https://x@www.anrdoezrs.net/click-101951839-123", "https://www.anrdoezrs.net/click-101951839-123abc"]) assert.equal(L.cjUrl(bad), null);
});

test("purchase actions skip unapproved, stale, unavailable and invalid partner links", () => {
  const link = "https://www.anrdoezrs.net/click-101951839-1234567";
  const current = { ...off("current", 50000), g: link };
  const product = { o: [
    { ...off("old", 5000, "in_stock", "2026-12-01T12:00:00Z"), g: link },
    { ...off("unapproved", 6000), e: false, g: link },
    { ...off("foreign", 7000), g: "https://www.anrdoezrs.net/click-999-1234567" },
    { ...off("unavailable", 8000, "out_of_stock"), g: link },
    { ...off("invalid", -100), g: link }, current,
  ] };
  assert.equal(L.partnerOffer(product, null, NOW), current);
  assert.equal(L.partnerOffer(product, "foreign", NOW), null);
  assert.equal(L.partnerOffer(product, null, NOW + 73 * 3600000), null);
  assert.equal(L.partnerOffer(null, null, NOW), null);
});

test("shop events expose only the public shop key and an allowlisted placement", () => {
  assert.deepEqual(L.shopClickParams("super-zoo", "product_primary"), { shop: "super-zoo", placement: "product_primary" });
  assert.deepEqual(L.shopClickParams("micka@example.cz", "Pet Micka, 4 kg"), {});
  assert.deepEqual(L.shopClickParams("shop", "https://example.cz/?query=personal"), { shop: "shop" });
  assert.deepEqual(L.shopClickParams(null, "calculator"), { placement: "calculator" });
});

test("filters keep every matching product across batches and sort on fresh prices", () => {
  const rows = Array.from({ length: 157 }, (_, i) => ({
    s: "product-" + i, b: i < 145 ? "Brand" : "Other", ls: "dospely", z: { unit: "g", total: 1000 },
    o: [off("old", 100, "in_stock", "2026-12-01T12:00:00Z"), off("current", (157 - i) * 100)],
  }));
  rows.push({ s: "expired", b: "Brand", ls: "dospely", o: [off("old", 100, "in_stock", "2026-12-01T12:00:00Z")] });
  const filters = { b: "Brand", l: "dospely", s: "p", f: "1" };
  const result = L.listingResults(rows, filters, NOW);
  assert.equal(result.length, 145, "no hidden cap at 120 products");
  const batches = Array.from({ length: Math.ceil(result.length / 24) }, (_, index) => result.slice(index * 24, (index + 1) * 24));
  assert.equal(new Set(batches.flat().map((row) => row.s)).size, 145);
  assert.equal(result[0].s, "product-144");
  assert.equal(result[0].m, 1300, "expired low prices cannot affect ordering");
  assert.deepEqual(filters, { b: "Brand", l: "dospely", s: "p", f: "1" }, "paging does not consume filters");
  assert.equal(rows[0].m, undefined, "catalogue input remains unchanged");
  assert.equal(L.listingResults(rows, filters, NOW + 73 * 3600000).length, 0);
});

test("watch readiness needs a fresh in-stock offer and a met price target", () => {
  const rule = { slug: "brit", targetH: 48000, stock: true };
  const status = L.watchStatus(rule, P.brit, NOW);
  assert.equal(status.ready, true);
  assert.equal(status.state, "target");
  assert.equal(status.offer.s, "b");
  assert.equal(L.watchStatus({ ...rule, targetH: 40000 }, P.brit, NOW).ready, false);
  assert.equal(L.watchStatus({ ...rule, targetH: null }, P.brit, NOW).state, "available");
  assert.equal(L.watchStatus(rule, P.brit, NOW + 73 * 3600000).ready, false);
  assert.equal(L.watchStatus(rule, null, NOW).state, "missing");
  const unavailable = { o: [off("a", 1000, "out_of_stock"), off("b", 1000, "in_stock", "2026-12-01T00:00:00Z")] };
  assert.equal(L.watchStatus(rule, unavailable, NOW).state, "unavailable");
});

test("oversized record collections fail import instead of silently truncating user data", () => {
  const d = L.emptyData();
  d.expenses = Array.from({ length: L.DATA_LIMITS.expenses + 1 }, (_, i) => ({ id: "e" + i, date: "2026-12-06", amountH: 100, category: "ostatni" }));
  assert.throws(() => L.importData(JSON.stringify(d)), /příliš mnoho/);
  assert.throws(() => L.importData(" ".repeat(L.MAX_IMPORT_BYTES + 1)), /příliš velký/);
});

test("expired cheap offer cannot determine the displayed price, unit price or sorted position", () => {
  const mixed = { s: "mixed", m: 20000, u: 6667, n: 2, f: true, z: { unit: "g", total: 3000 },
    o: [off("cheap", 20000, "in_stock", "2026-12-01T12:00:00Z"), off("current", 90000)] };
  const other = { s: "other", m: 70000, u: 23333, n: 1, f: true, z: { unit: "g", total: 3000 }, o: [off("current", 70000)] };
  const live = L.liveProductRow(mixed, NOW, 72);
  assert.equal(live.m, 90000);
  assert.equal(live.u, 30000);
  assert.equal(live.n, 1);
  assert.equal(live.f, true);
  assert.equal(mixed.m, 20000, "source snapshot remains immutable");
  const sorted = [mixed, other].map((p) => L.liveProductRow(p, NOW, 72)).sort((a, b) => a.m - b.m);
  assert.deepEqual(sorted.map((p) => p.s), ["other", "mixed"]);
  assert.deepEqual(L.calculatorProductValues(mixed, NOW, 72), { price: "900.00", pack: "3000" });
});

test("calculator selection clears previous values for expired, unavailable or missing products", () => {
  const old = { m: 50000, u: 16667, n: 1, f: true, z: { unit: "g", total: 3000 }, o: [off("a", 50000, "in_stock", "2026-12-01T12:00:00Z")] };
  const live = L.liveProductRow(old, NOW, 72);
  assert.equal(live.m, null);
  assert.equal(live.u, null);
  assert.equal(live.n, 0);
  assert.equal(live.f, false);
  assert.deepEqual(L.calculatorProductValues(old, NOW, 72), { price: "", pack: "3000" });
  assert.deepEqual(L.calculatorProductValues({ ...old, o: [off("a", 50000, "out_of_stock")] }, NOW, 72), { price: "", pack: "3000" });
  assert.deepEqual(L.calculatorProductValues(null, NOW, 72), { price: "", pack: "" });
  assert.deepEqual(L.calculatorProductValues({ m: 50000, n: 1, f: true }, NOW, 72), { price: "", pack: "" });
});

test("eHub partner links: only our publisher id, a campaign id and an https destination", () => {
  const ok = "https://ehub.cz/system/scripts/click.php?a_aid=052443b7&a_bid=b9123dcf&desturl=" + encodeURIComponent("https://www.zvireci-potreby.cz/x/");
  assert.equal(L.partnerUrl(ok), ok);
  assert.equal(L.ehubUrl(ok), ok);
  for (const bad of [
    "https://ehub.cz/system/scripts/click.php?a_aid=deadbeef&a_bid=b9123dcf&desturl=https%3A%2F%2Fa.cz%2F",
    "https://ehub.cz/system/scripts/click.php?a_aid=052443b7&a_bid=xyz&desturl=https%3A%2F%2Fa.cz%2F",
    "https://ehub.cz/system/scripts/click.php?a_aid=052443b7&a_bid=b9123dcf&desturl=javascript%3Aalert(1)",
    "https://ehub.cz/system/scripts/click.php?a_aid=052443b7&a_bid=b9123dcf&desturl=http%3A%2F%2Fa.cz%2F",
    "http://ehub.cz/system/scripts/click.php?a_aid=052443b7&a_bid=b9123dcf&desturl=https%3A%2F%2Fa.cz%2F",
    "https://ehub.cz.evil.example/system/scripts/click.php?a_aid=052443b7&a_bid=b9123dcf&desturl=https%3A%2F%2Fa.cz%2F",
  ]) assert.equal(L.partnerUrl(bad), null);
  const product = { o: [{ s: "zvireci-potreby", p: 10000, a: "in_stock", e: true, at: new Date().toISOString(), g: ok }] };
  assert.equal(L.partnerOffer(product)?.g, ok);
});

test("AffiliatePort links: only our partner id, a numeric offer and an https deep link", () => {
  const ok = "https://tracking.affiliateport.eu/click?o=869&a=5453&deep_link=" + encodeURIComponent("https://www.awin1.com/pclick.php?p=1&a=2&m=3");
  assert.equal(L.partnerUrl(ok), ok);
  for (const bad of [
    "https://tracking.affiliateport.eu/click?o=869&a=9999&deep_link=https%3A%2F%2Fa.cz%2F",
    "https://tracking.affiliateport.eu/click?o=x&a=5453&deep_link=https%3A%2F%2Fa.cz%2F",
    "https://tracking.affiliateport.eu/click?o=869&a=5453&deep_link=javascript%3Aalert(1)",
    "https://tracking.affiliateport.eu.evil.example/click?o=869&a=5453&deep_link=https%3A%2F%2Fa.cz%2F",
  ]) assert.equal(L.partnerUrl(bad), null);
});

test("Dognet and Tradedoubler links: only our channel / site, our epi tag and an https destination", () => {
  const dn = "https://go.dognet.com/?chid=FJnvipXS&url=" + encodeURIComponent("https://cricksydog.cz/produkt/ted/");
  const td = "https://pdt.tradedoubler.com/click?a(3038439)p(364981)product(110262-88168)ttid(19)epi(zviratkum)url(https%3A%2F%2Ffera24.cz%2Fx.html)";
  assert.equal(L.partnerUrl(dn), dn);
  assert.equal(L.partnerUrl(td), td);
  for (const bad of [
    dn.replace("FJnvipXS", "tVN4fc0R"),
    "https://go.dognet.com/?chid=FJnvipXS&url=javascript%3Aalert(1)",
    "https://go.dognet.com.evil.example/?chid=FJnvipXS&url=https%3A%2F%2Fa.cz%2F",
    td.replace("a(3038439)", "a(1111111)"),
    td.replace("epi(zviratkum)", ""),
    td.replace("https%3A", "http%3A"),
    td.replace("pdt.tradedoubler.com", "pdt.tradedoubler.com.evil.example"),
  ]) assert.equal(L.partnerUrl(bad), null);
});

test("Alza links: an https alza.cz product URL with only our idp and the zviratkum.cz banner", () => {
  const ok = "https://www.alza.cz/beco-plush-toy-teddy-medium-d6100829.htm?idp=9648&banner_id=145719";
  assert.equal(L.partnerUrl(ok), ok);
  for (const bad of [
    "https://www.alza.cz/beco-plush-toy-teddy-medium-d6100829.htm?idp=2729&banner_id=22435",
    "https://www.alza.cz/x-d1.htm?idp=9648&banner_id=145717",
    "https://www.alza.cz/x-d1.htm?idp=9648&banner_id=145719&utm_source=x",
    "http://www.alza.cz/x-d1.htm?idp=9648&banner_id=145719",
    "https://www.alza.cz.evil.example/x-d1.htm?idp=9648&banner_id=145719",
    "https://evilalza.cz/x-d1.htm?idp=9648&banner_id=145719",
  ]) assert.equal(L.partnerUrl(bad), null);
});

test("product schema keeps valid offers, recomputes partial expiry and never leaves an empty Product", () => {
  const product = { "@type": "Product", description: "Old price range", offers: { "@type": "AggregateOffer",
    offerCount: 3, lowPrice: "12.00", highPrice: "23.99", priceCurrency: "CZK" } };
  const rows = [{ p: 1200, at: "2026-12-03T13:00:00Z" }, { p: 2399, at: AT }, { p: 1745, at: AT }];
  const hoursLater = n => NOW + n * 3600000;
  assert.equal(L.currentProductSchema(product, rows, NOW, 72), product);
  const partial = L.currentProductSchema(product, rows, hoursLater(2), 72);
  assert.deepEqual(partial.offers, { "@type": "AggregateOffer", offerCount: 2, priceCurrency: "CZK",
    lowPrice: "17.45", highPrice: "23.99" });
  assert.equal(partial.description, undefined);
  assert.equal(L.currentProductSchema(partial, rows, hoursLater(73), 72), null);
  const crumbs = { "@type": "BreadcrumbList" };
  assert.equal(L.currentProductSchema(crumbs, rows, hoursLater(73), 72), crumbs);
});
