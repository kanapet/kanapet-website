"""Regression tests use temporary fixtures; never mutate the real product catalog."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from audit_products import Audit, Document, SITE, moq_parts, size_text, strict_json


class ProductAuditTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.pub = self.root / 'public'
        for name in ('data', 'js', 'product', 'images'):
            (self.pub / name).mkdir(parents=True)
        self.p = dict(id='sample', slug='sample', name='Sample & Cage', category='cages',
                      image='images/sample.jpg', size='10*20*30', material='ABS', moq=100,
                      moq_unit='pc', colors=['White'], gallery=[], notes='Confirmed sample.')
        self.cats = {'cages': {'name': 'Cages'}}
        self.url = SITE + '/product/sample.html'
        self.size = size_text(self.p['size'])
        self.desc = f'Sample & Cage. Product size: {self.size}. MOQ from 100 pcs.'
        self.ld = {'@context': 'https://schema.org', '@type': 'Product', 'name': self.p['name'],
                   'sku': 'SAMPLE', 'category': 'Cages', 'material': 'ABS', 'url': self.url,
                   'description': f'Sample & Cage. Size: {self.size}.',
                   'brand': {'@type': 'Brand', 'name': 'Kanapet'}, 'image': [SITE + '/images/sample.jpg']}
        self.crumb = {'@context': 'https://schema.org', '@type': 'BreadcrumbList', 'itemListElement': [
            {'@type': 'ListItem', 'position': i, 'name': name, 'item': url}
            for i, (name, url) in enumerate([('Home', SITE + '/'), ('Products', SITE + '/products.html'),
                ('Cages', SITE + '/products.html?cat=cages'), (self.p['name'], self.url)], 1)]}
        self.sync()
        self.write('images/sample.jpg', 'fixture-image')
        self.write('product/sample.html', self.html())
        self.write('sitemap.xml', f'<urlset><url><loc>{self.url}</loc></url></urlset>')
        self.write('products.html', f'<div class="product-card"><a href="/product/sample.html"><h3>Sample &amp; Cage</h3></a><div>{self.size}</div><div class="product-moq">MOQ: 100 pcs</div></div>')
        self.write('llms.txt', f'- [Sample & Cage]({self.url}) — size {self.size}, MOQ 100 pcs, ABS\n')

    def sync(self, products=None):
        products = [self.p] if products is None else products
        self.write('data/products.json', json.dumps(products))
        self.write('data/categories.json', json.dumps(self.cats))
        self.write('js/data.js', 'window.KANAPET_PRODUCTS = ' + json.dumps(products) + ';\nwindow.KANAPET_CATEGORIES = ' + json.dumps(self.cats) + ';')

    def write(self, name, text):
        (self.pub / name).write_text(text, encoding='utf-8')

    def html(self):
        return f'''<!doctype html><html><head><title>Sample &amp; Cage</title>
<meta name="description" content="{self.desc}">
<link rel="canonical" href="{self.url}">
<meta property="og:title" content="Sample &amp; Cage">
<meta property="og:description" content="{self.desc}">
<meta property="og:url" content="{self.url}"><meta property="og:type" content="product">
<meta property="og:image" content="{SITE}/images/sample.jpg">
<script type="application/ld+json">{json.dumps(self.ld)}</script>
<script type="application/ld+json">{json.dumps(self.crumb)}</script></head><body>
<h1>Sample &amp; Cage</h1><div class="product-sku">SKU: SAMPLE | OEM/ODM Available</div><img id="product-main-image" src="/images/sample.jpg">
<table class="spec-table"><tr><th>Product Size (W×D×H)</th><td>{self.size}</td></tr>
<tr><th>MOQ</th><td>100 pcs</td></tr><tr><th>Notes</th><td>Confirmed sample.</td></tr></table>
<div><h3>Materials</h3><p>ABS</p></div></body></html>'''

    def codes(self):
        return {i['code'] for i in Audit(self.root).run()}

    def mutate_page(self, old, new):
        path = self.pub / 'product/sample.html'
        path.write_text(path.read_text(encoding='utf-8').replace(old, new), encoding='utf-8')

    def test_valid_fixture_and_read_only(self):
        def hashes():
            return {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in self.root.rglob('*') if p.is_file()}
        before = hashes()
        self.assertEqual(Audit(self.root).run(), [])
        self.assertEqual(before, hashes())

    def test_approved_seo_name_and_metric_size_keep_fact_checks(self):
        (self.root / 'content').mkdir()
        (self.root / 'content/seo-priority-products.json').write_text(json.dumps({'sample': 'Sample Procurement Cage'}))
        short_desc = 'Sample Procurement Cage. 10 × 20 × 30 cm; MOQ from 100 pcs.'
        self.mutate_page(self.desc, short_desc)
        self.mutate_page('<title>Sample &amp; Cage</title>', '<title>Sample Procurement Cage</title>')
        self.mutate_page('property="og:title" content="Sample &amp; Cage"', 'property="og:title" content="Sample Procurement Cage"')
        self.assertEqual(Audit(self.root).run(), [])
        self.mutate_page(short_desc, short_desc.replace('10 × 20 × 30', '99 × 20 × 30').replace('100 pcs', '1000 pcs'))
        self.assertTrue({'SEO_SIZE', 'SEO_MOQ'} <= self.codes())

    def test_malformed_data_does_not_crash(self):
        for bad, code in [(None, 'DATA_ARRAY'), ({}, 'DATA_ARRAY'), ([], 'DATA_ARRAY'), ([1], 'DATA_OBJECT'), ([{}], 'DATA_REQUIRED')]:
            with self.subTest(bad=bad):
                self.sync(bad)
                if bad is None:
                    self.write('data/products.json', 'null')
                self.assertIn(code, self.codes())

    def test_unsafe_slug(self):
        self.p['slug'] = '../sample'
        self.sync()
        self.assertIn('DATA_SLUG', self.codes())

    def test_duplicate_ids(self):
        self.sync([self.p, self.p])
        self.assertIn('DATA_DUPLICATE', self.codes())

    def test_categories_and_js_drift(self):
        self.write('js/data.js', 'window.KANAPET_PRODUCTS = []; window.KANAPET_CATEGORIES = {};')
        self.assertIn('DATA_JS_SYNC', self.codes())

    def test_missing_nested_image(self):
        self.p['color_images'] = {'Blue': 'images/missing.jpg'}
        self.sync()
        self.assertIn('IMAGE_MISSING', self.codes())

    def test_missing_size_is_warning(self):
        self.p['size'] = ''
        self.sync()
        issues = Audit(self.root).run()
        self.assertTrue(any(i['code'] == 'DATA_UNKNOWN' and i['severity'] == 'warning' for i in issues))

    def test_zero_dimension(self):
        self.p['size'] = {'w': 10, 'd': 20, 'h': 0}
        self.sync()
        self.assertIn('DATA_SIZE_REVIEW', self.codes())

    def test_visible_size_drift(self):
        self.mutate_page(f'<td>{self.size}</td>', '<td>999 cm</td>')
        self.assertIn('PAGE_SPEC', self.codes())

    def test_visible_sku_drift(self):
        self.mutate_page('SKU: SAMPLE', 'SKU: WRONG')
        self.assertIn('PAGE_SKU', self.codes())

    def test_malformed_optional_fields(self):
        self.p.update(material=42, colors=None, color_images=[], material_options=[None])
        self.sync()
        self.assertIn('DATA_TYPE', self.codes())

    def test_carton_alias_omitted(self):
        self.p['carton_size'] = '30*40*50'
        self.sync()
        self.assertIn('PAGE_SPEC', self.codes())

    def test_conflicting_carton_is_review_not_guessed(self):
        self.p.update(carton_size='30*40*50', meas='60*70*80')
        self.sync()
        self.assertIn('DATA_CARTON_CONFLICT', self.codes())
        self.assertNotIn('PAGE_SPEC', self.codes())

    def test_moq_condition_and_duplicate_unit(self):
        for source, output in [('180 sets per color', '180 sets per color pcs'), ('100 per color', '100 pcs'), ('100', '1000 pcs')]:
            with self.subTest(source=source):
                audit = Audit(self.root)
                audit.moq(output, source, self.pub, 'TEST')
                self.assertEqual(audit.issues[0]['severity'], 'error')

    def test_moq_unit_insertion_is_not_false_error(self):
        audit = Audit(self.root)
        audit.moq('50 pcs per color', '50 per color', self.pub, 'TEST')
        self.assertEqual(audit.issues, [])

    def test_pc_data_unit_matches_public_pcs_label(self):
        self.assertEqual(moq_parts('50 pc per color'), moq_parts('50 pcs per color'))

    def test_order_specific_moq_is_not_compared_as_none_text(self):
        self.p['moq'] = None
        self.p['notes'] = 'Order quantity depends on the compatible product order.'
        self.sync()
        self.mutate_page('<td>100 pcs</td>', '<td>Contact for order-specific MOQ</td>')
        self.mutate_page(' MOQ from 100 pcs.', '')
        self.assertNotIn('PAGE_MOQ', self.codes())
        self.assertNotIn('SEO_MOQ', self.codes())
        self.assertNotIn('DATA_UNKNOWN', self.codes())

    def test_wrong_canonical(self):
        self.mutate_page(f'rel="canonical" href="{self.url}"', 'rel="canonical" href="https://example.com/"')
        self.assertIn('SEO_CANONICAL', self.codes())

    def test_noindex_and_missing_meta(self):
        self.mutate_page('<head>', '<head><meta name="robots" content="noindex">')
        self.mutate_page('name="description"', 'name="other"')
        self.assertTrue({'SEO_NOINDEX', 'SEO_DESCRIPTION'} <= self.codes())

    def test_bad_jsonld(self):
        self.mutate_page(json.dumps(self.ld), '{oops}')
        self.assertIn('LD_PARSE', self.codes())

    def test_duplicate_json_key(self):
        self.mutate_page(json.dumps(self.ld), '{"@type":"Product","@type":"Product"}')
        self.assertIn('LD_PARSE', self.codes())

    def test_jsonld_drift(self):
        self.ld['material'] = 'Steel'
        self.ld['sku'] = 'WRONG'
        self.write('product/sample.html', self.html())
        self.assertIn('LD_FACT', self.codes())

    def test_duplicate_product_schema(self):
        self.mutate_page('</head>', f'<script type="application/ld+json">{json.dumps(self.ld)}</script></head>')
        self.assertIn('LD_PRODUCT_COUNT', self.codes())

    def test_graph_supported(self):
        self.mutate_page(json.dumps(self.ld), json.dumps({'@context': 'https://schema.org', '@graph': [self.ld]}))
        self.assertEqual(Audit(self.root).run(), [])

    def test_breadcrumb_wrong_category(self):
        self.crumb['itemListElement'][2]['item'] = SITE + '/products.html?cat=wrong'
        self.write('product/sample.html', self.html())
        self.assertIn('LD_BREADCRUMB', self.codes())

    def test_unverified_offer(self):
        self.ld['offers'] = {'@type': 'Offer', 'price': 0}
        self.write('product/sample.html', self.html())
        self.assertIn('LD_UNVERIFIED_CLAIM', self.codes())

    def test_sitemap_missing_product(self):
        self.write('sitemap.xml', '<urlset/>')
        self.assertIn('SITEMAP_PRODUCTS', self.codes())

    def test_sitemap_directory_page(self):
        (self.pub / 'insights').mkdir()
        self.write('insights/index.html', '<h1>Insights</h1>')
        self.write('sitemap.xml', f'<urlset><url><loc>{self.url}</loc></url><url><loc>{SITE}/insights/</loc></url></urlset>')
        self.assertNotIn('SITEMAP_URL', self.codes())
        (self.pub / 'insights/index.html').unlink()
        self.assertIn('SITEMAP_URL', self.codes())

    def test_accessory_summary_requires_the_actual_order_terms_and_material(self):
        cases = [
            ('bird-seed-huller', 'Contact us', 'ABS+PET', 'ABS and PET',
             'Contact us for the minimum order quantity.'),
            ('hamster-70-bottom-mesh', 'Selected with cage order', 'Powder-Coated Wire', 'powder-coated wire',
             'Select the grille with your cage order.'),
            ('hamster-wheel-adapter', 'Selected with cage order', 'ABS', 'ABS',
             'Select this set with your cage order.'),
            ('hamster-universal-wheel', 'No fixed MOQ; selected with cage order', 'ABS', 'ABS',
             'No fixed MOQ. Select this set with your cage order. Material: ABS.'),
        ]
        for slug, minimum, material, visible, terms in cases:
            with self.subTest(slug=slug):
                product = dict(self.p, slug=slug, moq=minimum, material=material)
                prefix = f"- [{product['name']}]({SITE}/product/{slug}.html) — {self.size}. "
                good = prefix + ('' if 'Material:' in terms else visible + '. ') + terms
                def check(line):
                    self.write('llms.txt', line)
                    audit = Audit(self.root)
                    audit.discovery([product])
                    return {i['code'] for i in audit.issues if i['code'].startswith('LLMS_')}
                self.assertEqual(check(good), set())
                self.assertIn('LLMS_MOQ', check(good.replace(terms, 'MOQ 100 pcs.')))
                self.assertIn('LLMS_MOQ', check(good.replace(prefix, prefix + 'MOQ 100 pcs. ')))
                self.assertIn('LLMS_MATERIAL', check(good.replace(visible, 'Steel')))
                self.assertIn('LLMS_SIZE', check(good.replace(self.size, '')))

    def test_catalog_and_llms_drift(self):
        self.write('products.html', '<div></div>')
        self.write('llms.txt', f'- [Wrong]({self.url}) — size wrong, MOQ 100 pcs, ABS')
        self.assertTrue({'CATALOG_COVERAGE', 'LLMS_NAME', 'LLMS_SIZE'} <= self.codes())

    def test_dedicated_accessory_excluded_from_catalog_only(self):
        self.p['accessory_type'] = 'dedicated'
        self.sync()
        self.write('products.html', '<div></div>')
        self.assertEqual(Audit(self.root).run(), [])
        self.write('llms.txt', '')
        self.assertIn('LLMS_COVERAGE', self.codes())

    def test_cli_exit_codes_and_json(self):
        command = [sys.executable, '-B', str(Path(__file__).with_name('audit_products.py')), '--root', str(self.root), '--format', 'json']
        result = subprocess.run(command, capture_output=True, encoding='utf-8')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)['pages_checked'], 1)
        self.mutate_page('<h1>Sample &amp; Cage</h1>', '<h1>Wrong</h1>')
        result = subprocess.run(command, capture_output=True, encoding='utf-8')
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertGreater(json.loads(result.stdout)['errors'], 0)

    def test_json_nonfinite_rejected(self):
        with self.assertRaises(ValueError):
            strict_json('{"value": NaN}')

    def test_entities_and_void_elements(self):
        doc = Document('<div><img src="x"><h1>A &amp; B</h1></div>').root
        self.assertEqual(doc.find('h1')[0].text(), 'A & B')


class CatalogTests(unittest.TestCase):
    def setUp(self):
        self.public = Path(__file__).resolve().parents[1] / 'public'
        self.products = json.loads((self.public / 'data/products.json').read_text())
        self.categories = json.loads((self.public / 'data/categories.json').read_text())

    def check_catalog(self, source, products):
        expected = [p for p in products if p.get('accessory_type') != 'dedicated']
        doc = Document(source).root
        grid, = doc.find(id='all-products')
        cards = grid.find('div', **{'class': 'product-card'})
        count, = doc.find(id='catalog-count')
        self.assertEqual(count.text(), f"{len(expected)} product{'' if len(expected) == 1 else 's'}")
        self.assertEqual(len(cards), len(expected))
        script, = doc.find('script', type='application/ld+json', id='catalog-schema')
        page = strict_json(script.text())
        self.assertEqual(page['@type'], 'CollectionPage')
        self.assertEqual(page['url'], SITE + '/products.html')
        self.assertNotIn('numberOfItems', page)
        self.assertNotIn('itemListElement', page)
        listing = page['mainEntity']
        self.assertEqual(listing['@type'], 'ItemList')
        self.assertEqual(listing['numberOfItems'], len(expected))
        self.assertEqual(len(listing['itemListElement']), len(expected))
        for i, (product, card, entry) in enumerate(zip(expected, cards, listing['itemListElement']), 1):
            path = f"/product/{product['slug']}.html"
            self.assertEqual([link.attrs['href'] for link in card.find('a')], [path] * 3)
            self.assertEqual(card.find('h3')[0].text(), product['name'])
            self.assertEqual(entry, {'@type': 'ListItem', 'position': i, 'name': product['name'], 'url': SITE + path})

    def test_built_counts_follow_cards_on_all_entry_points(self):
        self.check_catalog((self.public / 'products.html').read_text(), self.products)
        total = sum(p.get('accessory_type') != 'dedicated' for p in self.products)
        home = Document((self.public / 'index.html').read_text()).root
        stat, = home.find(id='catalog-total')
        self.assertEqual(stat.text(), str(total))
        for path in [self.public / 'product.html', *(self.public / 'product').glob('*.html')]:
            with self.subTest(path=path.name):
                doc = Document(path.read_text()).root
                cta, = doc.find('section', **{'class': 'cta-banner'})
                self.assertIn(f'{total} products ', cta.find('p')[0].text())
                self.assertEqual(cta.find('a')[0].attrs['href'].lstrip('/'), 'products.html')

    def test_navigation_matches_real_collections_and_preserves_filters(self):
        pages = ('bird-cages', 'hamster-cages', 'bird-supplies', 'hamster-supplies',
                 'rabbit-guinea-pig-cages', 'cat-products', 'turtle-tanks')
        targets = {}
        for page in pages:
            doc = Document((self.public / (page + '.html')).read_text()).root
            for card in doc.find('div', **{'class': 'product-card'}):
                href = card.find('a')[0].attrs['href']
                self.assertNotIn(href, targets)
                targets[href] = '/' + page + '.html'
        filters = {'bird-travel': '?cat=bird-travel', 'smart-pet-products': '?cat=smart-pet-products',
                   'hay-rack': '?group=rabbits-guinea-pigs', 'hamster-70-reptile-fine-mesh': '?group=reptile'}
        for product in self.products:
            slug = product['slug']
            with self.subTest(slug=slug):
                path = f'/product/{slug}.html'
                doc = Document((self.public / path.lstrip('/')).read_text()).root
                target = targets.get(path)
                if not target:
                    target = '/products.html' + filters.get(slug, filters.get(product['category']))
                if product['category'] == 'bird-baths':
                    target += '#bird-baths'
                crumb, = doc.find(id='breadcrumb')
                items = strict_json(doc.find(id='breadcrumb-jsonld')[0].text())['itemListElement']
                self.assertEqual([a.attrs.get('href') for a in crumb.find('a')], ['/', '/products.html', target])
                self.assertEqual([a['item'] for a in items], [SITE + u for u in ['/', '/products.html', target, path]])
                self.assertEqual([a.text() for a in crumb.find('a')], [i['name'] for i in items[:-1]])
                if '#' in target:
                    page, anchor = target.split('#')
                    self.assertEqual(len(Document((self.public / page[1:]).read_text()).root.find(id=anchor)), 1)

    def test_home_and_footer_use_collection_pages(self):
        doc = Document((self.public / 'index.html').read_text()).root
        links = [a.attrs['href'].lstrip('/') for block in doc.find('div', **{'class': 'category-links'})
                 for a in block.find('a')]
        self.assertEqual(links, ['bird-cages.html', 'bird-supplies.html', 'hamster-cages.html', 'hamster-supplies.html'])
        cta, = [a for a in doc.find('a') if 'Explore Transparent Cages' in a.text()]
        self.assertEqual(cta.attrs['href'].lstrip('/'), 'hamster-cages.html')
        catalog = Document((self.public / 'products.html').read_text()).root
        expected = [a.attrs['href'].lstrip('/') for a in catalog.find('nav', **{'class': 'catalog-hero-links'})[0].find('a')]
        self.assertEqual(len(set(expected)), 7)
        for file in self.public.rglob('*.html'):
            for footer in Document(file.read_text()).root.find('footer'):
                with self.subTest(file=file):
                    products = footer.find('div', **{'class': 'footer-col'})[0]
                    # All seven destinations must exist in the current language.
                    locale = file.relative_to(self.public).parts[0]
                    prefix = locale + '/' if locale in ('zh','ja','es','it') else ''
                    scoped = [prefix + link for link in expected]
                    links = products.find('a')
                    self.assertEqual([a.attrs['href'].lstrip('/') for a in links], scoped)
                    for a, url in zip(links, scoped):
                        self.assertTrue((self.public / url).is_file())
                        self.assertNotIn('data-english', a.attrs)
                        self.assertNotEqual(a.attrs.get('hreflang'), 'en')

    def test_model_links_use_supported_ordering_relationships(self):
        def links(slug):
            doc = Document((self.public / 'product' / (slug+'.html')).read_text()).root
            self.assertFalse(doc.find('div', **{'class': 'compatible-accessories-section'}))
            region, = doc.find('nav', **{'class': 'model-links'})
            urls = [a.attrs['href'] for a in region.find('a')]
            self.assertTrue(urls)
            self.assertEqual(len(urls), len(set(urls)))
            self.assertNotIn('/product/'+slug+'.html', urls)
            return {u.split('/')[-1].removesuffix('.html') for u in urls}
        expected = {
            'hamster-pipe-set-43': ['hamster-43-cage'],
            'hamster-pipe-set-62': ['hamster-62-cage'],
            'hamster-wheel-adapter': ['hamster-62-cage', 'hamster-75-cage'],
            'hamster-70-bottom-mesh': ['hamster-70-folding-low', 'hamster-70-folding-high'],
            'hamster-multifunction-wall-mount': ['hamster-43-cage', 'hamster-62-cage', 'hamster-75-cage'],
        }
        for item, models in expected.items():
            self.assertEqual(links(item), set(models))
            for model in models:
                self.assertIn(item, links(model))
        for model in ('hamster-75-cage', 'hamster-70-folding-low', 'hamster-70-folding-high', 'hamster-external-enclosure'):
            self.assertFalse(any('pipe' in s or 'tube' in s for s in links(model)))
        self.assertNotIn('hamster-70-reptile-fine-mesh', links('hamster-70-bottom-mesh'))
        self.assertEqual(links('travel-feeding-set'), {'bird-travel-23', 'bird-travel-26', 'bird-travel-30'})
        grille = Document((self.public / 'product/hamster-70-bottom-mesh.html').read_text()).root
        section, = grille.find('nav', **{'class': 'model-links'})
        self.assertEqual([a.text() for a in section.find('small')], ['Height: 34 cm', 'Height: 39.5 cm'])
        self.assertIn('bottom grille is optional', section.text())
        double = Document((self.public / 'product/bird-490-double-transparent-door.html').read_text()).root
        guide, = double.find(id='procurement-guide')
        for detail in ('10 kg packed', '11.83 kg packed', 'one cage per 51 × 51 × 27 cm carton'):
            self.assertIn(detail, guide.text())

    def test_bird_baths_are_listed_and_ordered_independently(self):
        slugs = ['bird-bathroom-small', 'bird-space-bathroom-regular', 'bird-space-bathroom-grate']
        listings = [Document((self.public / name).read_text()).root
                    for name in ['products.html', 'bird-supplies.html']]
        llms = (self.public / 'llms.txt').read_text()
        baths = llms.split('### Bird Baths\n')[1].split('### ')[0]
        for slug in slugs:
            with self.subTest(slug=slug):
                url = f'/product/{slug}.html'
                self.assertEqual(llms.count(SITE + url), 1)
                self.assertIn('available wholesale without a cage purchase',
                              next(line for line in baths.splitlines() if SITE + url in line))
                self.check_bird_bath(slug, url, listings)

    def check_bird_bath(self, slug, url, listings):
        bath, = [p for p in self.products if p['slug'] == slug]
        self.assertEqual(bath['category'], 'bird-baths')
        self.assertNotIn('accessory_type', bath)
        for doc in listings:
            card, = [c for c in doc.find('div', **{'class': 'product-card'})
                     if c.find('a', href=url)]
            self.assertEqual(card.attrs['data-cat'], 'bird-baths')
            self.assertIn('Bird Baths', card.text())
        detail = Document((self.public / url.lstrip('/')).read_text()).root
        self.assertIn('Wholesale Bird Baths', detail.find('title')[0].text())
        self.assertIn('without purchasing a cage', detail.find('div', **{'class': 'product-detail-info'})[0].text())
        self.assertNotIn('Compatible with most standard cage models', detail.text())
        self.assertEqual(strict_json(detail.find(id='product-jsonld')[0].text())['category'], 'Bird Baths')
        crumb = strict_json(detail.find(id='breadcrumb-jsonld')[0].text())['itemListElement'][-2]
        self.assertEqual(crumb['name'], 'Bird Baths')
        self.assertEqual(crumb['item'], SITE + '/bird-supplies.html#bird-baths')
        for key in ('description', 'keywords'):
            self.assertNotIn('bird cage accessories', detail.find('meta', name=key)[0].attrs['content'].lower())

    def test_regenerate_in_order_with_dedicated_and_escaped_names(self):
        from sync_product_output import catalog_products, sync_catalog
        sample = dict(self.products[0], slug='sample', name='A & B </script> "cage"')
        other = dict(sample, slug='second', name='Second')
        special = dict(sample, slug='hidden', accessory_type='dedicated')
        page = (self.public / 'products.html').read_text()
        for products in ([sample, special, other], [other, sample], [special, other], [special], [sample]):
            with self.subTest(slugs=[p['slug'] for p in products]):
                listed = catalog_products(products)
                page = sync_catalog(page, listed, self.categories)
                self.check_catalog(page, products)
                self.assertEqual(sync_catalog(page, listed, self.categories), page)


class ComparisonTests(unittest.TestCase):
    def setUp(self):
        self.public = Path(__file__).resolve().parents[1] / 'public'
        self.catalog = json.loads((self.public / 'data/products.json').read_text())
        self.categories = json.loads((self.public / 'data/categories.json').read_text())
        self.categories['_products'] = self.catalog

    def test_650_buyer_guide_and_quote_targets(self):
        from urllib.parse import parse_qs, urlsplit
        from sync_product_output import sync_page

        pair = [p for p in self.catalog if p['slug'] in ('bird-650-glass-door', 'bird-650-pet-door')]
        self.assertEqual(len(pair), 2)
        joint_targets = set()
        for product in pair:
            source = (self.public / 'product' / (product['slug'] + '.html')).read_text()
            self.assertEqual(source, sync_page(source, product, self.categories))
            page = Document(source).root
            guide, = page.find('section', id='procurement-guide')
            links = [a.attrs['href'] for a in page.find('a') if a.attrs['href'].startswith('/contact.html?')]
            values = [parse_qs(urlsplit(url).query)['product'][0] for url in links]
            self.assertEqual(values.count(product['name']), 2)
            joint, = (value for value in values if value != product['name'])
            joint_targets.add(joint)
            self.assertLessEqual(len(joint), 160)
            for model in pair:
                self.assertIn(model['id'].upper(), joint)
                card, = guide.find('article', **{'data-model': model['slug']})
                self.assertEqual(card.find('img')[0].attrs['src'], '/' + model['image'])
                self.assertIn(model['net_weight'] + ' kg', card.text())
                for value in model['gross_weight'].split(';'):
                    self.assertIn(value.split(':')[-1].strip() + ' kg', card.text())
            self.assertEqual(len(guide.find(**{'aria-current': 'page'})), 1)
            self.assertEqual(len(page.find('a', href='#procurement-guide')), 1)
            schema = json.loads(page.find('script', id='product-jsonld')[0].text())
            facts = {prop['name']: prop['value'] for prop in schema['additionalProperty']}
            self.assertEqual(facts['Door material'], 'Glass' if 'glass' in product['slug'] else 'PET')
            self.assertNotIn('offers', schema)
            self.assertIn(facts['Net weight'], guide.text())
        self.assertEqual(len(joint_targets), 1)

    def test_650_combined_minimums_are_visible_and_match_each_model_schema(self):
        for door in ('glass', 'pet'):
            page = Document((self.public / 'product' / f'bird-650-{door}-door.html').read_text()).root
            order, = page.find('div', **{'class': 'door-order'})
            mix, = order.find('ul', **{'class': 'door-mix'})
            doors, mesh = [item.text() for item in mix.find('li')]
            custom, = order.find('p', **{'class': 'custom-minimum'})
            self.assertIn('glass and PET door models to reach 100 cages in total', doors)
            self.assertIn('50 of each', doors)
            self.assertIn('For the same door type', mesh)
            self.assertIn('iron wire and 304 stainless steel mesh options to reach 100 cages', mesh)
            self.assertIn('private labels, logo printing, custom colors or custom packaging', custom.text())
            self.assertIn('confirm the minimum when you request a quote', custom.text())
            self.assertNotRegex(custom.text(), r'\d')
            schema = json.loads(page.find('script', id='product-jsonld')[0].text())
            values = {p['name']: p['value'] for p in schema['additionalProperty']}
            self.assertEqual(values['Minimum order quantity'], '100 pcs')
            self.assertEqual(values['Mixed door types'], doors)
            self.assertEqual(values['Mixed wire materials'], mesh)
            self.assertEqual(values['Custom order minimum'], custom.text())

    def test_650_recheck_terms_if_both_products_change_together(self):
        from sync_product_output import bird_650_guide

        for field, value in [('moq', 120), ('material_options', [{'name': 'Other wire'}])]:
            pair = {p['slug']: {**p, field: value} for p in self.catalog
                    if p['slug'] in ('bird-650-glass-door', 'bird-650-pet-door')}
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, 'shared order details'):
                bird_650_guide(pair['bird-650-glass-door'], pair)

    def test_650_comparison_tracks_catalog_changes_on_both_pages(self):
        from sync_product_output import sync_page

        glass = next(p for p in self.catalog if p['slug'] == 'bird-650-glass-door')
        pet = next(p for p in self.catalog if p['slug'] == 'bird-650-pet-door')
        pet['gross_weight'] = 'Wire: 8.12; 304 stainless steel: 8.03'
        glass['net_weight'] = '10.21'
        for model in (glass, pet):
            source = (self.public / 'product' / (model['slug'] + '.html')).read_text()
            page = Document(sync_page(source, model, self.categories)).root
            guide, = page.find('section', id='procurement-guide')
            for value in ['8.12 kg', '8.03 kg', '10.21 kg']:
                self.assertIn(value, guide.text())

    def test_650_only_combines_matching_catalog_fields(self):
        from sync_product_output import bird_650_guide, bird_650_weights

        lookup = {p['slug']: p for p in self.catalog}
        pet, glass = (lookup['bird-650-pet-door'], lookup['bird-650-glass-door'])
        for key, value in [('moq', '80 sets'), ('pcs_per_ctn', '2'), ('size', '64*46*62'),
                           ('meas', '73*50*21'), ('material_options', [{'name': 'Different wire'}])]:
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, 'shared order details'):
                bird_650_guide(glass, {**lookup, pet['slug']: {**pet, key: value}})
        with self.assertRaisesRegex(ValueError, 'gross weight'):
            bird_650_weights({**pet, 'gross_weight': 'Ask first'})
        self.assertEqual(bird_650_weights({**glass, 'gross_weight': '8.32'}), [('', '8.32 kg')])

    def test_rebuilds_truncated_configuration_instead_of_patching_remaining_row(self):
        import re
        from sync_product_output import sync_page

        product = next(p for p in self.catalog if p['slug'] == 'bird-650-pet-door')
        template = (self.public / 'product/bird-650-pet-door.html').read_text()
        # One stale row in the old wrapper, with no row for the page itself.
        damaged = '''<div style="margin:20px 0;">
        <h3>Available Configurations (2 options)</h3>
        <div style="overflow-x:auto;">
          <table class="spec-table" style="font-size:13px;">
            <tr><th>Model</th><th>Size</th><th>MOQ</th><th></th></tr>
            <tr style=""><td>Old name</td><td>?</td><td>?</td>
              <td><a href="/product/bird-650-glass-door.html">View</a></td></tr>
          </table>
        </div>
      </div>'''
        pattern = (r'<section id="product-comparison".*?</section>|'
                   r'<div style="margin:20px 0;">\s*<h3[^>]*>Available Configurations.*?</table>\s*</div>\s*</div>')
        source, count = re.subn(pattern, damaged, template, flags=re.S)
        self.assertEqual(count, 1)
        result = sync_page(source, product, self.categories)
        tables = Document(result).root.find('table')
        self.assertEqual(len(tables), 2)
        rows = [row for row in tables[1].find('tr') if row.find('td')]
        self.assertEqual(len(rows), 2, 'Missing current model was not rebuilt')
        self.assertEqual(len(tables[1].find(**{'aria-current':'page'})), 1)
        self.assertEqual([a.attrs['href'] for a in tables[1].find('a')], ['/product/bird-650-glass-door.html'])
        self.assertIn(product['name'], tables[1].text())
        self.assertNotIn('Old name', result)
        self.assertEqual(result, sync_page(result, product, self.categories))
        self.assertEqual(result, sync_page(source.replace(damaged, ''), product, self.categories))

    def test_groups_are_explicit_ordered_and_unambiguous(self):
        from sync_product_output import COMPARISON_BY_SLUG, comparison_groups

        sample = {'title': 'Compare', 'unit': 'models', 'slugs': ['b', 'a', 'b']}
        group, = comparison_groups([sample])
        self.assertEqual(group['slugs'], ['b', 'a'])
        self.assertEqual(group['title'], 'Compare (2 models)')
        for invalid in ([sample, sample], [dict(sample, slugs=['a', 'a'])],
                        [dict(sample, browse='/products.html')], [dict(sample, slugs=[])]):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                comparison_groups(invalid)
        for expected in [
            ['bird-490-iron-wire-single', 'bird-490-iron-wire-upgraded'],
            ['bird-490-transparent-door-single', 'bird-490-transparent-door-splash'],
            ['bird-490-double-transparent-door', 'bird-490-double-splash-proof'],
            ['bird-490-triple-standard', 'bird-490-triple-splash-proof'],
            ['bird-650-pet-door', 'bird-650-glass-door'],
            ['bird-travel-23', 'bird-travel-26', 'bird-travel-30', 'bird-travel-42'],
            ['bird-parrot-nest', 'bird-parrot-nest-large'],
        ]:
            for slug in expected:
                self.assertEqual(COMPARISON_BY_SLUG[slug]['slugs'], expected)
        cups = COMPARISON_BY_SLUG['bird-feeder-cup-no1']
        self.assertEqual(set(cups['slugs']), {p['slug'] for p in self.catalog if p['name'].startswith('Bird Feeding Cup')})
        self.assertNotIn('Configurations', cups['title'])
        self.assertNotIn('hamster-wheel-adapter', COMPARISON_BY_SLUG)
        self.assertEqual(COMPARISON_BY_SLUG['bird-no-mess-parrot-feeder']['browse'], '/bird-supplies.html')

    def test_configuration_rows_escape_values_and_keep_moq_conditions(self):
        from sync_product_output import comparison_html

        products = {'a': dict(name='Small & <Clear>', moq='100 sets', size=''),
                    'b': dict(name='"Large"', moq='50 pcs per color', size={'w': 15, 'd': 18, 'h': 16})}
        group = dict(title='Models (2 options)', slugs=['a', 'b'], note='Fit & dimensions')
        html = comparison_html(group, 'a', products)
        self.assertIn('Small &amp; &lt;Clear&gt;', html)
        self.assertIn('Fit &amp; dimensions', html)
        self.assertIn('Ask for size', html)
        self.assertIn('100 sets</td>', html)
        self.assertIn('50 pcs per color</td>', html)
        self.assertIn('15 × 18 × 16 cm', html)
        self.assertNotIn('sets pcs', html)

    def test_unrelated_tables_and_ambiguous_markup(self):
        from sync_product_output import sync_comparison

        original = '<table><tr><td>Unrelated</td></tr></table><div class="inquiry-box"></div>'
        self.assertEqual(sync_comparison(original, 'unspecified', {}), original)
        stale = '<section id="product-comparison"></section>'
        with self.assertRaises(ValueError):
            sync_comparison(stale + original, 'unspecified', {})
        with self.assertRaises(ValueError):
            sync_comparison(stale + stale + original, 'bird-650-pet-door', {})
        with self.assertRaises(ValueError):
            sync_comparison('<h3>Available Configurations</h3>' + original, 'bird-650-pet-door', {})

    def test_built_comparisons_match_the_catalog_and_link_both_ways(self):
        from sync_product_output import COMPARISON_BY_SLUG, COMPARISONS, format_moq, format_size

        by_slug = {p['slug']: p for p in self.catalog}
        self.assertLessEqual(COMPARISON_BY_SLUG.keys(), by_slug.keys())
        legacy = Document((self.public / 'product.html').read_text()).root
        data, = legacy.find('script', id='product-comparison-groups')
        self.assertEqual(json.loads(data.text()), COMPARISONS)
        for slug in by_slug:
            with self.subTest(slug=slug):
                doc = Document((self.public / f'product/{slug}.html').read_text()).root
                sections = doc.find('section', id='product-comparison')
                group = COMPARISON_BY_SLUG.get(slug)
                self.assertEqual(len(sections), int(bool(group)))
                if not group:
                    continue
                section, = sections
                if 'browse' in group:
                    self.assertFalse(section.find('table'))
                    self.assertEqual([a.attrs['href'] for a in section.find('a')], [group['browse']])
                    continue
                self.assertEqual(section.find('h3')[0].text(), group['title'])
                table, = section.find('table')
                rows = table.find('tbody')[0].find('tr')
                self.assertEqual([r.attrs['data-product'] for r in rows], group['slugs'])
                self.assertIn(f'({len(rows)} ', group['title'])
                self.assertEqual(len(table.find(**{'aria-current': 'page'})), 1)
                for row, target in zip(rows, group['slugs']):
                    product = by_slug[target]
                    self.assertIn(product['name'], row.find('th')[0].text())
                    self.assertEqual(bool(row.find(**{'aria-current': 'page'})), target == slug)
                    self.assertEqual([a.attrs['href'] for a in row.find('a')],
                                     [] if target == slug else [f'/product/{target}.html'])
                    size, moq = row.find('td')
                    self.assertEqual(size.text(), format_size(product.get('size')) or 'Ask for size')
                    self.assertEqual(moq.text(), format_moq(product.get('moq')) or 'Contact for order-specific MOQ')


if __name__ == '__main__':
    unittest.main()
