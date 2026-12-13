"""Scrape the plugins4free instrument catalog into local JSON files.

Resumable: each category is written to tools/p4f/<slug>.json as soon as it
finishes; already-finished categories are skipped on later runs.  A combined
tools/plugins4free_catalog.json is regenerated at the end (or with --merge).

Usage: .venv/bin/python tools/scrape_plugins4free.py
"""

import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request

BASE = "https://plugins4free.com"
OUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "p4f")

CATEGORIES = [
    "Drumkits", "Drumsynths", "Drum_machines", "Single_drums",
    "Groove-seq", "Percussions",
    "Guitar-Bass", "Piano-Strings", "Brass-Wind", "Folk-Ethnic",
    "orchestral",
    "SF2-Wav", "Loop-Scratch",
    "Analog", "Monophonic", "Seq-Arp", "Modular", "FM", "Wavetable",
    "Ambient", "Lo-fi", "Hybrid-Other", "Misc.",
    "Synthesizers", "Keyboards", "Organs", "Strings",
]

HEADERS = {
    "User-Agent": ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                   "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"),
    "X-Requested-With": "XMLHttpRequest",
}

CARD_RE = re.compile(
    r'<a href="(?P<href>/plugin/\d+)" class="plugin-card">.*?'
    r'<div class="plugin-name">(?P<name>.*?)</div>\s*'
    r'<div class="plugin-fx">(?P<desc>.*?)</div>\s*'
    r'(?P<body>.*?)</a>',
    re.S)

OS_RE = re.compile(r'<span class="os-label">(?P<os>.*?)</span>')
FMT_RE = re.compile(r'<span class="fmt-label">(?P<fmt>.*?)</span>')
DEV_RE = re.compile(r'<div class="dev-name">(?P<dev>.*?)</div>', re.S)


def fetch(url):
    req = urllib.request.Request(url, headers=HEADERS)
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return resp.read().decode("utf-8", "replace")
        except Exception as exc:
            print("   retry %d (%s)" % (attempt + 1, exc), flush=True)
            time.sleep(1.5 * (attempt + 1))
    return None


def strip_tags(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", html)).strip()


def parse_cards(html):
    out = []
    for m in CARD_RE.finditer(html):
        body = m.group("body")
        dev = DEV_RE.search(body)
        out.append({
            "name": strip_tags(m.group("name")),
            "desc": strip_tags(m.group("desc")),
            "os": [strip_tags(x) for x in OS_RE.findall(body)],
            "fmt": [strip_tags(x) for x in FMT_RE.findall(body)],
            "dev": strip_tags(dev.group("dev")) if dev else "",
            "url": BASE + m.group("href"),
        })
    return out


def scrape_category(slug):
    plugins = []
    page = 1
    last = 1
    while page <= last:
        query = urllib.parse.urlencode({"sort": "name", "page": page,
                                        "ajax": "1"})
        url = "%s/instruments/%s?%s" % (BASE, urllib.parse.quote(slug), query)
        raw = fetch(url)
        if raw is None:
            print("  !! could not fetch %s page %d" % (slug, page), flush=True)
            return None
        try:
            data = json.loads(raw)
        except ValueError:
            print("  !! bad JSON for %s page %d" % (slug, page), flush=True)
            return None
        last = int(data.get("lastPage") or 1)
        chunk = parse_cards(data.get("html") or "")
        if not chunk:
            print("  !! no cards parsed for %s page %d" % (slug, page),
                  flush=True)
            return None
        plugins.extend(chunk)
        print("  %s page %d/%d (total %d)" % (slug, page, last, len(plugins)),
              flush=True)
        page += 1
        time.sleep(0.3)
    for p in plugins:
        p["category"] = slug
    return plugins


def merge():
    catalog = []
    for slug in CATEGORIES:
        path = os.path.join(OUT_DIR, slug + ".json")
        if os.path.exists(path):
            with open(path, encoding="utf-8") as fh:
                catalog.extend(json.load(fh))
    out = os.path.join(os.path.dirname(OUT_DIR), "plugins4free_catalog.json")
    with open(out, "w", encoding="utf-8") as fh:
        json.dump({"source": BASE + "/instruments/", "count": len(catalog),
                   "plugins": catalog}, fh, indent=1, ensure_ascii=False)
    print("merged %d plugins -> %s" % (len(catalog), out))


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    if "--merge" in sys.argv:
        merge()
        return 0
    for slug in CATEGORIES:
        path = os.path.join(OUT_DIR, slug + ".json")
        if os.path.exists(path):
            print("== %s (cached)" % slug, flush=True)
            continue
        print("== %s" % slug, flush=True)
        plugins = scrape_category(slug)
        if plugins is None:
            print("  -- leaving %s for a later run" % slug, flush=True)
            continue
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(plugins, fh, indent=1, ensure_ascii=False)
        time.sleep(0.2)
    merge()
    return 0


if __name__ == "__main__":
    sys.exit(main())
