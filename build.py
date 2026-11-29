#!/usr/bin/env python3
"""Static site generator for Shyam Healthcare & Financial Solutions.

Usage:
    python3 build.py            build the site into dist/
    python3 build.py --serve    build, then serve dist/ at http://localhost:8000
    python3 build.py --watch    rebuild automatically when files change (with --serve)
    python3 build.py --check    build, then verify every internal link/asset exists

All business details live in data/site.json and data/services.json.
"""
from __future__ import annotations

import argparse
import functools
import html.parser
import http.server
import json
import shutil
import socketserver
import sys
import threading
import time
from datetime import date
from pathlib import Path
from urllib.parse import quote, urlparse

from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape
from markupsafe import Markup

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
TEMPLATES = ROOT / "templates"
STATIC = ROOT / "static"
DIST = ROOT / "dist"


# --------------------------------------------------------------------------- data
def load_data():
    site = json.loads((DATA / "site.json").read_text(encoding="utf-8"))
    svc = json.loads((DATA / "services.json").read_text(encoding="utf-8"))
    services = svc["services"]
    by_slug = {s["slug"]: s for s in services}
    for s in services:
        s["url"] = f"/services/{s['slug']}/"
        s.setdefault("nav_title", s["title"])
    for d in svc["divisions"].values():
        d["url"] = f"/{d['slug']}/"
        for item in d["items"]:
            item["url"] = by_slug[item["service"]]["url"]
    return site, svc["divisions"], services


# --------------------------------------------------------------------------- filters
def make_filters(site):
    def wa(_value: str = "", message: str = "") -> str:
        base = f"https://wa.me/{site['whatsapp']['number']}"
        return f"{base}?text={quote(message)}" if message else base

    def tel(number: str) -> str:
        return f"tel:{number}"

    def mailto(_value: str = "", subject: str = "") -> str:
        base = f"mailto:{site['email']}"
        return f"{base}?subject={quote(subject)}" if subject else base

    def absolute(path: str) -> str:
        return site["url"].rstrip("/") + path

    return wa, tel, mailto, absolute


def make_icon_fn():
    cache = {}

    def icon(name: str, cls: str = "") -> Markup:
        if name not in cache:
            p = DATA / "icons" / f"{name}.svg"
            if not p.exists():
                raise FileNotFoundError(f"Icon not found: {name}")
            svg = p.read_text(encoding="utf-8")
            # strip the licence comment, add our own attributes
            svg = svg[svg.index("<svg"):]
            svg = svg.replace(
                "<svg", '<svg aria-hidden="true" focusable="false" class="icon{CLS}"', 1
            )
            cache[name] = svg
        return Markup(cache[name].replace("{CLS}", f" {cls}" if cls else ""))

    return icon


# --------------------------------------------------------------------------- pages
def page_list(site, divisions, services):
    pages = [
        dict(path="/", template="home.html", name="Home",
             title=f"{site['name']} | Insurance, Loans, Investments & Healthcare Support in Lucknow",
             description="Healthcare and financial solutions in Lucknow: insurance, SIP & mutual funds, loans, hospital TPA empanelment, claim assistance and pharmacy audits, all under one roof."),
        dict(path="/about/", template="about.html", name="About Us",
             title=f"About Us | {site['short_name']}, Lucknow",
             description="Learn about Shyam Healthcare & Financial Solutions: one destination for health, wealth and peace of mind in Lucknow."),
        dict(path="/services/", template="services.html", name="Services",
             title=f"Our Services | Insurance, Loans, Wealth & Healthcare Support | {site['short_name']}",
             description="Explore all services from Shyam Healthcare & Financial Solutions in Lucknow: insurance, wealth building, loans, TPA empanelment, claim assistance and pharmacy audit."),
        dict(path="/healthcare-solutions/", template="division.html", name="Healthcare Solutions",
             division="healthcare",
             title=f"Healthcare Solutions in Lucknow | TPA Empanelment, Claims, Pharmacy Audit | {site['short_name']}",
             description="Hospital insurance, TPA empanelment assistance, insurance claim assistance and pharmacy expert audit services in Lucknow."),
        dict(path="/financial-solutions/", template="division.html", name="Financial Solutions",
             division="financial",
             title=f"Financial Solutions in Lucknow | Insurance, SIP, Loans | {site['short_name']}",
             description="Life, health and motor insurance, SIP and mutual fund assistance, and home, car and business loan guidance in Lucknow."),
        dict(path="/contact/", template="contact.html", name="Contact Us",
             title=f"Contact Us | {site['short_name']}, Malhour Road, Lucknow",
             description="Call, WhatsApp or email Shyam Healthcare & Financial Solutions. Malhour Road, Opp. MVP School, Lucknow."),
        dict(path="/privacy-policy/", template="privacy.html", name="Privacy Policy",
             title=f"Privacy Policy | {site['short_name']}",
             description="Privacy policy of Shyam Healthcare & Financial Solutions."),
        dict(path="/terms/", template="terms.html", name="Terms & Conditions",
             title=f"Terms & Conditions | {site['short_name']}",
             description="Terms and conditions for using the Shyam Healthcare & Financial Solutions website."),
        dict(path="/disclosures/", template="disclosures.html", name="Disclosures",
             title=f"Disclosures | {site['short_name']}",
             description="Insurance, investment and lending disclosures from Shyam Healthcare & Financial Solutions."),
    ]
    for s in services:
        pages.append(dict(path=s["url"], template="service.html", name=s["nav_title"],
                          title=s["seo_title"] + f" | {site['short_name']}",
                          description=s["seo_description"], service=s))
    return pages


def local_business_ld(site):
    ld = {
        "@context": "https://schema.org",
        "@type": "FinancialService",
        "name": site["name"],
        "url": site["url"],
        "email": site["email"],
        "telephone": [p["tel"] for p in site["phones"]],
        "slogan": site["tagline"],
        "address": {
            "@type": "PostalAddress",
            "streetAddress": site["address"]["lines"][0],
            "addressLocality": site["address"]["locality"],
            "addressRegion": site["address"]["region"],
            "addressCountry": site["address"]["country"],
        },
        "areaServed": {"@type": "City", "name": "Lucknow"},
    }
    if site["assets"]["logo"]:
        ld["logo"] = site["url"] + site["assets"]["logo"]
    return ld


def ld_json(obj) -> Markup:
    return Markup(json.dumps(obj, ensure_ascii=False).replace("</", "<\\/"))


# --------------------------------------------------------------------------- build
def build():
    site, divisions, services = load_data()
    wa, tel, mailto, absolute = make_filters(site)
    env = Environment(
        loader=FileSystemLoader(str(TEMPLATES)),
        autoescape=select_autoescape(["html"]),
        undefined=StrictUndefined,
        trim_blocks=True,
        lstrip_blocks=True,
    )
    env.filters.update(wa=wa, tel=tel, mailto=mailto, absolute=absolute)
    partners = json.loads((DATA / "partners.json").read_text(encoding="utf-8"))
    env.globals.update(site=site, divisions=divisions, services=services, partners=partners,
                       icon=make_icon_fn(), year=date.today().year)

    if DIST.exists():
        shutil.rmtree(DIST)
    shutil.copytree(STATIC, DIST)

    pages = page_list(site, divisions, services)
    business_ld = local_business_ld(site)
    for page in pages:
        crumbs = [("Home", "/")]
        if page["path"] != "/":
            if "service" in page:
                crumbs += [("Services", "/services/")]
            crumbs.append((page["name"], page["path"]))
        jsonld = [business_ld] if page["path"] == "/" else []
        if len(crumbs) > 1:
            jsonld.append({
                "@context": "https://schema.org", "@type": "BreadcrumbList",
                "itemListElement": [
                    {"@type": "ListItem", "position": i + 1, "name": n, "item": absolute(u)}
                    for i, (n, u) in enumerate(crumbs)
                ],
            })
        svc = page.get("service")
        if svc and svc.get("faqs"):
            jsonld.append({
                "@context": "https://schema.org", "@type": "FAQPage",
                "mainEntity": [
                    {"@type": "Question", "name": f["q"],
                     "acceptedAnswer": {"@type": "Answer", "text": f["a"]}}
                    for f in svc["faqs"]
                ],
            })
        ctx = dict(page=page, crumbs=crumbs, canonical=absolute(page["path"]),
                   jsonld=[ld_json(j) for j in jsonld],
                   division=divisions.get(page.get("division", ""), None),
                   service=svc)
        out = env.get_template(f"pages/{page['template']}").render(**ctx)
        target = DIST / page["path"].lstrip("/") / "index.html"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(out, encoding="utf-8")

    # 404 page (served by .htaccess ErrorDocument)
    ctx404 = dict(page=dict(path="/404.html", name="Page not found",
                            title=f"Page not found | {site['short_name']}",
                            description="The page you are looking for could not be found."),
                  crumbs=[], canonical=absolute("/"), jsonld=[], division=None, service=None,
                  noindex=True)
    (DIST / "404.html").write_text(env.get_template("pages/404.html").render(**ctx404),
                                   encoding="utf-8")

    # sitemap + robots
    today = date.today().isoformat()
    urls = "\n".join(
        f"  <url><loc>{absolute(p['path'])}</loc><lastmod>{today}</lastmod></url>" for p in pages
    )
    (DIST / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + urls + "\n</urlset>\n",
        encoding="utf-8")
    (DIST / "robots.txt").write_text(
        f"User-agent: *\nAllow: /\n\nSitemap: {absolute('/sitemap.xml')}\n", encoding="utf-8")

    print(f"Built {len(pages)} pages + 404, sitemap.xml, robots.txt -> {DIST}")


# --------------------------------------------------------------------------- check
class _Links(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.refs = []
        self.ids = set()

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if "id" in a:
            self.ids.add(a["id"])
        for k in ("href", "src"):
            if k in a and a[k]:
                self.refs.append(a[k])


def check():
    problems = 0
    parsed = {}
    for f in DIST.rglob("*.html"):
        p = _Links()
        p.feed(f.read_text(encoding="utf-8"))
        parsed[f] = p
    for f, p in parsed.items():
        for ref in p.refs:
            u = urlparse(ref)
            if u.scheme in ("http", "https", "mailto", "tel") or ref.startswith("data:"):
                continue
            if u.path == "" and u.fragment:
                if u.fragment not in p.ids:
                    print(f"BROKEN anchor #{u.fragment} in {f.relative_to(DIST)}")
                    problems += 1
                continue
            target = DIST / u.path.lstrip("/")
            if target.is_dir():
                target = target / "index.html"
            if not target.exists():
                print(f"BROKEN {ref} in {f.relative_to(DIST)}")
                problems += 1
            elif u.fragment and target in parsed and u.fragment not in parsed[target].ids:
                print(f"BROKEN anchor {ref} in {f.relative_to(DIST)}")
                problems += 1
    print("Link check:", "OK" if not problems else f"{problems} problem(s)")
    return problems


# --------------------------------------------------------------------------- serve
def snapshot():
    files = [p for d in (DATA, TEMPLATES, STATIC) for p in d.rglob("*") if p.is_file()]
    files.append(ROOT / "build.py")
    return {str(p): p.stat().st_mtime for p in files}


def serve(watch: bool, port: int = 8000):
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(DIST))
    socketserver.TCPServer.allow_reuse_address = True
    httpd = socketserver.ThreadingTCPServer(("", port), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    print(f"Serving http://localhost:{port}  (Ctrl+C to stop)")
    last = snapshot()
    try:
        while True:
            time.sleep(1)
            if watch:
                now = snapshot()
                if now != last:
                    last = now
                    try:
                        build()
                    except Exception as e:  # keep serving on template errors
                        print("Build error:", e)
    except KeyboardInterrupt:
        httpd.shutdown()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--serve", action="store_true")
    ap.add_argument("--watch", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--port", type=int, default=8000)
    a = ap.parse_args()
    build()
    if a.check:
        sys.exit(1 if check() else 0)
    if a.serve or a.watch:
        serve(a.watch, a.port)


if __name__ == "__main__":
    main()
