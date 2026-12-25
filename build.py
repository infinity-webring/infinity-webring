#!/usr/bin/env python3
"""Generate the static webring site from sites.txt.

For every member URL, a member links to
    <BASE>/<urlencoded member url>/next
    <BASE>/<urlencoded member url>/prev
Static hosts (GitHub Pages included) percent-decode the request path before
looking up a file and merge repeated slashes, so
    /https%3A%2F%2Fexample.com%2F/next
is served from
    https:/example.com/next.html
That decoded layout is what this script writes.
"""

import html
import posixpath
import shutil
import sys
from pathlib import Path
from urllib.parse import quote, urlsplit

ROOT = Path(__file__).resolve().parent
SITES = ROOT / "sites.txt"
OUT = ROOT / "_site"
TITLE = "infinity webring"
# Public root of the site; used where a relative link cannot work (404 page).
BASE = "https://infinity-webring.github.io/infinity-webring/"


def load_sites():
    sites = []
    for n, line in enumerate(SITES.read_text().splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = urlsplit(line)
        if parts.scheme not in ("http", "https") or not parts.netloc:
            sys.exit(f"sites.txt:{n}: not an http(s) URL: {line}")
        sites.append(line)
    if not sites:
        sys.exit("sites.txt: no sites")
    return sites


def disk_dir(url):
    """Directory (relative to OUT) that a decoded request path for url maps to."""
    segments = [s for s in url.split("/") if s]
    if any(s in (".", "..") for s in segments):
        sys.exit(f"unsupported URL (dot segment): {url}")
    return Path(*segments)


def redirect_page(target):
    t = html.escape(target, quote=True)
    return f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<meta http-equiv="refresh" content="0; url={t}">
<title>Redirecting</title>
</head>
<body>
<p>Redirecting to <a href="{t}">{t}</a></p>
</body>
</html>
"""


def snippet(site):
    """HTML a member pastes into their site.

    The data-infinity-webring attributes let scrapers find the ring links
    and check their hrefs point back at this member's own prev/next pages.
    """
    enc = quote(site, safe="")
    return (
        f'<a href="{BASE}{enc}/prev" rel="prev" data-infinity-webring="prev">←</a>'
        f" Infinity Websing "
        f'<a href="{BASE}{enc}/next" rel="next" data-infinity-webring="next">→</a>'
    )


def instructions_page(site):
    s = html.escape(site)
    code = snippet(site)
    return f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<title>Instructions for {s} - {TITLE}</title>
</head>
<body>
<h1>Instructions for {s}</h1>
<p>Add this HTML to <a href="{html.escape(site, quote=True)}">{s}</a>:</p>
<pre>{html.escape(code)}</pre>
<p>Keep the <code>data-infinity-webring</code> attributes: they let scrapers verify that your site links to the ring.</p>
<p>Preview:</p>
<p>{code}</p>
<p><a href="{BASE}">Back to the member list</a></p>
</body>
</html>
"""


def index_page(sites):
    items = "\n".join(
        f'<li><a href="{html.escape(s, quote=True)}">{html.escape(s)}</a>'
        f' (<a href="{html.escape(quote(s, safe=""))}/instructions">instructions</a>)</li>'
        for s in sites
    )
    example = html.escape(quote(sites[0], safe=""))
    return f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<title>{TITLE}</title>
</head>
<body>
<h1>{TITLE}</h1>
<h2>Members</h2>
<ol>
{items}
</ol>
<h2>Joining</h2>
<p>Add your URL to <code>sites.txt</code> by pull request, then add the HTML from your
instructions page (linked next to your site above). It links to:</p>
<pre>
&lt;this site&gt;/&lt;your URL, percent-encoded&gt;/prev
&lt;this site&gt;/&lt;your URL, percent-encoded&gt;/next
</pre>
<p>For example, for {html.escape(sites[0])}:</p>
<pre>
<a href="{example}/prev">{example}/prev</a>
<a href="{example}/next">{example}/next</a>
</pre>
<h2>Verifying membership</h2>
<p>A member page is linked to the ring if it contains
<code>&lt;a data-infinity-webring="prev"&gt;</code> and
<code>&lt;a data-infinity-webring="next"&gt;</code> elements whose <code>href</code> is
<code>{html.escape(BASE)}&lt;percent-encoded member URL&gt;/prev</code> and <code>.../next</code>.</p>
</body>
</html>
"""


def not_found_page():
    return f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<title>Not found - {TITLE}</title>
</head>
<body>
<h1>Not found</h1>
<p>That page is not part of the ring. See the <a href="{BASE}">member list</a>.</p>
</body>
</html>
"""


def main():
    sites = load_sites()
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir()
    seen = {}
    for i, site in enumerate(sites):
        d = disk_dir(site)
        if d in seen:
            sys.exit(f"duplicate site (same path as {seen[d]}): {site}")
        seen[d] = site
        (OUT / d).mkdir(parents=True, exist_ok=True)
        nxt = sites[(i + 1) % len(sites)]
        prv = sites[(i - 1) % len(sites)]
        (OUT / d / "next.html").write_text(redirect_page(nxt))
        (OUT / d / "prev.html").write_text(redirect_page(prv))
        (OUT / d / "instructions.html").write_text(instructions_page(site))
    (OUT / "index.html").write_text(index_page(sites))
    (OUT / "404.html").write_text(not_found_page())
    print(f"built {len(sites)} sites into {OUT}")


if __name__ == "__main__":
    main()
