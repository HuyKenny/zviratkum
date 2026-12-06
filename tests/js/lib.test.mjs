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
