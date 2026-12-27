"""Five-language update policy. The build only reads the initial coverage and copy records."""
import hashlib
import html
import json
import re
from pathlib import Path
from string import Formatter

I18N = Path(__file__).resolve().parents[1] / 'content/i18n'


def read_json(path):
    def unique(pairs):
        data = {}
        for k, v in pairs:
            if k in data:
                raise ValueError(f'{path.name}: duplicate key {k!r}')
            data[k] = v
        return data
    return json.loads(path.read_text(encoding='utf-8'), object_pairs_hook=unique)


def digest(data):
    value = json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
    return hashlib.sha256(value.encode()).hexdigest()


# The old two-language inventory is immutable evidence, never a release exception.
POLICY = read_json(I18N / 'sync.json')
EXPANDED = POLICY['expanded']


def unregistered(pages, full, pending):
    return sorted(set(pages) - set(full) - set(pending))


def check_scope(pages, full):
    if len(full) != len(set(full)) or not set(full) <= pages:
        raise ValueError('Duplicate or missing five-language page: ' + str(sorted(set(full) - pages)))
    pending = POLICY['bilingualBaseline']
    # Keep the original inventory for traceability. There are no remaining two-language exceptions.
    if digest(pending) != 'e0a600daed6d1e4ed18b765bc93992faf4f131fe4c8303407e134c4756741057':
        raise ValueError('Original bilingual backlog changed. Promote with expanded instead.')
    unknown = unregistered(pages, full, pending)
    if unknown:
        raise ValueError(f'New pages require five languages and SEO/GEO. Register under '
                         f'content/i18n/sync.json expanded: {unknown}')
    if pages != set(full):
        raise ValueError('Every canonical page requires all five languages: ' + str(sorted(pages-set(full))))
    if set(pending) - pages:
        raise ValueError(f'Older pages removed without a migration: {sorted(set(pending) - pages)}')
    for path, pairs in EXPANDED.items():
        if not isinstance(pairs, list) or not all(isinstance(pair, list) and len(pair) == 2 and
                all(isinstance(x, str) and x.strip() for x in pair) for pair in pairs):
            raise ValueError(f'{path}: expected a list of English [question, answer] pairs')


def page_content(source):
    """Ignore assets' cache keys, shared chrome, presentation and language navigation."""
    source = re.sub(r'<!--kp-language-->.*?<!--/kp-language-->', '', source, flags=re.S)
    source = re.sub(r'<(header|footer|style)\b[^>]*>.*?</\1>', '', source, flags=re.S|re.I)
    schemas = [json.loads(s) for s in re.findall(
        r'<script\b[^>]*type="application/ld\+json"[^>]*>(.*?)</script>', source, re.S)]
    source = re.sub(r'<script\b[^>]*>.*?</script>|<!--.*?-->', '', source, flags=re.S|re.I)
    attrs = re.findall(r'\s(alt|title|content|href|src|poster|placeholder)="([^"]*)"', source, re.I)
    attrs = [(k, html.unescape(v)) for k, v in attrs if not re.search(r'\.css(\?|$)', v)]
    # The same site-wide catalog total is regenerated on every product page.
    # A separate check validates it against the live catalog in each language.
    source = re.sub(r'<section class="cta-banner">.*?</section>',
                    lambda m: re.sub(r'\d+(?= products for birds| 款鸟类)', '{count}', m[0]), source, flags=re.S)
    visible = ' '.join(html.unescape(re.sub(r'<[^>]+>', ' ', source)).split())
    return [visible, attrs, schemas]


def business_id(english, chinese, product):
    return digest([page_content(english), page_content(chinese), product])


def check_pending(pages, full, read, products):
    changed = []
    for path in sorted(set(pages) - set(full)):
        product = products.get(Path(path).stem) if path.startswith('/product/') else None
        if business_id(read('en', path), read('zh', path), product) != POLICY['bilingualBaseline'][path]:
            changed.append(path)
    if changed:
        raise ValueError('Updated bilingual pages need JA/ES/IT, SEO and GEO. Promote under '
                         f'content/i18n/sync.json expanded and translate the page: {changed}')


def check_guide(copy, languages):
    if set(copy) != set(languages):
        raise ValueError('Buyer guide must contain exactly ' + ', '.join(languages))
    source = copy['en']
    for code in languages:
        entries = copy[code]
        if set(entries) - {'titles'} != set(source) - {'titles'}:
            raise ValueError(f'{code} buyer guide: missing or extra fields '
                             f'{sorted((set(entries)^set(source))-{"titles"})}')
        for key in entries:
            if key == 'titles':
                continue
            value = entries[key]
            if not isinstance(value, str) or not value.strip() or (code != 'en' and value == source[key]):
                raise ValueError(f'{code} buyer guide {key}: empty or untranslated')
            fields = sorted(name for _, name, _, _ in Formatter().parse(value) if name is not None)
            expected = ['moq', 'name', 'size'] if key in ('summary', 'size_a') else []
            if fields != expected:
                raise ValueError(f'{code} buyer guide {key}: expected variables {expected}, got {fields}')


def independent_copy(copy, languages, core_products, read):
    """The FAQ and product SEO overrides have no English dictionary key.
    Bind their five versions together. Variable catalog facts stay data-driven.
    """
    from sync_product_output import format_size, format_moq
    pairs = {'guide.' + key: {c: copy[c][key] for c in languages}
             for key in copy['en'] if key != 'titles'}
    for slug, product in core_products.items():
        texts = {}
        size = format_size(product['size']).split(' (')[0]
        moq = format_moq(product['moq'])
        for code in languages:
            source = read(code, '/product/' + slug + '.html')
            title = html.unescape(re.search(r'<title>(.*?)</title>', source, re.S)[1])
            desc = html.unescape(re.search(r'<meta name="description" content="([^"]+)"', source)[1])
            # Numeric changes are verified against the catalog, not an old copy of its values.
            if size:
                formatted = re.sub(r'(?<=\d)\.(?=\d)', ',', size) if code in ('it','es') else size
                desc = desc.replace(formatted, '{size}')
            if moq:
                for n in re.findall(r'\d+', moq):
                    desc = re.sub(r'(?<!\d)' + n + r'(?!\d)', '{qty}', desc)
            texts[code] = [title, desc]
        pairs['seo.' + slug] = texts
    from catalog_guide import copy_groups
    pairs.update(copy_groups(languages))
    return pairs


def check_copy(current, reviewed):
    # Never renew review markers during a build. Show only affected rows to the editor.
    issues = []
    for key, row in current.items():
        if digest(row) != reviewed.get(key):
            issues.append(f'{key}: {json.dumps(row, ensure_ascii=False)}\n'
                          f'  After reviewing all languages, set reviewedCopy["{key}"] to {digest(row)}')
    if issues or set(reviewed) - set(current):
        raise ValueError('Independent SEO/GEO text changed. Compare the five versions before release.\n'
                         + '\n'.join(issues) + '\nObsolete entries: ' + str(sorted(set(reviewed)-set(current))))


def numbers(text):
    return [n.replace(',', '.') for n in re.findall(r'\d+(?:[.,]\d+)?', text)]


def spec_values(page):
    table = re.search(r'<table class="spec-table">(.*?)</table>', page, re.S)
    if not table:
        raise ValueError('No product specification table found')
    return [' '.join(html.unescape(re.sub(r'<[^>]*>', '', x)).split())
            for x in re.findall(r'<tr><th>.*?</th><td>(.*?)</td></tr>', table[1], re.S)]


def compare_specs(english, localized, code, path):
    left, right = spec_values(english), spec_values(localized)
    if not left or len(left) != len(right):
        raise ValueError(f'{code} {path}: localized specification rows missing')
    for index, (a, b) in enumerate(zip(left, right), start=1):
        # Only normalize known grammatical differences, not general number order.
        if code == 'ja' and 'individually packaged' in a:
            b = b.replace('1台ずつ', '')
        if code == 'ja' and 'per set (carton 1:' in a:
            b = b.removeprefix('1セット')
        if 'Each set is packed in 2 cartons' in a:
            spelled = {'ja':'1セットを2段ケージと3段目の増設部分の2箱',
                       'es':'dos cajas, una para la jaula de dos niveles y otra para la extensión del tercero',
                       'it':'due cartoni, uno per la gabbia a due piani e uno per l’estensione del terzo piano'}
            if code in spelled:
                b = b.replace(spelled[code], '2 cartons')
        if code == 'zh' and 'per set of 4 kg' in a:
            b = re.sub(r'^每套 4 个，共 ([\d.]+) kg$', r'\1 per set of 4 kg', b)
        if code == 'zh' and a == '1 small feed cup + 1 × 60 ml water bottle':
            b = b.replace('60 ml 饮水瓶 1 个', '1 × 60 ml')
        if numbers(a) != numbers(b):
            raise ValueError(f'{code} {path}: numbers differ in specification row {index}: {a} / {b}')
    return len(left)


def check_language_css(css):
    css = re.sub(r'/\*.*?\*/', '', css, flags=re.S)
    if re.search(r'\.whatsapp-float\b|--(?:primary(?:-dark)?|accent)\s*:|\bwa\.me\b', css, re.I):
        raise ValueError('Shared colors and WhatsApp belong to the English stylesheet, not language.css')

    for selector, declarations in re.findall(r'([^{}]+)\{([^{}]+)\}', css):
        if re.search(r'(?i):lang\(|\[lang\b|\.color-swatch\b', selector) and re.search(
                r'(?i)(?:^|;)\s*(?:color|background(?:-color)?|border(?:-color)?|fill|stroke)\s*:', declarations):
            raise ValueError('Language-specific color override: ' + selector.strip())
