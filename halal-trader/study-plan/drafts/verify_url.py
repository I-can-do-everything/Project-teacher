"""Verify that a resource URL exists, through the session proxy, and print its title.

Usage: python3 verify_url.py URL [URL ...]
Prints one line per URL:  OK <status> <url> :: <title>   or   FAIL <status-or-error> <url>
YouTube videos and playlists are checked with the oEmbed endpoint, which returns the real
title without JavaScript; other pages are fetched with GET and the <title> is extracted.
"""
import html, json, re, subprocess, sys, urllib.parse

UA = "halal-trader-research"
BAD_TITLES = re.compile(r"not found|404|page doesn.t exist|unavailable", re.I)


def fetch(url):
    out = subprocess.run(
        ["curl", "-sL", "--max-time", "40", "-A", UA, "-o", "/dev/stdout", "-w", "\n%{http_code} %{url_effective}", url],
        capture_output=True,
    )
    body, _, tail = out.stdout.rpartition(b"\n")
    parts = tail.decode(errors="replace").split(" ", 1)
    code = parts[0] if parts and parts[0].isdigit() else "000"
    final = parts[1] if len(parts) > 1 else url
    return code, final, body


def check(url):
    host = urllib.parse.urlparse(url).netloc.lower()
    if "youtube.com" in host or "youtu.be" in host:
        oembed = "https://www.youtube.com/oembed?format=json&url=" + urllib.parse.quote(url, safe="")
        code, _, body = fetch(oembed)
        if code == "200":
            try:
                return f"OK {code} {url} :: {json.loads(body)['title']}"
            except (ValueError, KeyError):
                return f"FAIL oembed-unparseable {url}"
        return f"FAIL {code} {url}"
    code, final, body = fetch(url)
    if code != "200":
        return f"FAIL {code} {url}"
    if body[:5] == b"%PDF-":
        return f"OK {code} {url} :: (PDF, {len(body)//1024} KB)"
    text = body.decode("utf-8", errors="replace")
    m = re.search(r"(?is)<title[^>]*>(.*?)</title>", text)
    title = html.unescape(re.sub(r"\s+", " ", m.group(1))).strip() if m else "(no title)"
    if BAD_TITLES.search(title):
        return f"FAIL bad-title {url} :: {title}"
    note = f"  [redirected to {final}]" if final.rstrip("/") != url.rstrip("/") else ""
    return f"OK {code} {url} :: {title}{note}"


if __name__ == "__main__":
    for u in sys.argv[1:]:
        print(check(u), flush=True)
