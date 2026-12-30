// Exercise the real legacy detail renderer with a minimal DOM, without network.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';

const source = readFileSync(new URL('../public/js/main.js', import.meta.url), 'utf8');
const catalog = JSON.parse(readFileSync(new URL('../public/data/products.json', import.meta.url), 'utf8'));
const categories = JSON.parse(readFileSync(new URL('../public/data/categories.json', import.meta.url), 'utf8'));

function render(product, items = [product], groupData = null, navigation = null) {
  const nodes = new Map([['product-detail', { innerHTML: '' }]]);
  if (navigation) {
    nodes.set('breadcrumb', { innerHTML: '' });
    nodes.set('product-navigation', { textContent: navigation });
  }
  if (groupData) nodes.set('product-comparison-groups', { textContent: groupData });
  const context = vm.createContext({
    URLSearchParams, console, items, fixtureCategories: categories,
    window: { location: { search: `?slug=${product.slug}`, origin: 'https://www.kanapet.com' } },
    document: {
      addEventListener() {},
      getElementById(id) { return nodes.get(id) || null; },
      querySelector() { return { setAttribute() {} }; },
      createElement() { return { setAttribute() {} }; },
      head: { appendChild(node) { if (node.id) nodes.set(node.id, node); } }
    }
  });
  vm.runInContext(source, context);
  vm.runInContext('products = items; categories = fixtureCategories; renderProductDetail();', context);
  return nodes;
}

for (const slug of ['bird-parrot-nest', 'bird-parrot-nest-large']) {
  const p = catalog.find(p => p.slug === slug);
  const nodes = render(p);
  assert.ok(nodes.get('product-detail').innerHTML.includes(`SKU: ${p.sku} |`));
  for (const id of ['product-jsonld', 'product-schema']) {
    assert.equal(JSON.parse(nodes.get(id).textContent).sku, p.sku);
  }
}

const cup = catalog.find(p => p.slug === 'bird-feeder-cup-no1');
const nodes = render(cup);
assert.ok(nodes.get('product-detail').innerHTML.includes(
  '<th>Carton Size (W×D×H)</th><td>56.5 × 37 × 35 cm (22.2 × 14.6 × 13.8 in)</td>'
));
assert.equal(JSON.parse(nodes.get('product-jsonld').textContent).sku, cup.id.toUpperCase());

// The explicit carton_size field is authoritative when the legacy meas field differs.
const conflicting = render({ ...cup, meas: '10*20*30', carton_size: '40*50*60' });
assert.ok(conflicting.get('product-detail').innerHTML.includes(
  '<th>Carton Size (W×D×H)</th><td>40 × 50 × 60 cm (15.7 × 19.7 × 23.6 in)</td>'
));
const unknown = render({ ...cup, meas: '', carton_size: '' });
assert.ok(!unknown.get('product-detail').innerHTML.includes('<th>Carton Size (W×D×H)</th>'));
console.log('Product renderer regression checks passed');

// Compare the real fallback's output with every static comparison, including
// products with no series, a shared but misleading series, and ID/slug aliases.
const legacyPage = readFileSync(new URL('../public/product.html', import.meta.url), 'utf8');
const groupData = legacyPage.match(/<script [^>]*id="product-comparison-groups">([^<]*)<\/script>/)[1];
const navData = legacyPage.match(/<script [^>]*id="product-navigation">([^<]*)<\/script>/)[1];
const modelLinks = html => html.match(/<nav class="model-links".*?<\/nav>/g) || [];
const comparison = html => html.match(/<section id="product-comparison"[^>]*>[\s\S]*?<\/section>/g)
  ?.map(block => block.replace(/>\s+</g, '><')) || [];
for (const product of catalog) {
  const page = readFileSync(new URL('../public/product/' + product.slug + '.html', import.meta.url), 'utf8');
  const result = render(product, catalog, groupData, navData);
  const legacy = result.get('product-detail').innerHTML;
  const crumb = page.match(/<div [^>]*id="breadcrumb"[^>]*>(.*?)<\/div>/)[1];
  assert.equal(result.get('breadcrumb').innerHTML, crumb, product.slug + ' breadcrumb');
  assert.deepEqual(modelLinks(legacy), modelLinks(page), product.slug + ' model links');
  for (const source of [legacy, page]) {
    if (product.category === 'hamster-cages') {
      assert.equal(modelLinks(source).length, 1, product.slug);
      assert.ok(!source.includes('class="compatible-accessories-section"'), product.slug);
    }
    if (modelLinks(source).length) {
      assert.ok(source.indexOf('class="inquiry-box"') < source.indexOf('class="model-links"'), product.slug);
    }
  }
  assert.deepEqual(comparison(legacy), comparison(page), product.slug);
  assert.ok(!legacy.includes('class="spec-table" style="font-size:13px;"'), product.slug);
}
console.log('Static and legacy product comparisons agree for ' + catalog.length + ' pages');

// The static catalog is the reference for the initial render, including URL order.
const catalogHTML = readFileSync(new URL('../public/products.html', import.meta.url), 'utf8');
const rawList = catalogHTML.match(/<script type="application\/ld\+json" id="catalog-schema">([^<]*)<\/script>/)[1];
const catalogNodes = new Map([
  ['all-products', {}], ['catalog-page-title', {}], ['catalog-schema', { textContent: rawList }],
]);
const sandbox = vm.createContext({
  document: { addEventListener() {}, getElementById(id) { return catalogNodes.get(id); } },
  window: {}, URL, catalog, fixtureCategories: categories,
});
vm.runInContext(source, sandbox);
vm.runInContext('products = catalog; categories = fixtureCategories;', sandbox);
const listed = catalog.filter(p => p.accessory_type !== 'dedicated');
function checkView(items) {
  sandbox.selection = items;
  vm.runInContext("renderCatalog(selection, 'All products')", sandbox);
  const heading = catalogNodes.get('catalog-page-title').innerHTML;
  const cards = catalogNodes.get('all-products').innerHTML;
  const script = catalogNodes.get('catalog-schema').textContent;
  const collection = JSON.parse(script);
  const list = collection.mainEntity;
  assert.ok(heading.includes('id="catalog-count">' + items.length + (items.length === 1 ? ' product' : ' products') + '</span>'));
  assert.equal(list.numberOfItems, items.length);
  assert.equal(list.itemListElement.length, items.length);
  assert.equal(cards.includes('No products found.'), !items.length);
  assert.ok(!script.includes('<'));
  const links = Array.from(cards.matchAll(/<a href="([^"]+)" class="product-name-link">/g), m => m[1]);
  assert.deepEqual(links, items.map(p => '/product/' + p.slug + '.html'));
  assert.deepEqual(list.itemListElement, items.map((p, i) => ({
    '@type': 'ListItem', position: i + 1, name: p.name, url: new URL(links[i], collection.url).href,
  })));
  return collection;
}
const current = vm.runInContext('products.filter(isCatalogProduct)', sandbox);
assert.deepEqual(Array.from(current, p => p.slug), listed.map(p => p.slug));
const bathSlugs = ['bird-bathroom-small', 'bird-space-bathroom-regular', 'bird-space-bathroom-grate'];
for (const slug of bathSlugs) {
  sandbox.bath = listed.find(p => p.slug === slug);
  assert.ok(sandbox.bath);
  assert.match(vm.runInContext('catalogLabel(bath)', sandbox), /· Bird Baths$/);
  assert.ok(vm.runInContext("catalogGroup('bird').subcategories.find(s => s.id === 'baths').matches(bath)", sandbox));
  assert.ok(!vm.runInContext("catalogGroup('bird').subcategories.find(s => s.id === 'accessories').matches(bath)", sandbox));
}
// Check the actual model IDs, including the small nest's different URL slug.
// A missing decision must not be filled with a generic accessory.
const regular = [
  'bird-400-wire', 'bird-470-wire', 'bird-650-glass-door', 'bird-650-pet-door',
  'bird-490-iron-wire-single', 'bird-490-iron-wire-upgraded',
  'bird-490-transparent-door-single', 'bird-490-transparent-door-splash',
  'bird-490-double-transparent-door', 'bird-490-double-splash-proof',
  'bird-490-triple-standard', 'bird-490-triple-splash-proof'
];
const smallTravel = ['bird-travel-23', 'bird-travel-26', 'bird-travel-30'];
const expectedFit = new Map([
  ['bird-no-mess-parrot-feeder', regular],
  ['bird-parrot-nest-small', regular],
  ['bird-parrot-nest-large', regular],
  ['bird-windmill-toy', [...regular, 'bird-travel-42']],
  ['travel-feeding-set', smallTravel],
  ['hay-rack', ['rabbit-650-cage', 'guinea-pig-650-cage']]
]);
const separate = new Set(['travel-feeding-set', 'hay-rack']);
const byID = new Map(catalog.map(p => [p.id, p]));
for (const [id, models] of expectedFit) {
  const item = byID.get(id);
  assert.deepEqual([...item.compatible_with].sort(), [...models].sort(), id);
  assert.equal(Boolean(item.sold_separately), separate.has(id), id);
  assert.ok(models.every(model => byID.has(model)), id);
  assert.notEqual(item.accessory_type, 'universal', id);
}
const recommendations = html => Array.from(html.matchAll(/<a class="accessory-card" href="\/product\/([^"]+)\.html">/g), m => m[1]);
let pairs = 0;
for (const item of catalog) {
  const expected = [...expectedFit].filter(([, ids]) => ids.includes(item.id)).map(([id]) => byID.get(id).slug);
  const legacy = render(item, catalog).get('product-detail').innerHTML;
  const page = readFileSync(new URL('../public/product/' + item.slug + '.html', import.meta.url), 'utf8');
  for (const html of [legacy, page]) {
    if ((item.category.endsWith('-accessories') || item.category === 'smart-pet-products') && !item.features?.length) {
      assert.doesNotMatch(html, /Compatible with most standard cage models|Available in multiple colors and sizes|Made from food-grade, pet-safe materials/, item.id);
      assert.doesNotMatch(html, /routine installation, use and cleaning<\/li>\s*<li>Easy to install and clean/, item.id);
    }
    const links = recommendations(html);
    assert.deepEqual(links.sort(), [...expected].sort(), item.id + ' confirmed links');
    assert.equal(html.includes('class="compatible-accessories-section"'), expected.length > 0, item.id);
    assert.ok(!links.some(slug => bathSlugs.includes(slug)), item.id);
    assert.doesNotMatch(html, /Recommended Universal Accessories|>Universal Fit</, item.id);
    if (expected.length) {
      assert.ok(html.indexOf('class="inquiry-box"') < html.indexOf('class="compatible-accessories-section"'));
      assert.equal((html.match(/>Sold separately</g) || []).length, expected.filter(s => separate.has(s)).length);
    }
    const note = html.match(/<div class="product-fit"[^>]*>.*?<p[^>]*>([^<]+)<\/p>/s);
    assert.equal(Boolean(note), expectedFit.has(item.id), item.id);
    if (note) {
      assert.equal(note[1], item.fit_note + (separate.has(item.id) ? ' Sold separately.' : ''));
      assert.ok(!html.includes('Compatible with most standard cage models'), item.id);
      if (item.id === 'hay-rack') assert.match(note[1], /650 rabbit cage and the 650 guinea pig cage/i);
      else if (item.id === 'travel-feeding-set') assert.match(note[1], /Fits 23, 26 and 30 travel cages\. Does not fit the 42 travel cage\./);
      else if (item.id === 'bird-windmill-toy') assert.match(note[1], /650 bird cages and the 42 travel cage\. Does not fit 23, 26 or 30 travel cages\./);
      else assert.match(note[1], /650 bird cages\. Does not fit 23, 26, 30 or 42 travel cages\./);
    }
  }
  pairs += expected.length;
}
assert.equal(pairs, 54);
console.log('Confirmed accessory links agree across static and legacy pages for ' + pairs + ' pairs');
assert.deepEqual(checkView(listed), JSON.parse(rawList));
checkView(listed.filter(p => p.category === 'bird-travel').reverse());
checkView([]);
checkView([{ ...listed[0], name: 'Example & "sample" </script>' }]);
assert.ok(catalogNodes.get('all-products').innerHTML.includes('Example &amp; &quot;sample&quot; &lt;/script&gt;'));
assert.deepEqual(checkView(listed), JSON.parse(rawList));
console.log('Catalog cards, counts and ItemList agree before and after filtering');
