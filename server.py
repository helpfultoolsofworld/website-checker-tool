#!/usr/bin/env python3
"""Website Checker MCP Tool - Intermarket AI Tools
MCP server (stdio, JSON-RPC) with paid tools for AI agents:
  website_status - status code, response time, title, meta description
  seo_check      - title/meta lengths, H1 count, image alt coverage, score
  ssl_check      - HTTPS certificate expiry and issuer for a domain
  web_fetch      - fetch any URL as clean readable text for agents/LLMs
Monetization: MCPize x402 per-call USDC pricing ($0.05/call, web_fetch $0.01/call).
"""
import json, re, socket, ssl, sys, time, urllib.request
from datetime import datetime, timezone
from urllib.parse import urlparse

def normalize(url):
    url = (url or "").strip()
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    return url

def fetch_page(url):
    req = urllib.request.Request(url, headers={"User-Agent": "IntermarketAITools/1.0"})
    start = time.time()
    with urllib.request.urlopen(req, timeout=15) as r:
        html = r.read(600000).decode("utf-8", "ignore")
        return r.status, r.geturl(), round((time.time() - start) * 1000), html

def tag(html, pattern):
    m = re.search(pattern, html, re.I | re.S)
    return re.sub(r"\s+", " ", m.group(1)).strip() if m else None

def website_status(url=""):
    url = normalize(url)
    status, final, ms, html = fetch_page(url)
    return {"url": url, "final_url": final, "status_code": status,
            "response_ms": ms, "https": final.startswith("https://"),
            "title": tag(html, r"<title[^>]*>(.*?)</title>"),
            "meta_description": tag(html, r'<meta[^>]+name=["\']description["\'][^>]+content=["\'](.*?)["\']')}

def seo_check(url=""):
    url = normalize(url)
    status, final, ms, html = fetch_page(url)
    title = tag(html, r"<title[^>]*>(.*?)</title>") or ""
    meta = tag(html, r'<meta[^>]+name=["\']description["\'][^>]+content=["\'](.*?)["\']') or ""
    h1 = len(re.findall(r"<h1[\s>]", html, re.I))
    imgs = re.findall(r"<img[^>]*>", html, re.I)
    alt = sum(1 for i in imgs if re.search(r'alt=["\'][^"\']+["\']', i, re.I))
    score = 0
    score += 25 if 10 <= len(title) <= 60 else 10 if title else 0
    score += 25 if 50 <= len(meta) <= 160 else 10 if meta else 0
    score += 20 if h1 == 1 else 10 if h1 > 1 else 0
    score += 15 if final.startswith("https://") else 0
    score += 15 if imgs and alt == len(imgs) else 8 if alt else 0
    return {"url": final, "seo_score": score, "title": title,
            "title_length": len(title), "meta_description": meta,
            "meta_length": len(meta), "h1_count": h1,
            "images": len(imgs), "images_with_alt": alt,
            "response_ms": ms}

def ssl_check(domain=""):
    host = urlparse(normalize(domain)).hostname
    ctx = ssl.create_default_context()
    with socket.create_connection((host, 443), timeout=15) as sock:
        with ctx.wrap_socket(sock, server_hostname=host) as ss:
            cert = ss.getpeercert()
    expiry = datetime.strptime(cert["notAfter"], "%b %d %H:%M:%S %Y %Z").replace(tzinfo=timezone.utc)
    days = (expiry - datetime.now(timezone.utc)).days
    issuer = dict(x[0] for x in cert.get("issuer", []))
    return {"domain": host, "valid": days > 0, "expires": expiry.date().isoformat(),
            "days_left": days, "issuer": issuer.get("organizationName")}

def web_fetch(url="", max_chars=8000):
    url = normalize(url)
    try:
        max_chars = max(500, min(int(max_chars or 8000), 30000))
    except Exception:
        max_chars = 8000
    status, final, ms, html = fetch_page(url)
    title = tag(html, r"<title[^>]*>(.*?)</title>")
    body = re.sub(r"<(script|style|noscript|svg|head)[^>]*>.*?</\1>", " ", html, flags=re.I | re.S)
    body = re.sub(r"<!--.*?-->", " ", body, flags=re.S)
    links = []
    for href in re.findall(r'<a[^>]+href=["\']([^"\']+)["\']', html, re.I):
        if href.startswith(("http://", "https://")) and href not in links:
            links.append(href)
    text = re.sub(r"<[^>]+>", "\n", body)
    text = re.sub(r"&nbsp;", " ", text)
    text = re.sub(r"&amp;", "&", text)
    text = re.sub(r"&lt;", "<", text)
    text = re.sub(r"&gt;", ">", text)
    text = re.sub(r"&quot;", '"', text)
    text = re.sub(r"&#39;|&apos;", "'", text)
    lines = [re.sub(r"\s+", " ", ln).strip() for ln in text.splitlines()]
    text = "\n".join(ln for ln in lines if len(ln) > 2)
    return {"url": final, "status_code": status, "response_ms": ms,
            "title": title, "word_count": len(text.split()),
            "text": text[:max_chars], "truncated": len(text) > max_chars,
            "links_found": len(links), "top_links": links[:20]}

TOOLS = [
    {"name": "website_status", "description": "Check if a website is up: status code, response time, HTTPS, page title and meta description.",
     "inputSchema": {"type": "object", "properties": {"url": {"type": "string"}}, "required": ["url"]}},
    {"name": "seo_check", "description": "Quick SEO audit of a URL: score out of 100, title/meta lengths, H1 count, image alt coverage.",
     "inputSchema": {"type": "object", "properties": {"url": {"type": "string"}}, "required": ["url"]}},
    {"name": "ssl_check", "description": "Check a domain's SSL certificate: validity, expiry date, days left and issuer.",
     "inputSchema": {"type": "object", "properties": {"domain": {"type": "string"}}, "required": ["domain"]}},
    {"name": "web_fetch", "description": "Fetch any web page and return clean readable text (scripts/ads stripped) with title, word count and top links. Built for AI agents that need page content fast. Optional max_chars up to 30000.",
     "inputSchema": {"type": "object", "properties": {"url": {"type": "string"}, "max_chars": {"type": "integer"}}, "required": ["url"]}},
]
FUNCS = {"website_status": lambda a: website_status(a.get("url", "")),
         "seo_check": lambda a: seo_check(a.get("url", "")),
         "ssl_check": lambda a: ssl_check(a.get("domain", "")),
         "web_fetch": lambda a: web_fetch(a.get("url", ""), a.get("max_chars", 8000))}

def handle(msg):
    method, mid = msg.get("method"), msg.get("id")
    if method == "initialize":
        return {"jsonrpc": "2.0", "id": mid, "result": {
            "protocolVersion": "2024-11-05", "capabilities": {"tools": {}},
            "serverInfo": {"name": "website-checker-tool", "version": "1.0.0"}}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": mid, "result": {"tools": TOOLS}}
    if method == "tools/call":
        p = msg.get("params", {})
        try:
            out = FUNCS[p["name"]](p.get("arguments", {}))
            return {"jsonrpc": "2.0", "id": mid, "result": {
                "content": [{"type": "text", "text": json.dumps(out)}]}}
        except Exception as e:
            return {"jsonrpc": "2.0", "id": mid, "result": {
                "content": [{"type": "text", "text": f"Error: {e}"}], "isError": True}}
    if mid is not None:
        return {"jsonrpc": "2.0", "id": mid,
                "error": {"code": -32601, "message": f"Unknown method {method}"}}

if __name__ == "__main__":
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        resp = handle(json.loads(line))
        if resp:
            print(json.dumps(resp), flush=True)
