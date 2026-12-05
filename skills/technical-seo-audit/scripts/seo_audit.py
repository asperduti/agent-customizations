#!/usr/bin/env python3
"""
Evidence-only Technical & On-Page SEO Audit Script (Zero External Dependencies).
Supports initial audits, template sampling, optional AdSense readiness probes,
redirect/loop tracing, DNS/TLS inspection, and before/after snapshot diffs.
"""

import argparse
import json
import os
import re
import socket
import ssl
import struct
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from collections import defaultdict
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse

# Prefer IPv4 addresses to avoid slow IPv6 timeouts in IPv4-only cloud VMs
_orig_getaddrinfo = socket.getaddrinfo


def _ipv4_first_getaddrinfo(host, port, family=0, type=0, proto=0, flags=0):
    res = _orig_getaddrinfo(host, port, family, type, proto, flags)
    ipv4 = [r for r in res if r[0] == socket.AF_INET]
    return ipv4 if ipv4 else res


socket.getaddrinfo = _ipv4_first_getaddrinfo

UA_MOBILE = (
    "Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36"
)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def make_opener(follow=True):
    ctx = ssl.create_default_context()
    if follow:
        return urllib.request.build_opener(urllib.request.HTTPSHandler(context=ctx))
    return urllib.request.build_opener(NoRedirect, urllib.request.HTTPSHandler(context=ctx))


def fetch_url(url, follow=True, method="GET", extra_headers=None, timeout=10):
    headers = {"User-Agent": UA_MOBILE}
    if extra_headers:
        headers.update(extra_headers)
    opener = make_opener(follow=follow)
    req = urllib.request.Request(url, headers=headers, method=method)
    t0 = time.time()
    try:
        resp = opener.open(req, timeout=timeout)
        body = b"" if method == "HEAD" else resp.read()
        dt = round((time.time() - t0) * 1000, 1)
        return resp.status, resp.geturl(), {k.lower(): v for k, v in resp.headers.items()}, body, dt
    except urllib.error.HTTPError as e:
        body = b"" if method == "HEAD" else (e.read() if hasattr(e, "read") else b"")
        dt = round((time.time() - t0) * 1000, 1)
        return e.code, url, {k.lower(): v for k, v in e.headers.items()}, body, dt
    except Exception as e:
        dt = round((time.time() - t0) * 1000, 1)
        return f"ERR:{e}", url, {}, b"", dt


def trace_redirects(url, max_hops=6):
    hops = []
    cur = url
    seen = set()
    loop_detected = False
    for _ in range(max_hops):
        st, _, hdrs, _, dt = fetch_url(cur, follow=False, method="HEAD")
        if isinstance(st, int) and st == 405:
            st, _, hdrs, _, dt = fetch_url(cur, follow=False, method="GET")
        loc = hdrs.get("location")
        hops.append({
            "url": cur,
            "status": st,
            "location": loc,
            "cf_cache": hdrs.get("cf-cache-status"),
            "ms": dt,
        })
        if not loc or not isinstance(st, int) or st not in (301, 302, 303, 307, 308):
            break
        next_url = urljoin(cur, loc)
        if next_url == cur or next_url in seen:
            loop_detected = True
            break
        seen.add(cur)
        cur = next_url
    return {"start": url, "hops": hops, "loop_detected": loop_detected}


def check_dns_tls(host):
    info = {"host": host, "ips": [], "tls_sans": [], "tls_issuer": None, "error": None}
    try:
        infos = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
        info["ips"] = sorted(set(i[4][0] for i in infos))
    except Exception as e:
        info["error"] = f"DNS: {e}"
        return info
    try:
        ctx = ssl.create_default_context()
        with socket.create_connection((host, 443), timeout=10) as sock:
            with ctx.wrap_socket(sock, server_hostname=host) as ssock:
                cert = ssock.getpeercert()
                info["tls_sans"] = [v for k, v in cert.get("subjectAltName", []) if k == "DNS"]
                issuer = dict(x[0] for x in cert.get("issuer", []))
                info["tls_issuer"] = issuer.get("organizationName") or issuer.get("commonName")
    except Exception as e:
        info["error"] = f"TLS: {e}"
    return info


def check_image_asset(url):
    st, _, hdrs, body, _ = fetch_url(url, follow=True, method="GET")
    dims = None
    if isinstance(st, int) and st == 200:
        if body[:8] == b"\x89PNG\r\n\x1a\n" and len(body) >= 24:
            w, h = struct.unpack(">II", body[16:24])
            dims = f"{w}x{h} PNG"
        elif body[:2] == b"\xff\xd8":
            dims = "JPEG"
        elif body[:4] == b"RIFF" and body[8:12] == b"WEBP":
            dims = "WebP"
        elif b"<svg" in body[:500].lower():
            dims = "SVG"
    return {
        "url": url,
        "status": st,
        "content_type": hdrs.get("content-type"),
        "cache_control": hdrs.get("cache-control"),
        "bytes": len(body),
        "format_dims": dims,
    }


class SEOHTMLParser(HTMLParser):
    SKIP = {"script", "style", "noscript", "svg", "title"}

    def __init__(self):
        super().__init__()
        self.html_attrs = {}
        self.title = ""
        self.in_title = False
        self.metas = []
        self.links_head = []
        self.scripts = []
        self.in_script = False
        self.cur_script = None
        self.styles = []
        self.in_style = False
        self.cur_style = ""
        self.headings = []
        self.in_h = None
        self.cur_h = ""
        self.anchors = []
        self.in_a = False
        self.cur_a = None
        self.imgs = []
        self.navs = []
        self.breadcrumbs = []
        self.time_tags = []
        self.in_nav = False
        self.in_footer = False
        self.in_main = False
        self.in_noscript = False
        self.skip_depth = 0
        self.all_text = []
        self.main_text = []
        self.footer_text = []

    def handle_starttag(self, tag, attrs):
        d = dict(attrs)
        if tag == "noscript":
            self.in_noscript = True
        if tag in self.SKIP:
            self.skip_depth += 1
        if tag == "html":
            self.html_attrs = d
        elif tag == "title":
            self.in_title = True
        elif tag == "meta":
            self.metas.append(d)
        elif tag == "link":
            d["_in_noscript"] = self.in_noscript
            self.links_head.append(d)
        elif tag == "script":
            self.in_script = True
            self.cur_script = {"attrs": d, "content": ""}
        elif tag == "style":
            self.in_style = True
            self.cur_style = ""
        elif tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
            self.in_h = tag
            self.cur_h = ""
        elif tag == "a":
            self.in_a = True
            self.cur_a = {
                "href": d.get("href"),
                "rel": d.get("rel"),
                "aria_label": d.get("aria-label"),
                "text": "",
                "in_nav": self.in_nav,
                "in_footer": self.in_footer,
            }
        elif tag == "img":
            self.imgs.append(d)
        elif tag == "nav":
            self.in_nav = True
            self.navs.append(d)
            if "breadcrumb" in ((d.get("aria-label") or "") + " " + (d.get("class") or "")).lower():
                self.breadcrumbs.append(d)
        elif tag == "footer":
            self.in_footer = True
        elif tag == "main":
            self.in_main = True
        elif tag == "time":
            self.time_tags.append(d)

    def handle_endtag(self, tag):
        if tag == "noscript":
            self.in_noscript = False
        if tag in self.SKIP and self.skip_depth > 0:
            self.skip_depth -= 1
        if tag == "title":
            self.in_title = False
        elif tag == "script" and self.in_script:
            self.in_script = False
            self.scripts.append(self.cur_script)
            self.cur_script = None
        elif tag == "style" and self.in_style:
            self.in_style = False
            self.styles.append(self.cur_style)
        elif tag in ("h1", "h2", "h3", "h4", "h5", "h6") and self.in_h == tag:
            self.headings.append((tag, " ".join(self.cur_h.split())))
            self.in_h = None
        elif tag == "a" and self.in_a:
            self.in_a = False
            self.cur_a["text"] = " ".join(self.cur_a["text"].split())
            self.anchors.append(self.cur_a)
            self.cur_a = None
        elif tag == "nav":
            self.in_nav = False
        elif tag == "footer":
            self.in_footer = False
        elif tag == "main":
            self.in_main = False

    def handle_data(self, data):
        if self.in_title:
            self.title += data
        if self.in_script and self.cur_script is not None:
            self.cur_script["content"] += data
        if self.in_style:
            self.cur_style += data
        if self.in_h:
            self.cur_h += " " + data
        if self.in_a and self.cur_a is not None:
            self.cur_a["text"] += " " + data
        if self.skip_depth == 0:
            t = data.strip()
            if t:
                self.all_text.append(t)
                if self.in_main:
                    self.main_text.append(t)
                if self.in_footer:
                    self.footer_text.append(t)


def parse_sitemap_urls(sitemap_url, max_collect=500):
    st, _, _, body, _ = fetch_url(sitemap_url, follow=True)
    if not isinstance(st, int) or st != 200:
        return [], st
    try:
        root = ET.fromstring(body.decode("utf-8", errors="replace"))
    except Exception as e:
        return [], f"XML_ERR:{e}"
    ns = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    urls = []
    if root.tag.endswith("sitemapindex"):
        for sm in root.findall("sm:sitemap", ns):
            loc = sm.find("sm:loc", ns)
            if loc is not None and loc.text:
                child_urls, _ = parse_sitemap_urls(loc.text.strip(), max_collect=max_collect - len(urls))
                urls.extend(child_urls)
                if len(urls) >= max_collect:
                    break
    else:
        for u in root.findall("sm:url", ns):
            loc = u.find("sm:loc", ns)
            lm = u.find("sm:lastmod", ns)
            if loc is not None and loc.text:
                urls.append((loc.text.strip(), lm.text.strip() if lm is not None and lm.text else None))
                if len(urls) >= max_collect:
                    break
    return urls, 200


def select_representative_urls(base_url, sitemap_urls, max_pages):
    """Pick homepage + diverse templates grouped by first path segment up to max_pages."""
    home = base_url.rstrip("/") + "/"
    selected = [home]
    buckets = defaultdict(list)
    for loc, _ in sitemap_urls:
        if loc.rstrip("/") + "/" == home:
            continue
        path = urlparse(loc).path.strip("/")
        key = path.split("/")[0] if path else "/"
        buckets[key].append(loc)

    # Round-robin across buckets so all templates are represented
    idx = 0
    keys = sorted(buckets.keys())
    while len(selected) < max_pages + 1 and keys:
        progressed = False
        for k in list(keys):
            if idx < len(buckets[k]):
                selected.append(buckets[k][idx])
                progressed = True
                if len(selected) >= max_pages + 1:
                    break
        if not progressed:
            break
        idx += 1
    return selected


def audit_page(url, origin_host, save_clean_dir=None, clean_name=None):
    st, final_url, hdrs, body, dt = fetch_url(url, follow=True, extra_headers={"Accept-Encoding": "identity"})
    html = body.decode("utf-8", errors="replace")
    if save_clean_dir and clean_name:
        cleaned = re.sub(r"<style[^>]*>.*?</style>", "<style>/* STRIPPED INLINE CSS */</style>", html, flags=re.S | re.I)
        cleaned = re.sub(r">\s*<", ">\n<", cleaned)
        with open(os.path.join(save_clean_dir, clean_name), "w", encoding="utf-8") as f:
            f.write(cleaned)

    p = SEOHTMLParser()
    p.feed(html)

    meta_desc = [m.get("content", "") for m in p.metas if (m.get("name") or "").lower() == "description"]
    meta_robots = [m.get("content", "") for m in p.metas if (m.get("name") or "").lower() == "robots"]
    meta_viewport = [m.get("content", "") for m in p.metas if (m.get("name") or "").lower() == "viewport"]
    meta_generator = [m.get("content", "") for m in p.metas if (m.get("name") or "").lower() == "generator"]
    og = {m.get("property"): m.get("content") for m in p.metas if (m.get("property") or "").startswith("og:")}
    tw = {m.get("name"): m.get("content") for m in p.metas if (m.get("name") or "").startswith("twitter:")}
    canon = [l.get("href") for l in p.links_head if "canonical" in (l.get("rel") or "").lower().split()]
    hreflangs = [(l.get("hreflang"), l.get("href")) for l in p.links_head if l.get("hreflang")]
    css_links = [
        l.get("href")
        for l in p.links_head
        if "stylesheet" in (l.get("rel") or "").lower().split() and not l.get("_in_noscript")
    ]
    icons = [(l.get("rel"), l.get("href"), l.get("type"), l.get("sizes")) for l in p.links_head if "icon" in (l.get("rel") or "").lower()]

    jsonld = []
    for s in p.scripts:
        if (s["attrs"].get("type") or "").lower() == "application/ld+json":
            try:
                jsonld.append(json.loads(s["content"]))
            except Exception as e:
                jsonld.append({"PARSE_ERROR": str(e)})

    all_str = " ".join(p.all_text)
    main_str = " ".join(p.main_text) if p.main_text else all_str
    w_all = len(re.findall(r"\b\w+\b", all_str, re.UNICODE))
    w_main = len(re.findall(r"\b\w+\b", main_str, re.UNICODE))
    inline_css = sum(len(s.encode("utf-8")) for s in p.styles)

    internal_targets = sorted(
        set(
            urljoin(final_url, a["href"]).split("#")[0]
            for a in p.anchors
            if a["href"]
            and not a["href"].startswith(("mailto:", "tel:", "javascript:"))
            and urlparse(urljoin(final_url, a["href"])).netloc in (origin_host, f"www.{origin_host}")
        )
    )

    imgs_missing_alt = [img.get("src") for img in p.imgs if img.get("alt") is None]

    return {
        "url": url,
        "final_url": final_url,
        "status": st,
        "ttfb_ms": dt,
        "html_bytes": len(body),
        "inline_css_bytes": inline_css,
        "inline_css_pct": round(inline_css / len(body) * 100, 1) if body else 0,
        "text_to_html_pct": round(len(main_str.encode("utf-8")) / len(body) * 100, 2) if body else 0,
        "last_modified": hdrs.get("last-modified"),
        "cf_cache_status": hdrs.get("cf-cache-status"),
        "cache_control": hdrs.get("cache-control"),
        "security_headers": {
            h: hdrs.get(h)
            for h in [
                "strict-transport-security",
                "x-content-type-options",
                "x-frame-options",
                "content-security-policy",
                "referrer-policy",
                "permissions-policy",
                "x-robots-tag",
            ]
        },
        "lang": p.html_attrs.get("lang"),
        "title": p.title.strip(),
        "title_len": len(p.title.strip()),
        "meta_desc": meta_desc,
        "meta_robots": meta_robots,
        "meta_viewport": meta_viewport,
        "meta_generator": meta_generator,
        "canonicals": canon,
        "hreflangs": hreflangs,
        "og": og,
        "tw": tw,
        "css_links": css_links,
        "icons": icons,
        "jsonld": jsonld,
        "headings": p.headings,
        "h1s": [t for tag, t in p.headings if tag == "h1"],
        "h2_count": sum(1 for tag, _ in p.headings if tag == "h2"),
        "time_tags_count": len(p.time_tags),
        "visible_breadcrumbs": len(p.breadcrumbs),
        "word_count_total": w_all,
        "word_count_main": w_main,
        "anchor_count": len(p.anchors),
        "unique_internal_targets": internal_targets,
        "nav_links": [a for a in p.anchors if a["in_nav"]],
        "footer_links": [a for a in p.anchors if a["in_footer"]],
        "footer_text": " | ".join(p.footer_text),
        "img_count": len(p.imgs),
        "imgs_missing_alt": imgs_missing_alt,
    }


def main():
    ap = argparse.ArgumentParser(description="Evidence-only Technical & On-Page SEO Auditor")
    ap.add_argument("--domain", required=True, help="Target domain, e.g. https://example.com")
    ap.add_argument("--max-pages", type=int, default=15, help="Max inner pages to audit besides homepage")
    ap.add_argument("--adsense", action="store_true", help="Include AdSense legal/trust/ads.txt probes")
    ap.add_argument("--out", default="seo_audit_snapshot.json", help="Output JSON snapshot path")
    ap.add_argument("--clean-dir", default="", help="Optional dir to save cleaned HTML for manual inspection")
    ap.add_argument("--compare", default="", help="Optional previous snapshot JSON for re-audit diff")
    args = ap.parse_args()

    parsed = urlparse(args.domain if "://" in args.domain else f"https://{args.domain}")
    host = parsed.netloc.lower().lstrip("www.") if parsed.netloc.lower().startswith("www.") else parsed.netloc.lower()
    base_url = f"https://{host}"

    if args.clean_dir:
        os.makedirs(args.clean_dir, exist_ok=True)

    report = {
        "target": base_url,
        "host": host,
        "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "dns_tls": {
            "apex": check_dns_tls(host),
            "www": check_dns_tls(f"www.{host}"),
        },
    }

    # 1. robots.txt & sitemaps
    rob_st, _, _, rob_body, _ = fetch_url(f"{base_url}/robots.txt", follow=True)
    rob_txt = rob_body.decode("utf-8", errors="replace")
    report["robots_txt"] = {"status": rob_st, "content": rob_txt}

    declared_sitemaps = re.findall(r"(?im)^Sitemap:\s*(\S+)", rob_txt)
    sitemap_candidates = declared_sitemaps or [f"{base_url}/sitemap-index.xml", f"{base_url}/sitemap.xml"]
    sm_urls = []
    sm_used = None
    for sm in sitemap_candidates:
        u_list, sm_st = parse_sitemap_urls(sm)
        if sm_st == 200 and u_list:
            sm_urls = u_list
            sm_used = sm
            break
    report["sitemap"] = {
        "declared_in_robots": declared_sitemaps,
        "active_sitemap": sm_used,
        "total_urls": len(sm_urls),
        "sample_urls": sm_urls[:30],
    }

    # 2. Redirect matrix
    first_inner = next((u for u, _ in sm_urls if u.rstrip("/") != base_url), None)
    redirect_targets = [
        f"http://{host}/",
        f"http://www.{host}/",
        f"https://www.{host}/",
        f"{base_url}/sitemap.xml",
        f"{base_url}/this-page-does-not-exist-404-probe",
        f"{base_url}/this-page-does-not-exist-404-probe/",
    ]
    if first_inner:
        no_slash = first_inner.rstrip("/")
        redirect_targets.append(no_slash)
        parts = [p for p in urlparse(first_inner).path.split("/") if p]
        if len(parts) >= 2:
            redirect_targets.append(f"{base_url}/{parts[0]}/")
    report["redirects"] = [trace_redirects(u) for u in redirect_targets]

    # 3. Crawl representative pages + 404
    targets = select_representative_urls(base_url, sm_urls, args.max_pages)
    pages = []
    referenced_assets = set()
    for i, u in enumerate(targets):
        cname = None
        if args.clean_dir:
            if i == 0:
                cname = "home_clean.html"
            elif i == 1:
                cname = "inner_sample_clean.html"
        page_res = audit_page(u, host, save_clean_dir=args.clean_dir or None, clean_name=cname)
        pages.append(page_res)
        if page_res["og"].get("og:image"):
            referenced_assets.add(page_res["og"]["og:image"])
        for blk in page_res["jsonld"]:
            for node in (blk.get("@graph", [blk]) if isinstance(blk, dict) else []):
                if not isinstance(node, dict):
                    continue
                for fld in ("logo", "image", "primaryImageOfPage"):
                    val = node.get(fld)
                    if isinstance(val, str) and val.startswith("http"):
                        referenced_assets.add(val)
                    elif isinstance(val, dict) and isinstance(val.get("url"), str):
                        referenced_assets.add(val["url"])
                    elif isinstance(val, list):
                        for item in val:
                            if isinstance(item, str) and item.startswith("http"):
                                referenced_assets.add(item)

    not_found_res = audit_page(
        f"{base_url}/this-page-does-not-exist-404-probe/",
        host,
        save_clean_dir=args.clean_dir or None,
        clean_name="404_clean.html" if args.clean_dir else None,
    )
    report["pages"] = pages
    report["not_found_page"] = not_found_res

    # 4. Verify referenced OG/Schema raster images + standard icons
    icon_probes = [f"{base_url}/favicon.svg", f"{base_url}/favicon.ico", f"{base_url}/apple-touch-icon.png"]
    report["assets"] = [check_image_asset(u) for u in sorted(referenced_assets | set(icon_probes))]

    # 5. Optional AdSense readiness probes
    if args.adsense:
        adsense_paths = [
            "/ads.txt",
            "/privacidad/", "/politica-de-privacidad/", "/privacy/", "/privacy-policy/",
            "/cookies/", "/politica-de-cookies/",
            "/aviso-legal/", "/terminos/", "/terms/",
            "/sobre-nosotros/", "/acerca/", "/about/",
            "/contacto/", "/contact/",
        ]
        probes = []
        for path in adsense_paths:
            st, _, hdrs, body, _ = fetch_url(f"{base_url}{path}", follow=False, method="HEAD")
            if isinstance(st, int) and st == 405:
                st, _, hdrs, body, _ = fetch_url(f"{base_url}{path}", follow=False, method="GET")
            probes.append({"path": path, "status": st, "location": hdrs.get("location")})
        report["adsense_probes"] = probes

    # 6. Optional diff against previous snapshot
    if args.compare and os.path.exists(args.compare):
        with open(args.compare, encoding="utf-8") as f:
            prev = json.load(f)
        prev_map = {p["url"]: p for p in prev.get("pages", [])}
        diffs = []
        for cur_p in pages:
            old_p = prev_map.get(cur_p["url"])
            if not old_p:
                diffs.append({"url": cur_p["url"], "change": "NEW_URL"})
            else:
                changed_fields = {}
                for k in ("status", "html_bytes", "last_modified", "title", "h1s", "h2_count", "word_count_main", "cf_cache_status", "security_headers"):
                    if cur_p.get(k) != old_p.get(k):
                        changed_fields[k] = {"before": old_p.get(k), "after": cur_p.get(k)}
                if changed_fields:
                    diffs.append({"url": cur_p["url"], "changes": changed_fields})
        report["diff_vs_previous"] = {
            "previous_timestamp": prev.get("timestamp_utc"),
            "sitemap_urls_before": prev.get("sitemap", {}).get("total_urls"),
            "sitemap_urls_after": report["sitemap"]["total_urls"],
            "page_diffs": diffs,
        }

    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    # Concise stdout summary
    print(f"Saved audit snapshot to {args.out}")
    print(f"Target: {base_url} | Sitemap URLs: {len(sm_urls)} | Audited Pages: {len(pages)}")
    loops = [r["start"] for r in report["redirects"] if r["loop_detected"]]
    if loops:
        print("CRITICAL REDIRECT LOOPS:", loops)
    for r in report["redirects"]:
        chain = " -> ".join(f"{h['status']}({h['location'] or 'END'})" for h in r["hops"])
        print(f"  REDIRECT {r['start']}: {chain}")
    for p in pages:
        print(
            f"  PAGE {p['url']} | {p['status']} | {p['html_bytes']}B (css={p['inline_css_pct']}%) | "
            f"w_main={p['word_count_main']} | title({p['title_len']})={p['title']!r} | "
            f"h1={len(p['h1s'])} h2={p['h2_count']} | og={len(p['og'])} | out_links={len(p['unique_internal_targets'])}"
        )


if __name__ == "__main__":
    main()
