"""Download a varied stress set of real-world schematic images from Wikimedia Commons.

Unseen by the pipeline: textbook-style drawings, datasheet-style application circuits,
hand-drawn and scanned diagrams. SVGs are fetched as Commons' own PNG renders. Files go to
--out (generated data, not committed) with manifest.json recording the source page of each.

  backend/.venv/Scripts/python.exe tools/eval/stress/fetch_commons.py --out tools/eval/stress/cases
"""
import argparse
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

API = 'https://commons.wikimedia.org/w/api.php'
UA = {'User-Agent': 'DeCad-eval-script/1.0'}
CATEGORIES = ['Category:Electronic circuit diagrams', 'Category:Circuit diagrams', 'Category:Oscillator circuits',
              'Category:Monostable circuits', 'Category:Hartley oscillators', 'Category:NI Multisim', 'Category:DipTrace',
              'Category:LM741 operational amplifier', 'Category:Electronic musical instrument schematics',
              'Category:Wireless World Quality Amplifier', 'Category:Bridge rectifiers', 'Category:TL494',
              'Category:MAX232', 'Category:Audio crossover', 'Category:555 timer IC', 'Category:Neutrodyne circuits']
WANTED = ('schem', 'circuit', 'diagram', 'schalt', 'amplifier', 'oscillator', 'rectifier', 'timer', 'filter', 'crossover')


def fetch(url, tries=5):
    for attempt in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
                return r.read()
        except urllib.error.HTTPError as exc:
            if exc.code != 429 or attempt == tries - 1:
                raise
            time.sleep(10 * (attempt + 1))  # Commons rate limit: back off


def get(params):
    return json.loads(fetch(API + '?' + urllib.parse.urlencode({**params, 'format': 'json'})))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', type=Path, default=Path(__file__).parent / 'cases')
    ap.add_argument('--per-category', type=int, default=2)
    ap.add_argument('--total', type=int, default=26)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    chosen, seen = [], set()
    for category in CATEGORIES:
        try:
            data = get({'action': 'query', 'generator': 'categorymembers', 'gcmtitle': category, 'gcmtype': 'file',
                        'gcmlimit': 40, 'prop': 'imageinfo', 'iiprop': 'url|size|mime', 'iiurlwidth': 1920})
        except Exception as exc:
            print('category failed', category, ascii(str(exc))); continue
        pages = sorted((data.get('query') or {}).get('pages', {}).values(), key=lambda p: p['title'])
        taken = 0
        for page in pages:
            info = (page.get('imageinfo') or [{}])[0]
            mime, width = info.get('mime', ''), info.get('width', 0)
            if not any(w in page['title'].lower() for w in WANTED) and category not in CATEGORIES[:2]:
                continue
            if page['title'] in seen or mime not in ('image/png', 'image/jpeg', 'image/svg+xml', 'image/gif') or width < 500:
                continue
            url = info.get('thumburl') or info.get('url')  # standard thumbnail sizes, per Commons rate limits
            if not url:
                continue
            seen.add(page['title'])
            chosen.append({'title': page['title'], 'category': category, 'mime': mime, 'url': url,
                           'page': info.get('descriptionurl'), 'size': [width, info.get('height')]})
            taken += 1
            if taken >= args.per_category:
                break
        if len(chosen) >= args.total:
            break
    for index, item in enumerate(chosen[:args.total], 1):
        suffix = '.png' if item['url'].lower().endswith('.png') or item['mime'] == 'image/svg+xml' else '.jpg'
        name = f'web{index:02d}{suffix}'
        try:
            (args.out / name).write_bytes(fetch(item['url']))
            item['file'] = name
            print(name, ascii(item['title']), item['category'])
        except Exception as exc:
            print('download failed', ascii(item['title']), exc)
        time.sleep(6)
    (args.out / 'commons-manifest.json').write_text(json.dumps(chosen[:args.total], indent=1), encoding='utf-8')


if __name__ == '__main__':
    main()
