# infinity webring

A webring hosted on GitHub Pages using only static HTML meta-refresh redirects (no CSS, no JS).

Members link to:

    https://infinity-webring.github.io/infinity-webring/<percent-encoded member URL>/prev
    https://infinity-webring.github.io/infinity-webring/<percent-encoded member URL>/next

e.g. `.../https%3A%2F%2Fexample.com%2F/next`. Encode the URL exactly as listed in `sites.txt`
(trailing slash optional).

## Joining

Add your URL to `sites.txt` (one per line, ring order) and open a pull request.

## How it works

`build.py` reads `sites.txt` and writes `_site/`. The host percent-decodes the request path
and merges repeated slashes, so `/https%3A%2F%2Fexample.com%2F/next` is served from
`_site/https:/example.com/next.html`. The workflow in `.github/workflows/pages.yml` builds and
deploys on every push to `main` (set Pages source to "GitHub Actions" in repo settings).

Build locally: `python3 build.py`
