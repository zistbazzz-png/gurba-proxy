import os, re, json
from urllib.parse import parse_qs
from datetime import datetime, timezone
import requests
from concurrent.futures import ThreadPoolExecutor

CHANNELS_FILE = "scraper/channels.txt"
OUTPUT = "proxies.json"
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; GurbaProxyBot/1.0)"}
TIMEOUT = 20

PROXY_RE = re.compile(
    r'(?:tg://proxy|https?://t\.me/proxy)\?([^\s"\'<>]+)',
    re.IGNORECASE
)

def load_channels():
    with open(CHANNELS_FILE, "r", encoding="utf-8") as f:
        return [l.strip() for l in f if l.strip() and not l.startswith("#")]

def fetch_channel(ch):
    try:
        r = requests.get(f"https://t.me/s/{ch}", headers=HEADERS, timeout=TIMEOUT)
        r.raise_for_status()
        return ch, r.text
    except Exception as e:
        print(f"[!] {ch}: {e}")
        return ch, ""

def parse_proxies(html, source):
    out = []
    seen = set()
    for m in PROXY_RE.finditer(html):
        qs = m.group(1).replace("&amp;", "&")
        p = parse_qs(qs)
        server = p.get("server", [None])[0]
        port = p.get("port", [None])[0]
        secret = p.get("secret", [None])[0]
        if not (server and port and secret):
            continue
        try:
            port = int(port)
        except ValueError:
            continue
        key = (server, port, secret)
        if key in seen:
            continue
        seen.add(key)
        out.append({"server": server, "port": port, "secret": secret, "source": source})
    return out

def load_existing():
    if not os.path.exists(OUTPUT):
        return {}
    try:
        with open(OUTPUT, "r", encoding="utf-8") as f:
            data = json.load(f)
        return {(p["server"], p["port"], p["secret"]): p for p in data}
    except Exception:
        return {}

def main():
    channels = load_channels()
    existing = load_existing()
    now = datetime.now(timezone.utc).isoformat()

    found = []
    with ThreadPoolExecutor(max_workers=5) as ex:
        for ch, html in ex.map(fetch_channel, channels):
            if not html:
                continue
            hits = parse_proxies(html, ch)
            print(f"[+] {ch}: {len(hits)} proxies")
            found.extend(hits)

    merged = dict(existing)
    new_count = 0
    for p in found:
        key = (p["server"], p["port"], p["secret"])
        if key in merged:
            merged[key]["last_seen"] = now
            merged[key]["source"] = p["source"]
        else:
            p["first_seen"] = now
            p["last_seen"] = now
            merged[key] = p
            new_count += 1

    result = sorted(merged.values(), key=lambda x: x.get("last_seen", ""), reverse=True)
    with open(OUTPUT, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    print(f"TOTAL: {len(result)} | NEW: {new_count}")

if __name__ == "__main__":
    main()
