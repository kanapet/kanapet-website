#!/usr/bin/env python3
"""Build all five language editions, using the same generated facts and assets as English."""
import html
import hashlib
import json
from pathlib import Path
from locale_sync import (EXPANDED, POLICY, read_json, check_scope, check_pending, check_guide,
                         independent_copy, check_copy, numbers)
from sync_product_output import format_size, format_moq, ACCESSORY_SNIPPETS, BIRD_650_DOORS
import re
from urllib.parse import urljoin, urlsplit
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = ROOT / 'public'
SITE = 'https://www.kanapet.com'
WRAPPED = re.compile(r'<!--kp-language-->.*?<!--/kp-language-->', re.S)
# Original spacing and quoting outside translated text and attributes are retained.
TOKEN = re.compile(r'''<!--.*?-->|<(?P<raw>script|style)\b[^>]*>.*?</(?P=raw)>|<(?:[^<>"']|"[^"]*"|'[^']*')+>|[^<]+|<''', re.S | re.I)
ATTR = re.compile(r'''(\s)([\w:-]+)(\s*=\s*)(["'])(.*?)\4''', re.S)
BRANDS = {'Kana', 'pet', 'Pet', 'f', 'in', 'sales@kanapet.com', 'www.kanapet.com', 'Facebook', 'LinkedIn',
          'YouTube', 'TikTok', 'WhatsApp', 'Lena', 'nana858686', 'KANAPET', 'Kanapet', 'Kanyue', 'CNC',
          'G053', 'OEM / ODM', 'CN', 'ABS', 'PET', 'PS + PP', 'PP+ABS+PET', 'ABS+PET'}
SCHEMA_COPY = {'name','description','headline','text','streetAddress','addressRegion','addressLocality',
               'areaServed','serviceType','contactType','category','articleSection','material'}
GLOBE = ('<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" '
         'aria-hidden="true"><circle cx="12" cy="12" r="9.25"></circle><ellipse cx="12" cy="12" rx="4.2" ry="9.25"/>'
         '<path d="M2.8 12h18.4"/></svg>')


def compact(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':')).replace('<', r'\u003c')


def save(path, content):
    data = content.encode('utf-8')
    if not path.exists() or path.read_bytes() != data:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)


def asset(path):
    return path + '?v=' + hashlib.sha256((PUBLIC / path.lstrip('/')).read_bytes()).hexdigest()[:12]


def plain(source):
    return WRAPPED.sub('', source).replace(' data-page="detail"', '')


def wrap(value):
    return '<!--kp-language-->' + value + '<!--/kp-language-->'


# New pages and material edits join the initial five-language pages via sync.json.
# URL prefixes, script names and hreflang values intentionally differ for zh.
NEW = ('ja', 'es', 'it')
LANG = {'en':'en', 'zh':'zh-CN', 'ja':'ja', 'es':'es', 'it':'it'}
NATIVE = {'en':'English', 'zh':'简体中文', 'ja':'日本語', 'es':'Español', 'it':'Italiano'}
SHORT = {'en':'EN', 'zh':'中文', 'ja':'日本語', 'es':'ES', 'it':'IT'}
OG = {'en':'en_US', 'zh':'zh_CN', 'ja':'ja_JP', 'es':'es_ES', 'it':'it_IT'}
CORE_PRODUCTS = (
    'bird-650-glass-door', 'bird-650-pet-door',
    'bird-490-iron-wire-single', 'bird-490-iron-wire-upgraded',
    'bird-490-transparent-door-single', 'bird-490-transparent-door-splash',
    'bird-490-double-transparent-door', 'bird-490-double-splash-proof',
    'bird-490-triple-standard', 'bird-490-triple-splash-proof', 'bird-490-climbing-rack',
)
PILOT = ('/', '/products.html', '/bird-cages.html', '/hamster-cages.html', '/factory.html',
         '/oem-odm.html', '/contact.html') + tuple(f'/product/{s}.html' for s in CORE_PRODUCTS) + tuple(EXPANDED)
PILOT_PRODUCTS = tuple(Path(p).stem for p in PILOT if p.startswith('/product/'))
HREF = dict(LANG, zh='zh-Hans')


def prefix(code):
    return '' if code == 'en' else '/' + code


def decorate(source, path, language=None):
    """Apply one reversible navigation layer. Never advertise unavailable translations."""
    source = plain(source)
    code = language.code if language else 'en'
    def word(s):
        return html.escape(language.label(s) if language else s, quote=True)
    if path.startswith('/product/'):
        source = source.replace('<html ', '<html data-page="detail" ', 1)
    available = ('en', 'zh') if path=='/product.html' else tuple(LANG)
    head = []
    if path == '/product.html':
        head.append('<meta name="robots" content="noindex,follow">')
    else:
        for key in available:
            head.append(f'<link rel="alternate" hreflang="{HREF[key]}" href="{SITE}{prefix(key)}{path}">')
        head.append(f'<link rel="alternate" hreflang="x-default" href="{SITE}{path}">')
        if 'property="og:locale"' not in source:
            head.append(f'<meta property="og:locale" content="{OG[code]}">')
        if path in PILOT:
            for key in available:
                if key != code:
                    head.append(f'<meta property="og:locale:alternate" content="{OG[key]}">')
            from localized_guide import enhance
            source, tags = enhance(source, code, LANG[code], SITE + prefix(code) + path, path,
                                   language, wrap, compact)
            head.extend(tags)
    head.append(f'<link rel="stylesheet" href="{asset("/css/language.css")}">')
    if language:
        head.append(f'<script src="{asset("/js/" + LANG[code] + ".js")}"></script>')
    head.append(f'<script defer src="{asset("/js/language.js")}"></script>')
    source = source.replace('</head>', wrap('\n'.join(head)) + '</head>', 1)
    label = word('Language selector')
    nav = (f'<nav class="language-switch" aria-label="{label}"><details class="language-menu">'
           f'<summary aria-label="{label} · {NATIVE[code]}" title="{label}">{GLOBE}'
           f'<span>{SHORT[code]}</span><i aria-hidden="true"></i></summary><div class="language-list">')
    for key in available:
        current = ' aria-current="true"' if key == code else ''
        nav += (f'<a lang="{LANG[key]}" data-language="{key}" hreflang="{HREF[key]}" '
                f'href="{prefix(key)}{path}"{current}>{NATIVE[key]}</a>')
    if path == '/product.html':
        nav += f'<span class="language-other">{word("Home pages in other languages")}</span>'
        for key in NEW:
            nav += (f'<a lang="{LANG[key]}" data-home="{key}" href="/{key}/">'
                    f'{NATIVE[key]} <span aria-hidden="true">↗</span></a>')
    nav += ('</div></details></nav>'
            f'<a class="nav-cta desktop-quote" href="{prefix(code)}/contact.html">{word("Get a Quote")}</a>')
    source, count = re.subn(r'(<header>.*?<ul class="nav-links"[^>]*>.*?</ul>)', lambda m: m[1] + wrap(nav), source, count=1, flags=re.S)
    if count != 1:
        raise ValueError(f'No standard header for {path}')
    return source


class Translator:
    def __init__(self, folders, pages, products, code, all_pages):
        self.code, self.lang, self.root = code, LANG[code], prefix(code)
        self.all_pages = all_pages
        self.words = {}
        for strings in folders.values():
            for x, y in strings.items():
                if not x.strip() or not isinstance(y, str) or x in self.words or not y.strip():
                    raise ValueError(f'{code}: duplicate or empty translation: {x}')
                if x.strip().casefold() == y.strip().casefold() and len(re.findall(r'[A-Za-z]+', x)) >= 3:
                    raise ValueError(f'{code}: English sentence used as its translation: {x}')
                if re.fullmatch(r'\d+ (pcs|sets)', x) and numbers(x) != numbers(y):
                    raise ValueError(f'{code}: wrong order quantity in translation: {x} / {y}')
                self.words[x] = y
        self.pages = pages
        self.products = {p['slug']:p for p in products}
        self.missing = {}
        self.runtime = {**folders['catalog'], **folders['ui'], **folders['navigation']}
        for p in products:
            self.runtime[p['name']] = self.label(p['name'])
            minimum = 'MOQ: ' + format_moq(p['moq']) if p.get('moq') else 'Contact for MOQ'
            self.runtime[minimum] = self.label(minimum)
            options = list(p.get('configuration_options', [])) + list(p.get('colors', []))
            options += [m['name'] for m in p.get('material_options', [])]
            for option in options:
                self.runtime[option] = self.label(option)
            for v in p.get('image_variants', []):
                for key in ('material', 'configuration', 'color'):
                    if v.get(key):
                        self.runtime[v[key]] = self.label(v[key])
                title = v.get('title')
                if title:
                    self.runtime[title] = self.label(title)

    def label(self, text):
        if text in self.words:
            return self.words[text]
        count = re.fullmatch(r'(\d+)( products(?: for birds, hamsters and other small pets\.)?)', text)
        if count:
            if count[2] == ' products':
                return self.words['{n} products'].format(n=count[1])
            for key, copy in self.words.items():
                base = key.removesuffix(count[2])
                if key.endswith(count[2]) and base.isdigit() and copy.count(base) == 1:
                    return copy.replace(base, count[1])
        # Reuse a translated plural unit for simple new minimums. Conditions
        # such as 'per colour' and singular units still require real copy.
        minimum = re.fullmatch(r'(MOQ: )?([1-9]\d*) (pcs|sets)', text)
        if minimum and int(minimum[2]) > 1:
            key = (minimum[1] or '') + '100 ' + minimum[3]
            template = self.words.get(key, '')
            if template.count('100') == 1:
                return template.replace('100', minimum[2])
        if re.fullmatch(r'(?:PP|PE|ABS|PS|PET|PC|PVC|[ +])+', text):
            return text
        if text in BRANDS or not re.search('[a-zA-Z]', text):
            return text
        if re.fullmatch(r'(?:[\d\s×.,*/()~+–-]|cm|m³|kg|mm|g|in|ml|L)+', text):
            return re.sub(r'(?<=\d)\.(?=\d)', ',', text) if self.code in ('es','it') else text
        if text.startswith('/ ') or text.startswith(': '):
            return ('/ ' if text.startswith('/') else ' · ') + self.label(text[2:])
        if text.endswith(' | KANAPET'):
            return self.label(text[:-10]) + ' | KANAPET'
        if ' — ' in text and text.split(' — ')[0] in self.words:
            name, details = text.split(' — ', 1)
            return self.words[name] + ' · ' + ' / '.join(self.label(x) for x in details.split(' / '))
        m = re.fullmatch(r'(.+) view (\d+)', text)
        if m:
            return self.label(m[1]) + ' · ' + self.words['View {n}'].format(n=m[2])
        m = re.fullmatch(r'SKU: (.+?) \| OEM/ODM Available', text)
        if m:
            return self.words['SKU {sku} · OEM/ODM available'].format(sku=m[1])
        m = re.fullmatch(r'(\d+) colors', text)
        if m:
            return self.words['{n} colors'].format(n=m[1])
        for field in ('Product dimensions', 'Materials'):
            marker = field + ': '
            if text.startswith(marker):
                return self.label(field) + ' · ' + self.label(text[len(marker):])
        self.missing.setdefault(text, getattr(self, 'path', 'catalog'))
        return text

    def address(self, raw):
        if not raw or raw.startswith(('#','?','//','mailto:','tel:','data:')):
            return raw
        url = urlsplit(urljoin(SITE + self.path, raw))
        if url.netloc not in ('www.kanapet.com','kanapet.com'):
            return raw
        path = url.path or '/'
        if path.endswith('/index.html'):
            path = path[:-10]
        if path in self.pages:
            path = self.root + path
        elif path == '/images/products/product-photo-pending.svg':
            path = self.root + '/images/product-photo-pending.svg'
        elif raw.startswith(('https:','http:')):
            return raw
        return url._replace(scheme='',netloc='',path=path).geturl()

    def absolute(self, raw):
        if raw in (SITE, SITE+'/'):
            return SITE + self.root + '/'
        if raw.startswith(SITE + '/') and not raw.startswith(SITE + '/#'):
            return urljoin(SITE, self.address(raw))
        return raw

    def schema(self, obj):
        if isinstance(obj, list):
            return [self.schema(x) for x in obj]
        if not isinstance(obj, dict):
            return obj
        out = {}
        for k, v in obj.items():
            if isinstance(v, str):
                if k == 'description' and obj.get('@type') == 'Product' and self.product:
                    v = self.description
                elif k in ('url','item','mainEntityOfPage','@id') and obj.get('@type') not in ('Organization','Brand','Manufacturer'):
                    v = self.absolute(v)
                elif k == 'inLanguage':
                    v = self.lang
                elif k == 'value' and obj.get('@type') == 'PropertyValue':
                    # Translate complete notes. The options field is a list of catalog labels.
                    if obj.get('name') == 'Available versions':
                        v = ' / '.join(self.label(option) for option in v.split('; '))
                    else:
                        v = self.label(v)
                elif k in SCHEMA_COPY:
                    v = self.label(v)
            else:
                v = self.schema(v)
            out[k] = v
        if obj.get('@type') in ('Article','CollectionPage','WebPage','ContactPage','FAQPage','AboutPage'):
            out['inLanguage'] = self.lang
        return out

    def contextual(self, text):
        if text == 'Material' and self.product and not self.product.get('material_options'):
            return {'zh':'材质','ja':'材質','es':'Material','it':'Materiale'}[self.code]
        if self.slug in ('bird-400-frame','bird-470-frame') and text == 'Each cage is individually packaged. Custom packaging available upon request. Contact us for details.':
            from catalog_guide import LABELS
            return LABELS[self.code]['stand']
        if self.code != 'zh':
            if text == 'Available Configurations (2 options)' and self.slug.startswith('bird-650-'):
                return self.words['650 door options']
            return self.label(text)
        if text == 'Configuration' and self.slug in ('hamster-43-cage','hamster-62-cage','hamster-75-cage'):
            return '侧孔版本'
        if text == 'Material' and self.slug.startswith('bird-'):
            return '笼网材质'
        if self.slug == 'bird-490-climbing-rack' and text.startswith('Each cage is individually packaged.'):
            return '每套支架独立包装，可按需求定制包装。'
        return self.label(text)

    def token(self, match):
        s = match[0]
        if match['raw']:
            if match['raw'].lower() == 'script' and 'src=' in s.split('>',1)[0]:
                return re.sub(r'(\ssrc=")(?:\./)?js/', r'\1/js/', s, count=1)
            if s.lower().startswith('<script') and 'application/ld+json' in s.split('>',1)[0]:
                start, data = s.split('>', 1)
                if self.path == '/oem-odm.html' and json.loads(data.rsplit('<', 1)[0]).get('@type') == 'FAQPage':
                    return s  # Rebuilt verbatim from the visible, translated answers in enhance().
                return start + '>' + compact(self.schema(json.loads(data.rsplit('<', 1)[0]))) + '</script>'
            return s
        if s.startswith('<!--'):
            return s
        if s.startswith('<'):
            if s.startswith('<html '):
                return s.replace('lang="en"', f'lang="{self.lang}"')
            if s in ('<title>', '</title>'):
                self.in_title = s == '<title>'
            attrs = {m[2]:m[5] for m in ATTR.finditer(s)}
            def attribute(m):
                name, raw = m[2], html.unescape(m[5])
                val = raw
                if name in ('alt','title','aria-label','aria-description','placeholder','data-label'):
                    val = self.contextual(' '.join(raw.split()))
                elif name in ('src','href','poster','data-src'):
                    val = self.absolute(raw) if attrs.get('rel') == 'canonical' else self.address(raw)
                elif name == 'onclick' and 'window.location.href' in raw:
                    val = re.sub(r"'/product/[a-z0-9-]+\.html'", lambda m: "'" + self.address(m[0][1:-1]) + "'", raw)
                elif name == 'content':
                    key = attrs.get('property') or attrs.get('name')
                    if key in ('og:title','twitter:title'):
                        val = self.title if self.product else self.label(raw)
                    elif key in ('description','og:description','twitter:description'):
                        val = self.description if self.product else self.label(raw)
                    elif key == 'keywords':
                        val = (self.name + ', ' + self.words['Wholesale'] + ', ' + self.words['Private Label'] + ', OEM, ODM, KANAPET') if self.product else self.label(raw)
                    elif key == 'og:url':
                        val = self.absolute(raw)
                    elif key == 'og:locale':
                        val = OG[self.code]
                if val == raw:
                    return m[0]
                return m[1]+name+m[3]+m[4]+html.escape(val,quote=True)+m[4]
            translated = ATTR.sub(attribute, s)
            if self.code in NEW:
                # Ordinary links to the English catalogue must remain crawlable,
                # including when JavaScript is disabled.
                target = attrs.get('href', '') if s.startswith('<a ') else ''
                click = re.search(r"window\.location\.href='([^']+)'", attrs.get('onclick',''))
                if click:
                    target = click[1]
                if target and not target.startswith(('#', '?', '//', 'mailto:', 'tel:')):
                    url = urlsplit(urljoin(SITE+self.path, html.unescape(target)))
                    route = url.path.removesuffix('index.html')
                    if url.netloc in ('www.kanapet.com','kanapet.com') and route in self.all_pages - self.pages:
                        marker = ' data-english="true"'
                        if s.startswith('<a '):
                            marker += ' hreflang="en"'
                        if 'title' not in attrs:
                            marker += ' title="' + html.escape(self.words['Open in English'],quote=True) + '"'
                        translated = translated[:-1] + marker + '>'
            return translated
        core = s.strip()
        if not core:
            return s
        original = ' '.join(html.unescape(core).split())
        value = self.title if self.in_title and self.product else self.contextual(original)
        if self.code == 'zh' and self.product:
            if original == 'Interested in this product?' and self.slug in ('bird-650-glass-door','bird-650-pet-door'):
                value = '想了解这款鸟笼的批发价？'
            if self.slug == 'bird-650-glass-door' and original == 'Notes':
                value = '包装说明'
            if original == 'Available Configurations (2 options)' and self.slug in ('bird-650-glass-door','bird-650-pet-door'):
                value = '650 系列门型对比（2 款）'
        if original == value:
            return s
        return s.replace(core, html.escape(value, quote=False))

    def product_description(self):
        # Reuse catalog formatting, including conditional minimums and unknowns.
        size = format_size(self.product.get('size')).split(' (')[0]
        minimum = format_moq(self.product.get('moq'))
        if self.code != 'zh':
            from localized_guide import COPY
            return COPY[self.code]['summary'].format(name=self.name, size=self.label(size), moq=self.label(minimum))
        pieces = [self.name]
        if size:
            pieces.append('产品尺寸为 ' + self.label(size))
        note = ACCESSORY_SNIPPETS.get(self.slug)
        if note and self.product.get('moq') == note[0]:
            pieces.append({
                'bird-seed-huller':'橙白配色，采用 ABS 和 PET 材料，起订量请咨询',
                'hamster-wheel-adapter':'每套 4 个 ABS 转接件，适配 62 和 75 款仓鼠笼，随笼选购',
                'hamster-70-bottom-mesh':'喷粉金属丝底网，随笼另选',
                'hamster-universal-wheel':'2 个带刹车，2 个不带刹车，随笼选购，无固定起订量'
            }[self.slug])
        else:
            if self.product['category'] == 'bird-baths':
                pieces.append('支持独立批发，无需搭配鸟笼')
            if self.slug == 'hamster-43-cage':
                pieces.append('透明笼体采用 PET，可选有侧孔或无侧孔版本')
            if minimum:
                pieces.append('起订量为 ' + self.label(minimum))
            else:
                pieces.append('起订量请按具体订单确认')
        pieces.append('联系 KANAPET 确认采购要求并获取报价')
        return '。'.join(pieces) + '。'

    def render(self, source, path):
        self.path, self.in_title = path, False
        self.slug = Path(path).stem if path.startswith('/product/') else ''
        self.product = self.products[self.slug] if self.slug else None
        if self.product:
            self.name = self.label(self.product['name'])
            from localized_guide import COPY
            self.title = COPY[self.code].get('titles',{}).get(self.slug,self.name) + ' | KANAPET'
            if self.slug in BIRD_650_DOORS:
                self.title = self.label(html.unescape(re.search(r'<title>(.*?)</title>',source,re.S)[1]))
                self.description = self.label(html.unescape(re.search(
                    r'<meta name="description" content="([^"]+)"', source)[1]))
            elif path in EXPANDED:
                from catalog_guide import catalog_copy
                heading, self.description, _ = catalog_copy(self.product, self.code, self)
                if self.slug=='turtle-tank':
                    heading = {'zh':'龟缸批发规格与起订量','ja':'カメ用水槽の寸法と卸売注文',
                               'es':'Acuario para tortugas · Medidas y pedido mínimo',
                               'it':'Tartarughiera · Dimensioni e minimo d’ordine'}[self.code]
                self.title = heading + ' | KANAPET'
            else:
                self.description = self.product_description()
        result = TOKEN.sub(self.token, source)
        if self.code in NEW:
            if self.code == 'ja':
                result = re.sub(r'(<time\b[^>]*>)(\d{4})-(\d\d)-(\d\d)</time>',
                                lambda m:f'{m[1]}{m[2]}年{int(m[3])}月{int(m[4])}日</time>',result)
                result = result.replace('KANAPETに問い合わせる</a> の際に','KANAPETへのお問い合わせ</a>の際に')
                result = result.replace('KANAPETに問い合わせる</a> より','KANAPETへのお問い合わせ</a>より')
                result = result.replace('新規設計については、こちらをご覧ください。 <a','新規設計については、<a')
                result = result.replace('OEM・ODMサービス</a>.','OEM・ODMサービス</a>をご覧ください。') if path in ('/cat-products.html','/turtle-tanks.html','/rabbit-guinea-pig-cages.html') else result
                result = result.replace('data-suffix="+">35+', 'data-suffix="年以上">35年以上')
                result = re.sub(r'(</(?:a|strong|em)>)\.(?=\s*</)', r'\1。', result)
                result = re.sub(r' (，|。|、|を|があります|です。|しました。|と(?= <a))', r'\1', result)
                result = re.sub(r'(?<=[ぁ-んァ-ン一-龠。、]) +(?=<(?:strong|a)\b)', '', result)
                result = re.sub(r'(</(?:a|strong)>) +(?=[ぁ-んァ-ン一-龠])', r'\1', result)
                result = re.sub(r'送信にあたり、以下に同意してください。 *(<a [^>]+>プライバシーポリシー</a>)。',
                                r'送信すると、\1に同意したものとみなされます。', result)
                result = re.sub(r'製品設計や金型の変更についてはこちらをご覧ください。 *(<a [^>]+>OEM・ODM製造サービス</a>)。',
                                r'設計や金型の変更は\1をご覧ください。', result)
                result = re.sub(r'こちらをご確認ください。 *(<a [^>]+>取り付け金具</a>)。',r'\1をご確認ください。',result)
                result = re.sub(r'</a>, <a ', '</a>、<a ', result)
            else:
                result = re.sub(r'(<time\b[^>]*>)(\d{4})-(\d\d)-(\d\d)</time>',
                                lambda m:f'{m[1]}{m[4]}/{m[3]}/{m[2]}</time>',result)
                result = re.sub(r'(</(?:a|strong|em)>) +([.,])', r'\1\2', result)
                if self.code == 'es':
                    result = result.replace('<a href="/es/contact.html">Contactar con KANAPET</a>',
                                            '<a href="/es/contact.html">Contacte con KANAPET</a>')
            return decorate(result, path, self)
        result = re.sub(r'(<time\b[^>]*>)(\d{4})-(\d\d)-(\d\d)</time>',
                        lambda m:f'{m[1]}{m[2]} 年 {int(m[3])} 月 {int(m[4])} 日</time>', result)
        # Inline links are commonly followed by a literal full stop outside the link.
        result = re.sub(r'(</(?:a|strong|em)>)\.(?=\s*</)', r'\1。', result)
        result = re.sub(r' (，|。|、)', r'\1', result)
        if path == '/bird-cages.html':
            result = result.replace('单层</a>, <a ', '单层</a>、<a ')
        if path == '/':
            result = result.replace('data-suffix="+">35+', 'data-suffix="+ 年">35+ 年')
            result = re.sub(r'(id="catalog-total">\d+)(</div>)',r'\1 款\2', result)
            tag = '<div class="section-tag">'+self.words['How We Work']+'</div>'
            if result.count(tag) == 2:
                before, after = result.rsplit(tag, 1)
                result = before + '<div class="section-tag">项目流程</div>' + after
            def phrases(m):
                parts = re.split(r'(?<=，)', m[2])
                return m[1] + ''.join('<span class="copy-phrase">'+x+'</span>' for x in parts if x) + '</p>'
            result = re.sub(r'(<div class="hero-inner">.*?<p>)([^<]+)</p>',phrases,result,count=1,flags=re.S)
        return decorate(result, path, self)


def language_index(code, localized, entries):
    """Summaries come from the public HTML. English products already have a full catalog."""
    from localized_guide import COPY, text
    root = prefix(code)
    lines = (['## Main pages'] if code == 'en' else
             ['# KANAPET · ' + NATIVE[code], '', '> ' + COPY[code]['home_a'], ''])
    for path in PILOT:
        if code == 'en' and path.startswith('/product/'):
            continue
        source = localized[PUBLIC/root.lstrip('/')/entries[path]]
        title = text(re.search(r'<h1\b[^>]*>(.*?)</h1>', source, re.S)[1])
        if path.startswith('/product/') and 'class="buyer-faq"' in source:
            section = re.search(r'<section class="buyer-faq"[^>]*>(.*?)</section>',source,re.S)[1]
            answers = [text(p) for p in re.findall(r'<p>(.*?)</p>',section,re.S)]
            summary = answers[0]
            if path in EXPANDED:
                # Include fit restrictions and packaging conditions with the order terms.
                summary = ('' if code in ('zh','ja') else ' ').join(answers)
        else:
            summary = html.unescape(re.search(r'<meta name="description" content="(.*?)"', source)[1])
        if Path(path).stem in BIRD_650_DOORS:
            block = re.search(r'<ul class="door-mix">(.*?)</ul>\s*<p class="custom-minimum">(.*?)</p>', source, re.S)
            if not block or block[1].count('<li>') != 2:
                raise ValueError(f'Missing 650 order terms for {code} {path}')
            terms = re.findall(r'<li>(.*?)</li>', block[1], re.S) + [block[2]]
            summary = ('' if code in ('zh', 'ja') else ' ').join([summary, *map(text, terms)])
        lines.append(f'- [{title}]({SITE}{root}{path}) — {summary}')
    return '\n'.join(lines) + '\n'


def browser_phrases():
    """Include messages shown only after interaction, e.g. after a failed inquiry."""
    values = {'Photo', 'Video', 'Product photo', 'Product video', 'Previous image', 'Next image',
              '{n} product', '{n} products'}
    for script in ('main.js','language.js','product-media.js'):
        raw = (PUBLIC/'js'/script).read_text(encoding='utf-8')
        values.update(re.findall(r"\b(?:kpText|t)\('([^']+)'\)",raw))
    return sorted(values)


def build():
    sitemap = (PUBLIC/'sitemap.xml').read_text(encoding='utf-8')
    paths = [urlsplit(item.text).path for item in ET.fromstring(sitemap).findall('.//{*}loc')]
    pages = set(paths)
    if len(pages) != len(paths) or '/' not in pages or not pages.issuperset(PILOT):
        raise ValueError('Duplicate or missing canonical paths')
    from localized_guide import COPY
    check_scope(pages, PILOT)
    check_guide(COPY, LANG)
    paths.append('/product.html')  # older ?slug= links are redirected by the Worker
    entries = {path:(path.lstrip('/') + ('index.html' if path.endswith('/') else '')) for path in paths}
    originals = {p.relative_to(PUBLIC).as_posix() for p in PUBLIC.rglob('*.html')
                 if p.relative_to(PUBLIC).parts[0] not in {'admin','zh',*NEW}}
    if originals != set(entries.values()):
        raise ValueError('Mismatch between public HTML and sitemap: ' + repr(originals ^ set(entries.values())))
    products = json.loads((PUBLIC/'data/products.json').read_text(encoding='utf-8'))
    if {p['slug'] for p in products} != {Path(p).stem for p in pages if p.startswith('/product/')}:
        raise ValueError('Catalog and localized product pages differ')
    originals = {p:plain((PUBLIC/f).read_text(encoding='utf-8')) for p,f in entries.items()}
    outputs = {PUBLIC/entries[p]:decorate(s,p) for p,s in originals.items()}
    master = PUBLIC / 'llms.txt'
    section = language_index('en', outputs, entries)
    outputs[master], replaced = re.subn(r'(?ms)^## Main pages\n.*?(?=^## Multilingual sourcing guides$)',
                                       lambda _: section + '\n', master.read_text(encoding='utf-8'))
    if replaced != 1:
        raise ValueError('English llms.txt needs one generated Main pages section')
    untranslated = []
    for code in ('zh', *NEW):
        scope = paths if code == 'zh' else PILOT
        filename = LANG[code]
        strings = read_json(ROOT/f'content/i18n/{filename}.json')
        language = Translator(strings, set(scope), products, code, pages)
        for key in browser_phrases():
            language.runtime[key] = language.label(key)
        config = {'lang':filename, 'root':prefix(code), 'products':None if code == 'zh' else PILOT_PRODUCTS,
                  'words':language.runtime}
        save(PUBLIC/f'js/{filename}.js', f'// Generated from content/i18n/{filename}.json by tools/build_bilingual.py.\n'
             'window.KP_LOCALE = Object.freeze(' + compact(config) + ');\n')
        placeholder = (PUBLIC/'images/products/product-photo-pending.svg').read_text(encoding='utf-8')
        outputs[PUBLIC/code/'images/product-photo-pending.svg'] = placeholder.replace(
            'Product photo pending', html.escape(language.label('Product photo pending')))
        for path in scope:
            outputs[PUBLIC/code/entries[path]] = language.render(originals[path], path)
        if language.missing:
            untranslated.extend(f'{code} {p}: {msg!r}' for msg, p in language.missing.items())
        local = '\n'.join(f'  <url><loc>{SITE}/{code}{p}</loc></url>' for p in scope if p in pages)
        outputs[PUBLIC/code/'sitemap.xml'] = ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + local + '\n</urlset>\n')
        outputs[PUBLIC/code/'llms.txt'] = language_index(code,outputs,entries)
        unexpected = {p for p in (PUBLIC/code).rglob('*.html') if p not in outputs}
        if unexpected:
            raise ValueError(f'Unexpected localized pages: {unexpected}')
    if untranslated:
        raise ValueError(f'{len(untranslated)} missing translations:\n' + '\n'.join(untranslated))

    def read(code, path):
        return outputs[PUBLIC / prefix(code).lstrip('/') / entries[path]]

    by_slug = {p['slug']:p for p in products}
    check_pending(pages, PILOT, read, by_slug)
    rows = independent_copy(COPY, LANG, {s:by_slug[s] for s in CORE_PRODUCTS}, read)
    check_copy(rows, POLICY['reviewedCopy'])
    for target, content in outputs.items():
        save(target, content)
    print(f'Multilingual: {len(pages)} en/zh pairs, {len(PILOT)} each for ja/es/it and 2 legacy product entries.')


if __name__ == '__main__':
    build()
