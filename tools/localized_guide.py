"""Visible buyer answers and matching, self-contained localized search metadata."""
from pathlib import Path
import html
import json
import re
from urllib.parse import urljoin
from locale_sync import read_json, EXPANDED
from sync_product_output import format_size, format_moq

ROOT = Path(__file__).resolve().parents[1]
COPY = read_json(ROOT / 'content/i18n/buyer-guide.json')
PRODUCTS = {p['slug']: p for p in json.loads((ROOT / 'public/data/products.json').read_text(encoding='utf-8'))}
EXISTING = re.compile(r'(<script\b[^>]*type="application/ld\+json"[^>]*>)(.*?)(</script>)', re.S)
SITE = 'https://www.kanapet.com'


def text(fragment):
    return ' '.join(html.unescape(re.sub(r'<[^>]+>', '', fragment)).split())


def facts(product, language):
    label = language.label if language else str
    return dict(name=label(product['name']), size=label(format_size(product['size']).split(' (')[0]),
                moq=label(format_moq(product['moq'])))


def questions(path, code, language):
    if path in EXPANDED:
        label = language.label if language else str
        entries = [(label(q), label(a)) for q, a in EXPANDED[path]]
        if path.startswith('/product/'):
            from catalog_guide import catalog_copy
            entries = catalog_copy(PRODUCTS[Path(path).stem], code, language)[2] + entries
        return entries
    values = {}
    if path.startswith('/product/'):
        slug = Path(path).stem
        values = facts(PRODUCTS[slug], language)
        if slug.startswith('bird-650-'):
            second = 'doors'
        elif 'triple' in slug:
            second = 'triple'
        elif 'iron-wire' in slug:
            second = 'wire'
        elif slug == 'bird-490-climbing-rack':
            second = 'rack'
        else:
            second = 'layers'
        keys = ('size', second)
    else:
        keys = {'/':('home','order'), '/products.html':('products','order'),
                '/contact.html':('order','custom'), '/factory.html':('factory','visit')}[path]
    return [(COPY[code][k+'_q'],COPY[code][k+'_a'].format(**values)) for k in keys]


def faq_data(pairs, lang, canonical):
    return {'@context':'https://schema.org', '@type':'FAQPage', 'inLanguage':lang,
            '@id':canonical+'#faq', 'url':canonical,
            'mainEntity':[{'@type':'Question','name':q,'acceptedAnswer':{'@type':'Answer','text':a}} for q,a in pairs]}


def enhance(source, code, lang, canonical, path, language, wrap, compact):
    tags = []
    title = text(re.search(r'<title>(.*?)</title>',source,re.S)[1])
    desc = html.unescape(re.search(r'<meta name="description" content="(.*?)"',source)[1])
    if path in EXPANDED:
        for field, val in [('title', title), ('description', desc), ('url', canonical), ('type','website')]:
            if f'property="og:{field}"' not in source:
                tags.append(f'<meta property="og:{field}" content="{html.escape(val,quote=True)}">')
    if 'property="og:image"' not in source:
        cover = {'/products.html':'/images/products-hero-pet-family-v1.png',
                 '/contact.html':'/images/og/home-og.jpg','/factory.html':'/images/factory/factory-1.jpg'}
        first = re.search(r'<img [^>]*src="([^"]+)"',source)
        image = cover.get(path) or (first[1] if first else '/images/og/home-og.jpg')
        image = urljoin(canonical, image)
        tags.append('<meta property="og:image" content="' + html.escape(image,quote=True) + '">')
    else:
        image = re.search(r'property="og:image" content="([^"]+)"',source)[1]
    for field, val in [('card','summary_large_image'),('title',title),('description',desc),('image',image)]:
        if f'name="twitter:{field}"' not in source:
            tags.append(f'<meta name="twitter:{field}" content="{html.escape(val,quote=True)}">')
    def add(obj):
        tags.append('<script data-localized type="application/ld+json">' + compact(obj) + '</script>')
    if path in ('/bird-cages.html','/hamster-cages.html'):
        # Read the five buyer questions directly from the translated category page.
        matches = re.findall(r'<h3>([^<]+)</h3>\s*<p>(.*?)</p>',source,re.S)
        entries = [(text(q),text(a)) for q,a in matches if q.endswith(('?', '？')) or
                   (code == 'zh' and '？' in q)]
        if len(entries) != 5:
            # Some languages phrase headings as statements. Read only the
            # original procurement section, never other nearby product cards.
            label = language.label('Procurement questions') if language else 'Procurement questions'
            block = source.split('<h2>'+html.escape(label,quote=False)+'</h2>',1)[1].split('</section>',1)[0]
            entries = [(text(q),text(a)) for q,a in re.findall(r'<h3>(.*?)</h3><p>(.*?)</p>',block,re.S)]
        if not entries:
            raise ValueError(f'Missing buyer questions: {canonical}')
        add(faq_data(entries,lang,canonical))
    elif path in EXPANDED and not path.startswith('/product/') and not EXPANDED[path]:
        # The collection and editorial templates already contain their own visible answers.
        # Retain their wording, links and order without inserting another question section.
        pairs = [(text(q),text(a)) for q,a in re.findall(r'<h3>([^<]+)</h3>\s*<p>(.*?)</p>',source,re.S)
                 if q.strip().endswith(('?', '？'))]
        if pairs:
            add(faq_data(pairs,lang,canonical))
    elif path != '/oem-odm.html':
        entries = questions(path, code, language)
        section = ('<section class="buyer-faq" id="faq"><div class="container"><h2>' +
                   html.escape(COPY[code]['title']) + '</h2><div>' + ''.join(
                   f'<details><summary>{html.escape(q)}</summary><p>{html.escape(a)}</p></details>'
                   for q,a in entries) + '</div></div></section>')
        anchor = '<section class="cta-banner">' if path != '/products.html' and '<section class="cta-banner">' in source else '<footer>'
        if source.count(anchor) != 1:
            raise ValueError(f'No unique insert point for questions: {canonical}')
        source = source.replace(anchor, wrap(section)+anchor,1)
        add(faq_data(entries,lang,canonical))
    # Keep the original English templates stable for the catalog compiler.
    # Each business entity keeps a shared identity. Page, service and product URLs
    # are local. No invented stock, ratings, offers or regional pricing.
    if path == '/oem-odm.html':
        pairs = [(text(q),text(a)) for q,a in re.findall(
            r'<details\b[^>]*>\s*<summary\b[^>]*>(.*?)</summary>\s*<p\b[^>]*>(.*?)</p>\s*</details>',source,re.S)]
        if len(pairs)!=7:
            raise ValueError(f'Unexpected FAQ layout: {canonical}')
    def update(m):
        obj = json.loads(m[2])
        kind = obj.get('@type')
        if kind == 'FAQPage' and path == '/oem-odm.html':
            obj = faq_data(pairs,lang,canonical)
        elif kind in ('CollectionPage','ContactPage'):
            obj.update(inLanguage=lang,description=desc,url=canonical)
        elif kind == 'Service':
            obj.update({'url':canonical,'@id':canonical+'#service'})
        elif kind == 'Product':
            obj.update({'@id':canonical+'#product','url':canonical})
        elif kind == 'Organization':
            obj['@id']=SITE+'/#organization'
        else:
            return m[0]
        return m[1]+compact(obj)+m[3]
    source = EXISTING.sub(update,source)
    if path not in ('/products.html','/bird-cages.html','/hamster-cages.html','/contact.html') and not re.search(
            r'"@type"\s*:\s*"(?:CollectionPage|ContactPage)"', source):
        page = {'@context':'https://schema.org','@type':'AboutPage' if path=='/factory.html' else 'WebPage',
                '@id':canonical+'#webpage','url':canonical,'name':title,'description':desc,
                'inLanguage':lang,'primaryImageOfPage':{'@type':'ImageObject','url':image}}
        if path.startswith('/product/'):
            page['mainEntity']={'@id':canonical+'#product'}
        elif path=='/oem-odm.html':
            page['mainEntity']={'@id':canonical+'#service'}
        else:
            page['about']={'@id':SITE+'/#organization'}
        add(page)
    return source, tags
