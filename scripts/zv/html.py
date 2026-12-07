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


def icon(name, cls="icon"):
    return (f'<svg class="{esc(cls)}" viewBox="0 0 24 24" aria-hidden="true" focusable="false">'
            f'<use href="/img/ui/brand-icons.svg#{esc(name)}"/></svg>')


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

    def layout(self, path, title, desc, body, crumbs=None, index=True, extra_head="", page_class="", og_type="website", image=None, canonical_path=None):
        robots = "index,follow" if index and self.env == "production" else "noindex,follow"
        canon = SITE + (canonical_path or path)
        bc = ""
        if crumbs and len(crumbs) > 1:
            items = "".join(
                f'<li><a href="{esc(h)}">{esc(t)}</a></li>' if i < len(crumbs) - 1 else f'<li aria-current="page">{esc(t)}</li>'
                for i, (t, h) in enumerate(crumbs))
            bc = f'<nav class="crumbs" aria-label="Drobečková navigace"><ol>{items}</ol></nav>'
            extra_head += jsonld({"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
                {"@type": "ListItem", "position": i + 1, "name": t, "item": SITE + h} for i, (t, h) in enumerate(crumbs)]})
        cur = ' aria-current="page"'
        nav_icons = {"/psi/": "dog", "/kocky/": "cat", "/hlodavci/": "rabbit", "/ptaci/": "bird",
                     "/akvaristika/": "fish", "/teraristika/": "reptile", "/kone/": "horse", "/drubez-a-hospodarska-zvirata/": "hen"}
        primary_species = {"/psi/", "/kocky/", "/hlodavci/", "/ptaci/", "/akvaristika/"}

        def nav_link(label, href):
            return (f'<li class="{"nav-species" if href in nav_icons else "nav-help"}"><a href="{esc(href)}"'
                    f'{cur if path.startswith(href) and href != "/" else ""}>'
                    f'{icon(nav_icons[href]) if href in nav_icons else ""}{esc(label)}</a></li>')

        def nav_group(entries, group_id, label, cls):
            if not entries:
                return ""
            active = " is-current" if any(path.startswith(href) and href != "/" for _, href in entries) else ""
            return (f'<li class="nav-group {cls}"><details id="{group_id}" class="nav-disclosure{active}">'
                    f'<summary>{esc(label)}</summary><ul class="nav-links">'
                    + "".join(nav_link(*entry) for entry in entries) + '</ul></details></li>')

        nav = "".join(nav_link(t, h) for t, h in self.nav if h in primary_species)
        nav += nav_group([(t, h) for t, h in self.nav if h in nav_icons and h not in primary_species],
                         "nav-more-animals", "Další zvířata", "nav-species")
        nav += nav_group([(t, h) for t, h in self.nav if h not in nav_icons],
                         "nav-help", "Rady a nástroje", "nav-help")
        ga = f'<meta name="zv-ga" content="{esc(self.ga4)}">' if self.ga4 else ""
        # Search Console ownership (public token; the same value is a TXT record on the zone)
        gsv = ('<meta name="google-site-verification" content="szieip6Yfj0_O6C3Ea7UkWTvTyfot3ouMFWrqzicvCU">\n'
               if path == "/" else "")
        image_meta = ""
        if image and image.get("src"):
            image_url = SITE + image["src"] if image["src"].startswith("/") else image["src"]
            image_meta = (f'<meta property="og:image" content="{esc(image_url)}">\n'
                          f'<meta property="og:image:alt" content="{esc(image.get("alt", title))}">\n'
                          '<meta name="twitter:card" content="summary_large_image">\n'
                          f'<meta name="twitter:image" content="{esc(image_url)}">')
            if image.get("width") and image.get("height"):
                image_meta += (f'\n<meta property="og:image:width" content="{esc(image["width"])}">'
                               f'\n<meta property="og:image:height" content="{esc(image["height"])}">')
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
<meta property="og:type" content="{esc(og_type)}">
<meta property="og:locale" content="cs_CZ">
{image_meta}
{gsv}<meta name="theme-color" content="#24533f">
<meta name="zv-built" content="{esc(self.built_iso)}">
<link rel="icon" href="/favicon.svg?v={self.v}" type="image/svg+xml">
<link rel="manifest" href="/site.webmanifest">
<link rel="preload" href="/fonts/body.woff2" as="font" type="font/woff2" crossorigin>
<link rel="preload" href="/fonts/display.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="/assets/{self.v}/site.css">
<link rel="stylesheet" href="/assets/{self.v}/tools.css">
<link rel="stylesheet" href="/assets/{self.v}/editorial.css">
<link rel="stylesheet" href="/assets/{self.v}/experience.css">
{ga}{extra_head}
<script type="module" src="/assets/{self.v}/app.js"></script>
</head>
<body class="{esc(page_class)}">
<a class="skip" href="#main">Přeskočit na obsah</a>
<div class="service-strip"><div class="wrap"><span>{icon("heart")} Pro radost z každého společného dne</span><a href="/jak-to-funguje/">Jak porovnáváme ceny {icon("arrow-right")}</a></div></div>
<header class="top">
 <div class="wrap top-in">
  <a class="logo" href="/" aria-label="{BRAND}, úvodní stránka"><img src="/img/brand/mark.svg" width="40" height="40" alt=""><span>Zvířátkům<span class="logo-cz">.cz</span></span></a>
  <form class="search" action="/hledat/" role="search">
   <label class="sr" for="q">Hledat produkt</label>
   <input id="q" name="q" type="search" placeholder="Co váš mazlíček potřebuje?" autocomplete="off" aria-controls="sugg" aria-expanded="false">
   <button type="submit">{icon("search")}<span>Hledat</span></button>
   <ul id="sugg" class="sugg" role="listbox" hidden></ul>
  </form>
  <button class="menu-toggle" type="button" aria-controls="primary-nav" aria-expanded="false">{icon("menu")}<span>Menu</span></button>
  <nav class="tools" aria-label="Moje nástroje">
   <a href="/porovnat/" class="tool">{icon("compare")}<span>Porovnat</span> <b data-count="compare">0</b></a>
   <a href="/seznam/" class="tool">{icon("list")}<span>Seznam</span> <b data-count="list">0</b></a>
   <a href="/moji-mazlicci/" class="tool">{icon("paw")}<span>Mazlíčci</span></a>
  </nav>
 </div>
 <nav id="primary-nav" class="wrap cats" aria-label="Kategorie"><ul class="nav-list">{nav}</ul></nav>
</header>
<main id="main" class="wrap">
{bc}
{body}
</main>
<footer class="foot">
 <div class="wrap foot-in">
  <div class="foot-brand"><a class="foot-logo" href="/"><img src="/img/brand/mark.svg" width="38" height="38" alt="">Zvířátkům.cz</a><p class="foot-tagline">Malé radosti. Velká přátelství.</p><p>Pomáháme vybrat potřeby pro vaše zvíře, porovnat ceny českých obchodů a mít každodenní péči pod kontrolou. Nákup dokončíte přímo u vybraného obchodu.</p></div>
  <div><h2>Nástroje</h2><ul><li><a href="/nastroje/">Všechny nástroje</a></li><li><a href="/kalkulacka-krmeni/">Kalkulačka krmení</a></li><li><a href="/seznam/">Můj nákupní seznam</a></li><li><a href="/hlidani/">Hlídání ceny a dostupnosti</a></li><li><a href="/vydaje/">Výdaje za mazlíčky</a></li><li><a href="/denik/">Deník a připomínky</a></li><li><a href="/skenovat/">Hledání podle čárového kódu</a></li></ul></div>
  <div><h2>Zvířátkům</h2><ul><li><a href="/kategorie/">Všechny kategorie</a></li><li><a href="/poradna/">Blog a rady</a></li><li><a href="/vybava/">Výbava pro nového mazlíčka</a></li><li><a href="/plemena/">Průvodce plemeny</a></li><li><a href="/jak-to-funguje/">Jak to funguje a z čeho žijeme</a></li><li><a href="/obchody/">Obchody</a></li><li><a href="/kontakt/">Kontakt</a></li><li><a href="/ochrana-osobnich-udaju/">Ochrana osobních údajů</a></li>{'<li><button type="button" class="linkbtn" id="consent-open">Nastavení cookies</button></li>' if self.ga4 else ""}</ul></div>
 </div>
 <p class="wrap foot-note">Odkazy do obchodů jsou partnerské: při nákupu můžeme dostat provizi, cena pro vás se nemění a pořadí nabídek neovlivňuje. Provozovatel: {esc(OPERATOR["name"])}, IČO {esc(OPERATOR["ico"])}.</p>
</footer>
</body>
</html>
'''
