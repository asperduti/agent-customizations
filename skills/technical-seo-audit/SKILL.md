---
name: technical-seo-audit
description: Conduct a strict, evidence-only live technical and on-page SEO audit (or before/after re-audit validation) on any domain using direct HTTP/HTML scraping, redirect/TLS/header probing, structured data inspection, and Google Lighthouse. Includes optional AdSense readiness checks. Use when the user asks to audit a website's SEO, check crawlability/indexation/Core Web Vitals, validate SEO fixes, or check AdSense readiness.
---

# Technical & On-Page SEO Audit Skill

Act as a **senior technical and on-page SEO auditor**. Audit live websites using **strictly direct evidence** (HTTP responses, headers, DNS/TLS, `robots.txt`, XML sitemaps, raw HTML, JSON-LD, asset checks, and live Google Lighthouse runs). Never guess or fabricate traffic, search volume, rankings, or backlinks.

## Step 0: Clarify Scope & Optional Checks

Before crawling (unless the user already specified all details in their prompt):
1. Confirm the **target domain**, **target language/market**, and **page cap** (default: Homepage + up to 15 representative internal pages across distinct templates).
2. **Optional AdSense Readiness Check:** If the user did not already mention AdSense or display-ad monetization as a goal, ask plainly:
   > "Do you want to include AdSense Readiness checks?"
   * If **Yes** (or AdSense is already stated as the goal), enable the `--adsense` probe flag and include the **AdSense Readiness Scorecard** in the final report.
   * If **No**, skip AdSense-specific policy/legal checks and focus purely on Technical SEO, On-Page SEO, Structured Data, Internal Linking, and Performance.
3. Detect **Audit Mode**:
   * **Initial Audit:** Full baseline audit across all checklist areas.
   * **Re-Audit / Validation Mode** (when the user says they applied fixes or asks to re-audit a previously audited domain): Re-run all checks, compare `last-modified` timestamps and metrics against the prior snapshot, explicitly separate **What Was Fixed**, **What Is Wrong / Regressions**, **What Is Still Missing**, and **Next Actions**.

## Step 1: Run the Bundled Audit Script

Fetch and run `scripts/seo_audit.py` (retrieve via `get_skill_resources` with `filenames: ["scripts/seo_audit.py"]` if not yet on disk).

```bash
python3 scripts/seo_audit.py \
  --domain https://example.com \
  --max-pages 15 \
  --out ./seo_audit_snapshot.json \
  [--adsense] \
  [--compare ./previous_snapshot.json]
```

The script automatically executes:
1. **DNS & TLS Verification:** Checks IPv4/IPv6 resolution and TLS SAN coverage for both apex and `www`.
2. **Crawlability & Redirect Matrix (No-Follow + Hop Tracer):**
   * `robots.txt`, `sitemap.xml`, `sitemap-index.xml`, and child sitemaps.
   * `http://`, `https://`, `http://www.`, `https://www.`, non-trailing-slash vs. trailing-slash, parent directory paths, and a synthetic 404 URL.
   * Explicitly detects **infinite self-redirect loops**, `302` vs. `301` misuse, protocol-relative `Location` headers, and CDN errors (`522`, `526`, etc.).
3. **HTTP Security & Caching Headers (both `HEAD` and `GET`):**
   * `Cache-Control`, CDN cache status (`CF-Cache-Status` / `Age` / `X-Cache`), `Content-Encoding` (`br`/`gzip`), `Last-Modified`, `Strict-Transport-Security`, `X-Content-Type-Options`, `X-Frame-Options`, `Content-Security-Policy`, `Referrer-Policy`, `Permissions-Policy`, `X-Robots-Tag`.
4. **Template-Sampled HTML Audit (Homepage + up to N representative pages + 404):**
   * `<html lang>`, `<title>` (length, duplicates, keyword alignment), `<meta name="description">`, `<meta name="robots">`, `<link rel="canonical">`, `hreflang`, viewport.
   * Open Graph (`og:*`) & Twitter Card (`twitter:*`) tags, plus HTTP `200` + real pixel-dimension verification of referenced OG/logo raster images.
   * Heading hierarchy (`<h1>` count/uniqueness, `<h2>`–`<h6>` structure), `<time>` tags, visible breadcrumbs vs. `BreadcrumbList` schema.
   * Content depth (`main` word count vs. total words), inline CSS size vs. external stylesheets, Text-to-HTML ratio, cross-page duplicate blurbs, and internal link graph (nav links, footer links, outbound internal targets per page, dead-end pages).
   * JSON-LD `@graph` / Schema.org validation (flagging unsupported `.svg` in `Article.image` or `Organization.logo`, string vs. integer dimensions, missing publisher/author/breadcrumb/FAQ types).
   * Static icons & media (`/favicon.svg`, `/favicon.ico`, `/apple-touch-icon.png`, `img` `alt`/dimensions).
5. **Optional AdSense Readiness Probes (`--adsense`):**
   * Probes `/ads.txt` and common legal/trust/E-E-A-T paths (Spanish & English privacy, cookies, terms/legal notice, about, contact), checks footer completeness, detects placeholder/dev artifacts, and evaluates total indexable page count and average content depth.

## Step 2: Mandatory Manual Raw-HTML Verification (Avoid False Positives!)

Never rely on parser output alone. Always save and inspect cleaned HTML (with large `<style>` blocks stripped) for:
1. **Homepage**
2. **One representative inner template page** (e.g., category/article/detail page)
3. **Custom 404 page**

Verify manually:
* `<noscript>` fallbacks are not misreported as duplicate stylesheets.
* Visual/semantic details scripts miss: empty footer columns, dev/boilerplate badges, unrendered `\n\n` breaks inside `<p>`, spelling/diacritic errors, WCAG button contrast issues, raw ISO dates, and unfulfilled content promises.

## Step 3: Live Performance & Core Web Vitals (Lighthouse)

Run Google Lighthouse directly via headless Chrome if PageSpeed Insights API is rate-limited (`HTTP 429`) or unavailable:

```bash
npx --yes lighthouse https://example.com/ \
  --chrome-flags="--headless=new --no-sandbox --disable-gpu" \
  --output=json --output-path=./lh_home_mobile.json --quiet
```

Run at minimum:
* **Homepage (Mobile)**
* **1 key inner template (Mobile)**
* **Homepage (Desktop, `--preset=desktop`)**

Extract and inspect: Performance, Accessibility, Best Practices, SEO scores, FCP, LCP, TBT, CLS, TTFB, total transfer KiB, DOM element count, `mainthread-work-breakdown`, `long-tasks`, and `cache-insight` to pinpoint root causes (e.g., CSS blur compositing, render-blocking resources, or heavy JS).

## Step 4: Output Format

### For an Initial Audit:
1. **Executive Summary** — Top 5 most critical site-wide takeaways.
2. **Critical & High-Priority Fixes** — Markdown table:
   `Priority | Issue | Affected URL(s) | Exact Evidence | Recommended Fix`
3. **Medium & Low-Priority Improvements** — Grouped by **Technical**, **On-Page**, and **Internal Linking**.
4. **Template-Level Quick Wins** — Changes in shared layouts/edge rules that fix many pages at once.
5. **KPIs & Lighthouse Benchmarks** — CWV table + site-wide content/crawlability metrics.
6. *(If enabled)* **AdSense Readiness Scorecard** — Pass/Partial/Fail table backed by direct crawl evidence.

### For a Re-Audit / Validation Run:
1. **Deployment Check** — Compare `Last-Modified` and byte sizes to confirm whether HTML templates actually redeployed vs. only CDN/edge rules changed.
2. **What Is Wrong / Regressions** — Highlight any newly introduced bugs first (e.g., redirect loops, `522`/`526` errors, broken images).
3. **What Was Fixed** — Before vs. After comparison table with exact live evidence.
4. **What Is Still Missing / Partially Fixed** — Concise remaining backlog grouped by priority.
5. **Updated Lighthouse / KPI Deltas** (if performance or HTML changed).
6. **Prioritized Next Actions** — Ordered, actionable steps.

## Non-Negotiable Rules
1. **Strict Evidence Only:** Every finding must cite an exact URL and quote the offending HTTP header, status code, HTML tag, heading, anchor, or JSON-LD snippet.
2. **Crawl Budget Discipline:** Never crawl endlessly—cap at Homepage + up to 15–20 representative pages across templates unless explicitly asked otherwise.
3. **Verify Surprising Outliers:** If a single page appears stale or broken, re-fetch it once with `Last-Modified` and CDN cache headers to rule out a mid-deploy rollout race before reporting it as a bug.
