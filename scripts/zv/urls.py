"""Public URLs of listings whose internal path (species slug / category id / child slug) does not read like the search
phrase. Internal keys, content profiles and state keep the internal path; only the published output is rewritten
(Out.write in build.py), and the old URLs answer 301 through _redirects.

Changed 8. 12. 2026, two days after launch, while almost none of these URLs were indexed (docs/seo.md).
"""
import re

# exact listing pages: internal path -> public path
MOVES = {
    "/kocky/pelisky/skrabadla/": "/kocky/skrabadla/",              # "škrabadlo pro kočky" 8 400 / month
    "/kocky/pelisky/skrabadla-xxl/": "/kocky/skrabadla-xxl/",
    "/kocky/pelisky/skrabadla-na-zed/": "/kocky/skrabadla-na-zed/",
    "/kocky/pelisky/skrabaci-desky/": "/kocky/skrabaci-desky/",
    "/kocky/pece/toalety/": "/kocky/toalety/",                    # "kočičí záchod" 3 300 / month
    "/kocky/pece/automaticke-toalety/": "/kocky/automaticke-toalety/",
    "/kocky/pece/predlozky-pred-toalety/": "/kocky/predlozky-pred-toalety/",
    "/akvaristika/pelisky/": "/akvaristika/ukryty-a-dekorace/",
    "/akvaristika/pelisky/dekorace/": "/akvaristika/dekorace-do-akvaria/",
    "/akvaristika/pelisky/kameny/": "/akvaristika/kameny-do-akvaria/",
    "/akvaristika/pelisky/koreny/": "/akvaristika/koreny-do-akvaria/",
    "/teraristika/akvaria/": "/teraristika/teraria-a-technika/",
    "/teraristika/akvaria/teraria/": "/teraristika/teraria/",
    "/teraristika/pelisky/": "/teraristika/ukryty-a-dekorace/",
    # a child that repeated its parent's slug (13. 12. 2026): the slug now names the product
    "/psi/klece/klece/": "/psi/klece/klece-pro-psy/",               # "klec pro psa" 4 200 / month
    "/hlodavci/klece/klece/": "/hlodavci/klece/klece-pro-drobne-savce/",
    "/kocky/dvirka/dvirka/": "/kocky/dvirka/dvirka-pro-kocky/",
    "/psi/dvirka/dvirka/": "/psi/dvirka/dvirka-pro-psy/",
    "/kocky/pelisky/pelisky/": "/kocky/pelisky/pelisky-pro-kocky/",
    "/drubez-a-hospodarska-zvirata/lihne/lihne/": "/drubez-a-hospodarska-zvirata/lihne/lihne-na-vejce/",
}
# a moved parent also moves children that have no exact entry (a child can appear later with new stock)
PARENT_MOVES = {old: new for old, new in MOVES.items() if old.count("/") == 3}

_SLUG = "[a-z0-9-]"
# an exact path, not the start of a deeper one: followed by "strana/" or by anything that is not a slug character
_EXACT = re.compile("(" + "|".join(re.escape(p) for p in sorted(MOVES, key=len, reverse=True)) + f")(?=strana/|(?!{_SLUG}))")
_CHILD = re.compile("(" + "|".join(re.escape(p) for p in sorted(PARENT_MOVES, key=len, reverse=True)) + f")(?=(?!strana/){_SLUG}+/)")


def public(text):
    """Rewrite internal listing paths in any output text (HTML, JSON, XML, a single path)."""
    text = _EXACT.sub(lambda m: MOVES[m.group(1)], text)
    return _CHILD.sub(lambda m: PARENT_MOVES[m.group(1)], text)


def public_file(rel):
    """Output file name of a page: the directory moves like its URL ("index.html" would otherwise read as a slug)."""
    if rel.endswith("/index.html"):
        return public(rel[:-len("index.html")]) + "index.html"
    return public(rel)


def order_redirects(text):
    """Cloudflare counts every rule after the first dynamic one (* or :placeholder) as dynamic, limit 100:
    static rules first (file order kept), dynamic rules last."""
    lines = [line for line in text.splitlines() if line.strip()]
    dynamic = [line for line in lines if "*" in line.split()[0] or ":" in line.split()[0]]
    static = [line for line in lines if line not in dynamic]
    return "".join(line + "\n" for line in static + dynamic)


def redirect_rules(exists=lambda path: True):
    """_redirects lines: exact pages first (static rules win over dynamic ones), then pagination and moved children.
    exists(public path): only pages published in this build get a rule, a 301 must never end on a 404."""
    live = {old: new for old, new in MOVES.items() if exists(new)}
    static = [f"{old} {new} 301" for old, new in live.items()]
    dynamic = [f"{old}strana/* {new}strana/:splat 301" for old, new in live.items()]
    dynamic += [f"{old}* {new}:splat 301" for old, new in PARENT_MOVES.items() if old in live]
    return "\n".join(static + dynamic) + "\n"
