"""No-network regression checks for language routes, facts, structured data and crawlability."""
from pathlib import Path
from urllib.parse import urljoin, urlsplit, unquote
import hashlib
import html
import json
import re
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from build_bilingual import PUBLIC, SITE, LANG, NEW, HREF, PILOT, prefix, OG
from localized_guide import PRODUCTS, COPY
from locale_sync import (EXPANDED, check_language_css, check_scope, compare_specs, numbers,
                         check_pending, check_guide, check_copy, independent_copy, POLICY)
from build_bilingual import CORE_PRODUCTS, PILOT_PRODUCTS, language_index
from sync_product_output import image_paths, llms_catalog
from sync_product_output import format_size, format_moq


def plain(s):
    return ' '.join(html.unescape(re.sub('<[^>]*>', '', s)).split())


def sitemap(code):
    filename=PUBLIC/prefix(code).lstrip('/')/'sitemap.xml'
    urls = [el.text for el in ET.fromstring(filename.read_text()).findall('.//{*}loc')]
    assert all(u.startswith(SITE+prefix(code)+'/') and '?' not in u and '#' not in u for u in urls)
    assert len(set(urls))==len(urls)
    return {u[len(SITE+prefix(code)):] for u in urls}


def local(route):
    return PUBLIC/(route.lstrip('/')+('index.html' if route.endswith('/') else ''))


class Scan(HTMLParser):
    def __init__(self, page):
        super().__init__()
        self.tags={}
        self.ids=set()
        self.feed(page)
        self.close()

    def handle_starttag(self, tag, attrs):
        a=dict(attrs)
        if a.get('id'):
            self.ids.add(a['id'])
        self.tags.setdefault(tag,[]).append(a)


def shared_design(source, links):
    """Keep each locale on the English styles, icons, destinations and accessory links."""
    css=[urlsplit(a['href']).path.lstrip('/') for a in links if a.get('rel')=='stylesheet']
    button=re.findall(r'<a\b[^>]*class="whatsapp-float"[^>]*>.*?</a>',source,re.S)
    assert len(button)<=1
    icons=[re.search(r'<svg\b.*?</svg>',tag,re.S)[0] for tag in button]
    contacts=re.findall(r'href="(https://wa\.me/[^"]*)"',source)
    # Supply-page text buttons on phones have page-specific styles in the English template.
    inline=re.findall(r'<style\b[^>]*>.*?</style>',source,re.S)
    pairs=[re.sub('^/(?:zh|ja|es|it)/','/',href)
           for href in re.findall(r'<a class="accessory-card" href="([^"]+)"',source)]
    swatches=[(re.search(r'data-color="([^"]*)"',tag)[1], re.findall(r'style="([^"]*)"',tag))
              for tag in re.findall(r'<[^>]+data-color="[^"]*"[^>]*>',source)]
    return css,inline,icons,contacts,pairs,swatches,source.count("💬")



def catalog_cards(code, page):
    """The pre-rendered catalog and its JS filters must agree with products.json."""
    words = {}
    if code != 'en':
        script = (PUBLIC / 'js' / (LANG[code] + '.js')).read_text(encoding='utf-8')
        config = json.loads(script.split('Object.freeze(', 1)[1].rsplit(');', 1)[0])
        assert config['lang'] == LANG[code] and config['root'] == prefix(code), code
        assert config['products'] == (None if code == 'zh' else list(PILOT_PRODUCTS)), code
        words = config['words']
        from build_bilingual import browser_phrases
        for phrase in browser_phrases():
            assert words.get(phrase), (code,'missing interactive copy',phrase)
    expected = {p['slug'] for p in PRODUCTS.values() if p.get('accessory_type') != 'dedicated'}
    seen = set()
    for card in page.split('<div class="product-card"')[1:]:
        slug = re.search(r'/product/([a-z0-9-]+)\.html', card)[1]
        assert slug in expected and slug not in seen, (code, slug)
        seen.add(slug)
        product = PRODUCTS[slug]
        name = product['name']
        minimum = 'MOQ: ' + format_moq(product['moq']) if product.get('moq') else 'Contact for MOQ'
        if code != 'en':
            assert words.get(name) and words.get(minimum), (code, slug, 'missing runtime copy')
        label = words.get(minimum, minimum)
        assert numbers(label) == numbers(minimum), (code, slug, 'wrong catalog minimum', label, minimum)
        heading = plain(re.search(r'<h3>(.*?)</h3>', card, re.S)[1])
        assert heading == plain(words.get(name, name)), (code, slug, 'wrong card name')
        actual = plain(re.search(r'<div class="product-moq">(.*?)</div>', card, re.S)[1])
        assert actual == plain(label), (code, slug, actual, label)
    assert seen == expected, (code, 'missing catalog entries', expected-seen)
    return len(seen)


def run():
    if not __debug__:
        raise SystemExit('Locale validation requires enabled Python assertions')
    assert tuple(LANG) == ('en', 'zh', 'ja', 'es', 'it'), 'Five language set required'
    robots=(PUBLIC/'robots.txt').read_text()
    master=(PUBLIC/'llms.txt').read_text()
    manifest=json.loads((PUBLIC/'release.json').read_text())
    files=manifest['files']
    assert hashlib.sha256(json.dumps(files,sort_keys=True).encode()).hexdigest()[:16] == manifest['id']
    for key, checksum in files.items():
        assert hashlib.sha256((PUBLIC/key).read_bytes()).hexdigest()==checksum, key
    language_css=(PUBLIC/'css/language.css').read_text()
    check_language_css(language_css)
    scopes={c:sitemap(c) for c in LANG}
    assert all((prefix(c).lstrip('/')+'/' if c!='en' else '')+'sitemap.xml' in files for c in LANG)
    assert all(not re.search(r'(?im)^disallow:\s*' + re.escape(prefix(c)) + r'/\s*(?:#.*)?$', robots)
               for c in LANG), 'A language tree is blocked by robots.txt'
    assert all(s==scopes['en'] for s in scopes.values()), 'All five canonical URL sets must match'
    assert all(scopes[c]==set(PILOT) for c in NEW)
    check_scope(scopes['en'], PILOT)
    check_guide(COPY, LANG)

    def read(code, path):
        return local(prefix(code)+path).read_text(encoding='utf-8')

    check_pending(scopes['en'], PILOT, read, PRODUCTS)
    copy = independent_copy(COPY, LANG, {s: PRODUCTS[s] for s in CORE_PRODUCTS}, read)
    check_copy(copy, POLICY['reviewedCopy'])
    from locale_sync import read_json
    lookup = {c:{key:value for data in read_json(PUBLIC.parent/'content/i18n'/(label+'.json')).values()
                 for key,value in data.items()} for c,label in LANG.items() if c!='en'}
    categories=json.loads((PUBLIC/'data/categories.json').read_text())
    assert master.endswith(llms_catalog(list(PRODUCTS.values()), categories)), 'Stale English llms.txt catalog'
    pages={prefix(c)+url:(c,url) for c in LANG for url in scopes[c]}
    assert set(p.relative_to(PUBLIC).as_posix() for p in PUBLIC.rglob('*.html')
               if 'admin' not in p.relative_to(PUBLIC).parts)=={
        local(k).relative_to(PUBLIC).as_posix() for k in pages}|{'product.html','zh/product.html'}
    entries={p:local(p).relative_to(PUBLIC) for p in PILOT}
    for code in LANG:
        root=prefix(code)
        pages_by_file={local(root+p):read(code,p) for p in PILOT}
        rendered_guide=language_index(code,pages_by_file,entries)
        if code=='en':
            assert rendered_guide in master, 'Stale English llms.txt summaries'
        assert 'Sitemap: '+SITE+root+'/sitemap.xml' in robots
        if code!='en':
            assert SITE+root+'/llms.txt' in master
            llms=(PUBLIC/code/'llms.txt').read_text()
            assert set(re.findall(r'\]\(https://www\.kanapet\.com/[^/]+(/.*?)\)',llms))==set(PILOT)
            assert '127.0.0.1' not in llms
            assert llms==rendered_guide, (code,'Stale llms.txt')
        guide = master if code=='en' else llms
        guide_pages = [k for k in re.findall(r'\]\(https://www\.kanapet\.com(/[^)]+|/)\)',guide)
                       if not k.endswith('/llms.txt')]
        assert sorted(guide_pages)==sorted(root+k for k in scopes[code]), (code,'exactly one guide entry per page')
        if code in ('en','zh'):
            legacy=local(root+'/product.html').read_text()
            assert 'noindex,follow' in legacy and 'rel="alternate"' not in legacy
    ids={}
    anchors=[]
    counters={'canonical':0,'alternates':0,'internalLinks':0,'localAssets':0,'productPages':0,
              'catalogCards':0,'specTables':0,'specRows':0,'localizedPages':0,'pilotFaqPages':0,'visibleAnswers':0,'fullCollections':0,'englishLinks':0}
    listed = sum(p.get('accessory_type') != 'dedicated' for p in PRODUCTS.values())
    seen_titles=set()
    seen_desc=set()
    for dest,(code,path) in sorted(pages.items()):
        page=local(dest).read_text()
        assert all(marker not in page for marker in ('/review-only.js','127.0.0.1','noindex','localhost:','undefined undefined')),dest
        if path=='/products.html':
            counters['catalogCards']+=catalog_cards(code,page)
        parsed=Scan(page)
        ids[dest]=parsed.ids
        tags=parsed.tags
        view=shared_design(page,tags['link'])
        assert view[0].count('css/style.css')==view[0].count('css/language.css')==1,dest
        if code!='en':
            english=local(path).read_text()
            counters['localizedPages']+=1
            ref=shared_design(english,Scan(english).tags['link'])
            assert view==ref, (dest,'English and localized style, WhatsApp or accessory targets differ')
        assert tags['html'][0]['lang']==LANG[code],dest
        assert len(tags['h1'])==1 and len(tags['title'])==1,dest
        metas={m.get('property',m.get('name')):m.get('content','') for m in tags['meta']}
        assert metas.get('description') and metas.get('og:locale')==OG[code],dest
        if path in PILOT or 'og:url' in metas:
            assert metas.get('og:title') and metas.get('og:description') and metas.get('og:url')==SITE+dest,dest
        canonical=[n['href'] for n in tags['link'] if n.get('rel')=='canonical']
        assert canonical==[SITE+dest],(dest,canonical)
        counters['canonical']+=1
        translations={c:prefix(c)+path for c,group in scopes.items() if path in group}
        alternates=[a for a in tags['link'] if a.get('rel')=='alternate' and a.get('hreflang')]
        expected={HREF[k]:SITE+route for k,route in translations.items()}
        expected['x-default']=SITE+path
        assert len(alternates)==len(expected) and {x['hreflang']:x['href'] for x in alternates}==expected,dest
        counters['alternates']+=len(alternates)
        choices=[a for a in tags['a'] if a.get('data-language')]
        assert len(choices)==len(translations) and {x['data-language']:x['href'] for x in choices}==translations,dest
        assert [x['data-language'] for x in choices if 'aria-current' in x]==[code],dest
        local_runtime=[x['src'].split('?')[0] for x in tags['script'] if re.match('^/js/(zh-CN|ja|es|it)\\.js',x.get('src',''))]
        assert local_runtime==([] if code=='en' else ['/js/'+LANG[code]+'.js']),dest
        for tag, entries in tags.items():
            for item in entries:
                refs=[item[k] for k in ('src','poster','href','data-src') if item.get(k)]
                # Local responsive candidates need the same release checks as the fallback src.
                if tag in ('img','source') and item.get('srcset') and 'data:' not in item['srcset']:
                    refs.extend(part.split()[0] for part in item['srcset'].split(',') if part.strip())
                refs.extend(re.findall(r"window\.location\.href='(.*?)'",item.get('onclick','')))
                if item.get('property')=='og:image':
                    refs.append(item['content'])
                for ref in refs:
                    u=urlsplit(urljoin(SITE+dest,ref))
                    if u.netloc not in ('kanapet.com','www.kanapet.com'):
                        continue
                    target=unquote(u.path or '/').removesuffix('index.html')
                    if target in pages:
                        counters['internalLinks']+=1
                        lang,key=pages[target]
                        if tag=='a' and not any(f in item for f in ('data-language','data-home')):
                            if code in NEW and key not in scopes[code]:
                                assert lang=='en' and item.get('data-english')=='true' and item.get('hreflang')=='en',(dest,ref)
                                counters['englishLinks']+=1
                            else:
                                assert lang==code and 'data-english' not in item,(dest,ref,lang,code)
                        if u.fragment and not u.fragment.startswith(':~:'):
                            anchors.append((dest,target,unquote(u.fragment)))
                    else:
                        assert target.lstrip('/') in files,(dest,tag,ref,target)
                        if '?v=' in ref and target.endswith(('.css','.js')):
                            assert u.query=='v='+files[target.lstrip('/')][:12],(dest,ref)
                        counters['localAssets']+=1
        data=[json.loads(s) for s in re.findall(r'<script\b[^>]*type="application/ld\+json"[^>]*>(.*?)</script>',page,re.S)]
        if path in PILOT or path.startswith('/product/'):
            assert data,dest
        data=[node for obj in data for node in obj.get('@graph',[obj])]
        ld={o.get('@type'):o for o in data}
        if path.startswith('/insights/') and path != '/insights/':
            article=ld['Article']
            assert article['inLanguage']==LANG[code],dest
            assert article['mainEntityOfPage']['@id']==SITE+dest,dest
            assert article['description']==metas['description'],dest
        if path in PILOT:
            assert {n.get('content') for n in tags['meta'] if n.get('property')=='og:locale:alternate'}=={
                OG[x] for x in LANG if x!=code},dest
            assert all(metas.get(key) for key in ('og:image','og:title','og:description')),dest
            assert len([n for n in tags['meta'] if n.get('name')=='description'])==1,dest
        if path in PILOT:
            title=plain(re.search('<title>(.*?)</title>',page,re.S)[1])
            assert title not in seen_titles,(dest,title)
            seen_titles.add(title)
            assert metas['description'] not in seen_desc,(dest,metas['description'])
            seen_desc.add(metas['description'])
            assert all(metas.get('twitter:'+field) for field in ('title','description','image')),dest
            assert (metas['twitter:title'],metas['twitter:description'],metas['twitter:image'])==(
                title,metas['description'],metas['og:image']), (dest,'inconsistent social card')
            assert any(o.get('@type') in ('CollectionPage','ContactPage','AboutPage','WebPage') and
                       o.get('description')==metas['description'] and o.get('inLanguage')==LANG[code]
                       and o.get('url')==SITE+dest for o in data),dest
        if path in EXPANDED:
            if path.startswith('/product/'):
                expected_count=len(EXPANDED[path])+1  # Plus the optional, data-dependent second answer.
                assert 'FAQPage' in ld and len(ld['FAQPage']['mainEntity'])>=expected_count, dest
            elif path.endswith(('-supplies.html','/cat-products.html','/turtle-tanks.html','/rabbit-guinea-pig-cages.html')):
                assert len(ld['FAQPage']['mainEntity'])==2, dest
        if path not in EXPANDED or EXPANDED.get(path) or 'FAQPage' in ld:
            assert sum(o.get('@type')=='FAQPage' for o in data)==1,dest
            faq=ld['FAQPage']
            assert faq['inLanguage']==LANG[code] and faq['url']==SITE+dest,dest
            expected_count={'/oem-odm.html':7,'/bird-cages.html':5,'/hamster-cages.html':5}.get(path,2)
            if path in EXPANDED:
                if path.startswith('/product/'):
                    expected_count=page.count('<details><summary>')  # Generated buyer answers.
                elif EXPANDED[path]:
                    expected_count=len(EXPANDED[path])
                else:
                    expected_count=len(re.findall(r'<h3>[^<]+[?？]</h3>\s*<p>', page))
            assert len(faq['mainEntity'])==expected_count,(dest,len(faq['mainEntity']))
            body=plain(re.sub(r'<(?:script|style)\b[^>]*>.*?</(?:script|style)>','',page.split('<body',1)[1],flags=re.S))
            for item in faq['mainEntity']:
                assert item['name'] in body and item['acceptedAnswer']['text'] in body,(dest,item['name'])
                counters['visibleAnswers']+=1
            counters['pilotFaqPages']+=1
            if path=='/products.html':
                records=ld['CollectionPage']['mainEntity']['itemListElement']
                assert len(records)==len(re.findall('class="product-name-link"',page)),dest
                for item in records:
                    prod=urlsplit(item['url']).path
                    assert prod in pages and pages[prod][0]==(code if pages[prod][1] in scopes[code] else 'en'),(dest,prod)
                    assert item['name'] in body,(dest,item)
                counters['fullCollections']+=1
        if path.startswith('/product/'):
            banner=re.search(r'<section class="cta-banner">.*?<p>(.*?)</p>',page,re.S)
            assert banner and numbers(plain(banner[1]))==[str(listed)], (dest,'catalog total')
            product=PRODUCTS[Path(path).stem]
            info=ld['Product']
            name=plain(re.search(r'<h1[^>]*>(.*?)</h1>',page,re.S)[1])
            assert info.get('url')==SITE+dest and info['name']==name,(dest,info['name'],name)
            assert info['sku']==(product.get('sku') or product['id'].upper()),dest
            assert ld['BreadcrumbList']['itemListElement'][-1]['item']==SITE+dest,dest
            assert 'offers' not in info and info['image']==[SITE+'/'+x.lstrip('/') for x in image_paths(product)],dest
            assert all(urlsplit(u).path.lstrip('/') in files for u in info['image']),dest
            expected_attributes=[]
            def attribute_text(value):
                return value if code=='en' else lookup[code][value]
            if product.get('configuration_options'):
                options=[attribute_text(o) for o in product['configuration_options']]
                expected_attributes.append((attribute_text('Available versions'),('; ' if code=='en' else ' / ').join(options)))
            if product.get('expansion_note'):
                expected_attributes.append((attribute_text('Tunnel expansion'),attribute_text(product['expansion_note'])))
            if product['slug'] in ('bird-650-glass-door', 'bird-650-pet-door'):
                from sync_product_output import bird_650_facts
                for field, value in bird_650_facts(product).items():
                    if field in ('Cage size', 'Carton size', 'Net weight', 'Gross weight') and re.fullmatch(
                            r'[0-9. ×]+(?:cm|kg)', value):
                        if code in ('it', 'es'):
                            value = re.sub(r'(?<=\d)\.(?=\d)', ',', value)
                    elif field != 'Cages per carton' and not (field == 'Door material' and value == 'PET'):
                        value = attribute_text(value)
                    expected_attributes.append((attribute_text(field), value))
            actual_attributes=info.get('additionalProperty',[])
            assert all(prop['@type']=='PropertyValue' for prop in actual_attributes), dest
            assert [(prop['name'],prop['value']) for prop in actual_attributes]==expected_attributes, (dest,'localized product attributes')
            if code!='en':
                assert info['description']==metas['description'],dest
                counters['specTables']+=1
                counters['specRows']+=compare_specs(english,page,code,path)
            if path in EXPANDED:
                pairs = ld['FAQPage']['mainEntity']
                assert len({p['name'] for p in pairs})==len(pairs), (dest,'duplicate question')
                first = pairs[0]['acceptedAnswer']['text']
                expected = numbers(format_size(product.get('size')).split(' (')[0]) + numbers(format_moq(product.get('moq')))
                # Remove the localized product name first. A model number is not a product dimension.
                for value in ([first] if code=='en' else [first,metas['description']]):
                    assert name in value and numbers(value.split(name,1)[1])[:len(expected)]==expected,(dest,'catalog facts',value,expected)
            if path in PILOT and path not in EXPANDED:
                size=format_size(product['size']).split(' (')[0]
                answer=ld['FAQPage']['mainEntity'][0]['acceptedAnswer']['text']
                assert size in answer.replace(',','.') and name in answer,(dest,answer)
                moq=numbers(format_moq(product['moq']))
                assert moq and numbers(answer.split(size.replace('.',',') if code in ('es','it') else size)[-1])==moq,(dest,answer)
                desc=metas['description'].replace(',','.')
                after_size=re.sub(r'^\s*\([^()]+ in\)', '', desc.split(size)[-1])
                assert size in desc and numbers(after_size)[:len(moq)]==moq,(dest,desc)
                if product['slug'] in ('bird-650-glass-door','bird-650-pet-door'):
                    english_data = info if code == 'en' else json.loads(re.search(r'<script[^>]*id="product-jsonld"[^>]*>(.*?)</script>', english, re.S)[1])
                    facts = info.get('additionalProperty', [])
                    assert len(facts) == len(english_data['additionalProperty']) == 11, dest
                    for fact, original in zip(facts, english_data['additionalProperty']):
                        assert numbers(fact['value']) == numbers(original['value']), (dest, fact)
                    assert 'BIRD-650-GLASS-DOOR' in page and 'BIRD-650-PET-DOOR' in page, dest
            if path in PILOT:
                assert info['@id']==SITE+dest+'#product' and ld['WebPage']['mainEntity']['@id']==info['@id'],dest
            counters['productPages']+=1
    for page,target,anchor in anchors:
        # The article filter is a router state, not an HTML anchor.
        if target.endswith('/insights/') or anchor=='collections' and target.endswith('/products.html'):
            continue
        assert anchor in ids[target],(page,target,anchor)
    assert counters['englishLinks']==0 and len(pages)==5*len(scopes['en'])
    print(json.dumps({'release':manifest['id'],'pages':{c:len(s) for c,s in scopes.items()},**counters},ensure_ascii=False))
if __name__=='__main__':
    run()
