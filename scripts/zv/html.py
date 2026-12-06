"""Shared layout: head, header, footer, breadcrumbs. All feed text goes through esc()."""
import html
import json

from . import units as U

SITE = "https://zviratkum.cz"
BRAND = "Zvířátkům"
OPERATOR = {"name": "Ha Duy Huy", "address": "Bartáková 36, 140 00 Praha", "ico": "07876823", "ds": "dxmsrdt",
            "vat": "není plátce DPH", "email": "info@zviratkum.cz"}   # public business-register data (ARES)
ASSET_V = "1"


def esc(s):
    return html.escape(str(s if s is not None else ""), quote=True)


def czk(h):
    return U.czk(h)


def jsonld(obj):
    # "</" can never close the script element
    return '<script type="application/ld+json">' + json.dumps(obj, ensure_ascii=False).replace("</", "<\\/") + "</script>"


class Site:
    def __init__(self, env, ga4_id, nav, asset_v, built_iso=""):
        self.env = env                  # "production" | "staging" | "local"
        self.ga4 = ga4_id or ""
        self.nav = nav                  # [(label, href)] - only sections with real content
        self.v = asset_v
        self.built_iso = built_iso

    def layout(self, path, title, desc, body, crumbs=None, index=True, extra_head="", page_class=""):
        robots = "index,follow" if index and self.env == "production" else "noindex,follow"
        canon = SITE + path
        bc = ""
        if crumbs and len(crumbs) > 1:
            items = "".join(
                f'<li><a href="{esc(h)}">{esc(t)}</a></li>' if i < len(crumbs) - 1 else f'<li aria-current="page">{esc(t)}</li>'
                for i, (t, h) in enumerate(crumbs))
            bc = f'<nav class="crumbs" aria-label="Drobečková navigace"><ol>{items}</ol></nav>'
            extra_head += jsonld({"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
                {"@type": "ListItem", "position": i + 1, "name": t, "item": SITE + h} for i, (t, h) in enumerate(crumbs)]})
        cur = ' aria-current="page"'
        nav = "".join(f'<li><a href="{esc(h)}"{cur if path.startswith(h) and h != "/" else ""}>{esc(t)}</a></li>' for t, h in self.nav)
        ga = f'<meta name="zv-ga" content="{esc(self.ga4)}">' if self.ga4 else ""
        return f'''<!DOCTYPE html>
<html lang="cs">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<meta name="robots" content="{robots}">
<link rel="canonical" href="{esc(canon)}">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:url" content="{esc(canon)}">
<meta property="og:type" content="website">
<meta property="og:locale" content="cs_CZ">
<meta name="theme-color" content="#24533f">
<meta name="zv-built" content="{esc(self.built_iso)}">
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<link rel="manifest" href="/site.webmanifest">
<link rel="preload" href="/fonts/body.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="/assets/{self.v}/site.css">
<link rel="stylesheet" href="/assets/{self.v}/tools.css">
<link rel="stylesheet" href="/assets/{self.v}/editorial.css">
{ga}{extra_head}
<script type="module" src="/assets/{self.v}/app.js"></script>
</head>
<body class="{esc(page_class)}">
<a class="skip" href="#main">Přeskočit na obsah</a>
<header class="top">
 <div class="wrap top-in">
  <a class="logo" href="/" aria-label="{BRAND} – úvod"><svg width="34" height="34" viewBox="0 0 64 64" aria-hidden="true"><use href="/img/ui/icons.svg#paw"/></svg><span>Zvířátkům</span></a>
  <form class="search" action="/hledat/" role="search">
   <label class="sr" for="q">Hledat produkt</label>
   <input id="q" name="q" type="search" placeholder="Hledat krmivo, stelivo, misku…" autocomplete="off" aria-controls="sugg" aria-expanded="false">
   <button type="submit">Hledat</button>
   <ul id="sugg" class="sugg" role="listbox" hidden></ul>
  </form>
  <nav class="tools" aria-label="Moje nástroje">
   <a href="/porovnat/" class="tool"><span>Porovnat</span> <b data-count="compare">0</b></a>
   <a href="/seznam/" class="tool"><span>Seznam</span> <b data-count="list">0</b></a>
   <a href="/moji-mazlicci/" class="tool"><span>Mazlíčci</span></a>
  </nav>
 </div>
 <nav class="wrap cats" aria-label="Kategorie"><ul data-scroll>{nav}</ul></nav>
</header>
<main id="main" class="wrap">
{bc}
{body}
</main>
<footer class="foot">
 <div class="wrap foot-in">
  <div><p class="foot-logo">Zvířátkům</p><p>Srovnáváme ceny chovatelských potřeb v českých e‑shopech, přepočítáváme je na kilogram i na den krmení a pomáháme opakovaně nakoupit to, co se osvědčilo. Nic neprodáváme.</p></div>
  <div><h2>Nástroje</h2><ul><li><a href="/nastroje/">Všechny nástroje</a></li><li><a href="/kalkulacka-krmeni/">Kalkulačka krmení</a></li><li><a href="/seznam/">Můj nákupní seznam</a></li><li><a href="/hlidani/">Hlídání ceny a dostupnosti</a></li><li><a href="/vydaje/">Výdaje za mazlíčky</a></li><li><a href="/denik/">Deník a připomínky</a></li><li><a href="/skenovat/">Hledání podle čárového kódu</a></li></ul></div>
  <div><h2>Zvířátkům</h2><ul><li><a href="/poradna/">Praktická poradna</a></li><li><a href="/vybava/">Výbava pro nového mazlíčka</a></li><li><a href="/plemena/">Průvodce plemeny</a></li><li><a href="/jak-to-funguje/">Jak to funguje a z čeho žijeme</a></li><li><a href="/obchody/">Obchody</a></li><li><a href="/kontakt/">Kontakt</a></li><li><a href="/ochrana-osobnich-udaju/">Ochrana osobních údajů</a></li>{'<li><button type="button" class="linkbtn" id="consent-open">Nastavení cookies</button></li>' if self.ga4 else ""}</ul></div>
 </div>
 <p class="wrap foot-note">Odkazy do obchodů jsou partnerské: při nákupu můžeme dostat provizi, cena pro vás se nemění a pořadí nabídek neovlivňuje. Provozovatel: {esc(OPERATOR["name"])}, IČO {esc(OPERATOR["ico"])}.</p>
</footer>
</body>
</html>
'''
