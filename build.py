#!/usr/bin/env python3
"""Generate the static webring site from sites/.

Each member is one file in sites/ whose name is the percent-encoded member
URL (file contents are ignored). Ring order is filename order.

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
import shutil
import sys
import traceback
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit

ROOT = Path(__file__).resolve().parent
SITES = ROOT / "sites"
OUT = ROOT / "_site"
TITLE = "infinity webring"
# Public root of the site; used where a relative link cannot work (404 page).
BASE = "https://infinity-webring.github.io/infinity-webring/"
REPO = "infinity-webring/infinity-webring"
BRANCH = "main"
FETCH_TIMEOUT = 15  # seconds per member page
FETCH_LIMIT = 5 * 1024 * 1024  # bytes read per member page


WARNINGS = []


def warn(file, msg):
    """Record a problem with one member file; that member is skipped."""
    WARNINGS.append(msg)
    # GitHub Actions annotation (shows on the run summary and PR diff).
    print(f"::warning file=sites/{file}::{msg}")


def load_sites():
    """Return [(url, out_dir)], skipping (with a warning) bad or duplicate files."""
    sites = []
    seen = {}
    for f in sorted(SITES.iterdir()):
        if f.name.startswith("."):
            continue
        url = unquote(f.name)
        parts = urlsplit(url)
        if parts.scheme not in ("http", "https") or not parts.netloc:
            warn(f.name, f"skipped: not a percent-encoded http(s) URL: {f.name}")
            continue
        d = disk_dir(url)
        if d is None:
            warn(f.name, f"skipped: unsupported URL (dot segment): {url}")
            continue
        if d in seen:
            warn(f.name, f"skipped: duplicate of {seen[d]}: {url}")
            continue
        seen[d] = url
        sites.append((url, d))
    if not sites:
        sys.exit("sites/: no valid sites")
    return sites


class RingLinkParser(HTMLParser):
    """Collect hrefs of <a data-infinity-webring="prev|next">."""

    def __init__(self):
        super().__init__()
        self.links = {"prev": [], "next": []}

    def handle_starttag(self, tag, attrs):
        if tag != "a":
            return
        a = dict(attrs)
        kind = a.get("data-infinity-webring")
        if kind in self.links and a.get("href"):
            self.links[kind].append(a["href"])


def path_key(url):
    """Compare URLs the way the host resolves them: decoded, slashes merged."""
    return [p for p in unquote(url).split("/") if p]


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "infinity-webring-checker"})
    with urllib.request.urlopen(req, timeout=FETCH_TIMEOUT) as r:
        body = r.read(FETCH_LIMIT)
        charset = r.headers.get_content_charset() or "utf-8"
    return body.decode(charset, errors="replace")


def is_linked(site):
    """True if the page at site has both ring links pointing at its own prev/next.

    A site that fails to load counts as not linked.
    """
    try:
        page = fetch(site)
    except Exception as e:
        print(f"::notice::{site}: could not load ({e}); showing instructions")
        return False
    parser = RingLinkParser()
    parser.feed(page)
    enc = quote(site, safe="")
    for kind in ("prev", "next"):
        want = path_key(f"{BASE}{enc}/{kind}")
        if not any(path_key(h) == want for h in parser.links[kind]):
            print(f"::notice::{site}: no {kind} ring link; showing instructions")
            return False
    return True


def find_linked(sites):
    """Set of sites that link to the ring. On any unexpected failure, return an
    empty set so that instructions are shown for everyone."""
    try:
        with ThreadPoolExecutor(max_workers=16) as pool:
            results = list(pool.map(is_linked, sites))
        return {s for s, ok in zip(sites, results) if ok}
    except Exception:
        traceback.print_exc()
        print("::warning::link check failed; showing instructions for all sites")
        return set()


def disk_dir(url):
    """Directory (relative to OUT) that a decoded request path for url maps to."""
    segments = [s for s in url.split("/") if s]
    if any(s in (".", "..") for s in segments):
        return None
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
        f" Infinity Webring "
        f'<a href="{BASE}{enc}/next" rel="next" data-infinity-webring="next">→</a>'
    )


def instructions_page(site):
    s = html.escape(site)
    code = snippet(site)
    return f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<meta name="robots" content="noindex">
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


def index_page(sites, linked):
    def item(s):
        li = f'<li><a href="{html.escape(s, quote=True)}">{html.escape(s)}</a>'
        if s not in linked:
            li += f' (<a href="{html.escape(quote(s, safe=""))}/instructions">instructions</a>)'
        return li + "</li>"

    items = "\n".join(item(s) for s in sites)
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
<form id="join">
<label>Your site URL: <input id="join-url" type="url" placeholder="https://example.com/" required></label>
<button type="submit">Open pull request</button>
</form>
<p>This opens GitHub with a new file in <code>sites/</code> named after your URL; press
"Propose changes", then "Create pull request". Once merged, add the HTML from your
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
<script>
document.getElementById("join").addEventListener("submit", function (e) {{
  e.preventDefault();
  var raw = document.getElementById("join-url").value.trim();
  var u;
  try {{ u = new URL(raw); }} catch (_) {{ alert("Not a valid URL"); return; }}
  if (u.protocol !== "http:" && u.protocol !== "https:") {{ alert("URL must be http(s)"); return; }}
  // Match Python's quote(safe=""): also escape !'()*
  var name = encodeURIComponent(raw).replace(/[!'()*]/g, function (c) {{
    return "%" + c.charCodeAt(0).toString(16).toUpperCase();
  }});
  var q = new URLSearchParams({{
    filename: name,
    value: raw + "\\n",
    message: "Add " + raw,
    description: "Add " + raw + " to the Infinity Webring."
  }});
  window.location.href = "https://github.com/{REPO}/new/{BRANCH}/sites?" + q.toString();
}});
</script>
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
    # --strict: exit non-zero if any member file was skipped (used by the
    # separate check workflow, so problems are visible without blocking deploy).
    # --offline: skip fetching member sites; show instructions for all.
    strict = "--strict" in sys.argv[1:]
    offline = "--offline" in sys.argv[1:]
    entries = load_sites()
    sites = [url for url, _ in entries]
    linked = set() if offline else find_linked(sites)
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir()
    for i, (site, d) in enumerate(entries):
        (OUT / d).mkdir(parents=True, exist_ok=True)
        nxt = sites[(i + 1) % len(sites)]
        prv = sites[(i - 1) % len(sites)]
        (OUT / d / "next.html").write_text(redirect_page(nxt))
        (OUT / d / "prev.html").write_text(redirect_page(prv))
        if site not in linked:
            (OUT / d / "instructions.html").write_text(instructions_page(site))
    (OUT / "index.html").write_text(index_page(sites, linked))
    (OUT / "404.html").write_text(not_found_page())
    print(f"built {len(sites)} sites into {OUT} ({len(WARNINGS)} skipped, {len(linked)} linked)")
    if strict and WARNINGS:
        sys.exit(1)


if __name__ == "__main__":
    main()
