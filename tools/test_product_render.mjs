// Exercise the real legacy detail renderer with a minimal DOM, without network.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';

const source = readFileSync(new URL('../public/js/main.js', import.meta.url), 'utf8');
const catalog = JSON.parse(readFileSync(new URL('../public/data/products.json', import.meta.url), 'utf8'));
const categories = JSON.parse(readFileSync(new URL('../public/data/categories.json', import.meta.url), 'utf8'));

function render(product, items = [product], groupData = null) {
  const nodes = new Map([['product-detail', { innerHTML: '' }]]);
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
const comparison = html => html.match(/<section id="product-comparison"[^>]*>[\s\S]*?<\/section>/g)
  ?.map(block => block.replace(/>\s+</g, '><')) || [];
for (const product of catalog) {
  const page = readFileSync(new URL('../public/product/' + product.slug + '.html', import.meta.url), 'utf8');
  const legacy = render(product, catalog, groupData).get('product-detail').innerHTML;
  assert.deepEqual(comparison(legacy), comparison(page), product.slug);
  assert.ok(!legacy.includes('class="spec-table" style="font-size:13px;"'), product.slug);
}
console.log('Static and legacy product comparisons agree for ' + catalog.length + ' pages');
