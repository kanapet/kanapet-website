"""Read back the deployed manifest, canonical locale URLs, discovery files and confirmed assets."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import re
import time
from urllib.parse import urlsplit
import urllib.request
from xml.etree import ElementTree as ET

from build_bilingual import LANG, SITE, prefix

ROOT = Path(__file__).resolve().parents[1]


def checks():
    """Public route -> (static file, expected HTML language or None)."""
    files = {'data/products.json', 'js/data.js', 'js/main.js', 'js/language.js',
             'css/style.css', 'css/language.css', 'robots.txt'}
    approved = json.loads((ROOT / 'content/confirmed-products.json').read_text(encoding='utf-8'))
    files.update(approved['images'])
    routes = {}
    for code, lang in LANG.items():
        root = prefix(code)
        sitemap = (root + '/sitemap.xml').lstrip('/')
        files.update([sitemap, (root + '/llms.txt').lstrip('/')])
        if root:
            files.add('js/' + lang + '.js')
        items = ET.parse(ROOT / 'public' / sitemap).findall('.//{*}loc')
        if not items:
            raise ValueError(f'Empty {lang} sitemap')
        for item in items:
            route = urlsplit(item.text).path
            if item.text != SITE + route or not route.startswith(root + '/') or route in routes:
                raise ValueError(f'Bad {lang} URL {item.text}')
            path = route.lstrip('/') + ('index.html' if route.endswith('/') else '')
            routes[route] = (path, lang)
    for slug in approved['products']:
        if '/product/' + slug + '.html' not in routes:
            raise ValueError('Missing confirmed page ' + slug)
    routes.update({'/' + key: (key, None) for key in sorted(files)})
    return routes


def verify(base, retries):
    if retries < 1:
        raise ValueError('At least one verification attempt is required')
    expected = json.loads((ROOT / 'public/release.json').read_text(encoding='utf-8'))
    routes = checks()
    pending = set(routes)

    def fetch(route):
        req = urllib.request.Request(base.rstrip('/') + route + '?release=' + expected['id'], headers={
            'User-Agent': 'Mozilla/5.0 (compatible; KanapetReleaseCheck/1.0)',
            'Accept': '*/*', 'Cache-Control': 'no-cache'})
        with urllib.request.urlopen(req, timeout=20) as response:
            if response.status != 200 or urlsplit(response.geturl()).path != route:
                raise ValueError(f'Unexpected response or redirect for {route}')
            data = response.read()
            if route == '/release.json':
                if json.loads(data) != expected:
                    raise ValueError('Deployed manifest differs')
                return
            path, lang = routes[route]
            # The Worker may insert the current published media before delivery.
            source_hash = response.headers.get('X-Kanapet-Static-Hash') if lang else None
            if (source_hash or hashlib.sha256(data).hexdigest()) != expected['files'][path]:
                raise ValueError('Deployed file differs: ' + route)
            if lang:
                source = data.decode('utf-8')
                if not re.search(r'<html\b[^>]*\blang="' + re.escape(lang) + '"', source, re.I) or not re.search(
                        r'<link\s+rel="canonical"\s+href="' + re.escape(SITE + route) + '"', source, re.I):
                    raise ValueError('Deployed language or canonical differs: ' + route)

    for attempt in range(retries):
        try:
            fetch('/release.json')
            # A transient failure must not redownload every confirmed image.
            with ThreadPoolExecutor(max_workers=4) as pool:
                errors = []
                jobs = {route: pool.submit(fetch, route) for route in sorted(pending)}
                for route, job in jobs.items():
                    try:
                        job.result()
                        pending.remove(route)
                    except Exception as exc:
                        errors.append(f'{route}: {exc}')
                if errors:
                    raise ValueError(f'{len(errors)} pending. ' + ' | '.join(errors[:4]))
            fetch('/release.json')
            print('Verified deployed release', expected['id'], 'and', len(routes), 'files in five languages')
            return
        except Exception as error:
            print(f'Verification {attempt + 1}/{retries}: {error}')
            if attempt + 1 == retries:
                raise
            time.sleep(10)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--base-url', default='https://www.kanapet.com')
    parser.add_argument('--retries', type=int, default=1)
    args = parser.parse_args()
    verify(args.base_url, args.retries)
