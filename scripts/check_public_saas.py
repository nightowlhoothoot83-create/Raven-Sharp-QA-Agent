"""Bounded, read-only, provider-free SaaS public smoke checks."""
from dataclasses import dataclass
from html.parser import HTMLParser
import json
import sys
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler

MAX_BYTES = 750_000
TIMEOUT = 15

@dataclass(frozen=True)
class Target:
    label: str
    url: str
    title: str = ""
    fields: tuple = ()

TARGETS = (
    Target("Raven Hub", "https://raven-sharp.com/", "Raven Sharp"),
    Target("POD", "https://pod.raven-sharp.com/", "POD Suite"),
    Target("POD entry", "https://ravensharppod.pages.dev/pipeline", "POD Suite"),
    Target("Image Optimiser", "https://opt.raven-sharp.com/", "Image Optimiser"),
    Target("Image Optimiser entry", "https://raven-sharp-image-optimiser-and-upscaler.pages.dev/login", "Image Optimiser"),
    Target("Book Creator", "https://books.raven-sharp.com/", "Book Creator"),
    Target("Ad Manager", "https://ads.raven-sharp.com/", "Ad Manager"),
    Target("Content Creator", "https://content.raven-sharp.com/", "Content Creator"),
    Target("Content Creator entry", "https://content.raven-sharp.com/studio-v2", "Content Creator"),
    Target("Cleaner", "https://cleaner.raven-sharp.com/", "AI File Manager"),
    Target("Cleaner entry", "https://cleaner.raven-sharp.com/app", "AI File Manager"),
    Target("Cleaner health", "https://cleaner.raven-sharp.com/api/health", fields=(("ok", True), ("service", "raven-sharp-smart-cleaner"))),
    Target("Content capabilities", "https://content.raven-sharp.com/api/v2/capabilities", fields=(("brand_profiles", True), ("book_creator_handoff", True))),
    Target("Store Ops gate", "https://raven-sharp-store-ops.ascensiondigitalagency.workers.dev/health", fields=(("ok", True), ("explicitPublishGate", True), ("autonomousPublish", False))),
)

def origin(url):
    p = urlsplit(url)
    return p.scheme.lower(), p.hostname, p.port or 443

class SameOriginRedirect(HTTPRedirectHandler):
    max_redirections = 4
    max_repeats = 2

    def redirect_request(self, request, fp, code, msg, headers, newurl):
        if origin(newurl) != origin(request.full_url) or urlsplit(newurl).username or urlsplit(newurl).password:
            raise ValueError("Unexpected cross-origin redirect")
        return super().redirect_request(request, fp, code, msg, headers, newurl)

class TitleReader(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.in_title = False
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag == "title":
            self.in_title = True

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False

    def handle_data(self, data):
        if self.in_title:
            self.parts.append(data)

def fetch(url):
    if urlsplit(url).scheme != "https":
        raise ValueError("Only HTTPS targets permitted")
    request = Request(url, headers={"User-Agent": "Raven-Public-Health/1.0", "Accept": "text/html,application/json"})
    with build_opener(SameOriginRedirect()).open(request, timeout=TIMEOUT) as response:
        return (response.status, response.geturl(), response.headers.get("Content-Type", ""), response.read(MAX_BYTES + 1))

def check(target, getter=fetch):
    try:
        status, final, media, body = getter(target.url)
        if status != 200:
            raise ValueError(f"HTTP {status}")
        if origin(final) != origin(target.url):
            raise ValueError("Unexpected final origin")
        if len(body) > MAX_BYTES:
            raise ValueError("Response too large")
        media = media.split(";", 1)[0].strip().lower()
        if target.fields:
            if media != "application/json":
                raise ValueError("Expected JSON")
            obj = json.loads(body)
            if not isinstance(obj, dict):
                raise ValueError("Expected JSON object")
            for key, value in target.fields:
                actual = obj.get(key)
                if type(actual) is not type(value) or actual != value:
                    raise ValueError(f"Unexpected {key}")
        else:
            if media != "text/html":
                raise ValueError("Expected HTML")
            reader = TitleReader()
            reader.feed(body.decode("utf-8", errors="replace"))
            title = " ".join(reader.parts).strip()
            if target.title.casefold() not in title.casefold():
                raise ValueError("Expected product title missing")
        return "PASS-PUBLIC", "Public contract only"
    except (OSError, ValueError, TypeError, UnicodeError) as exc:
        # Never dump response bodies, headers, credentials, or redirects.
        return "FAIL-PUBLIC", str(exc).splitlines()[0][:180]

def main():
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(check, TARGETS))
    print("| Public surface | Result | Detail |")
    print("|---|---|---|")
    for target, (status, detail) in zip(TARGETS, results):
        print(f"| {target.label} | {status} | {detail.replace('|', '/')} |")
    print("\nPublic-only result: does not establish login, account isolation, generation, billing, publishing, revenue, or browser layout.")
    return int(any(status != "PASS-PUBLIC" for status, _ in results))

if __name__ == "__main__":
    sys.exit(main())
