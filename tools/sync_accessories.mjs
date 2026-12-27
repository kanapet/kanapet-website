// Sync and verify accessory recommendations without rebuilding customized pages.
import {readFileSync, writeFileSync} from 'node:fs';
import {resolve} from 'node:path';
import vm from 'node:vm';
import assert from 'node:assert/strict';
const root = resolve(process.argv.slice(2).find(arg => arg !== '--check') || '.');
const catalog = JSON.parse(readFileSync(resolve(root, 'public/data/products.json'), 'utf8'));
const context = vm.createContext({document:{addEventListener(){}},console,URLSearchParams,catalog});
vm.runInContext(readFileSync(resolve(root,'public/js/main.js'),'utf8'),context);
vm.runInContext('products = catalog',context);
function bounds(html, start) {
  const tags = /<(?:[^"'<>]|"[^"]*"|'[^']*')*>/g;
  tags.lastIndex=start;
  let depth=0;
  for(let m; (m=tags.exec(html));) {
    if(/^<div\b/i.test(m[0])) depth++;
    if(/^<\/div\s*>/i.test(m[0]) && --depth===0) return {start,end:tags.lastIndex,close:m.index};
  }
  throw new Error('Unclosed product section');
}
const check = process.argv.includes('--check');
let changed = 0;
const ids = new Set(catalog.map(p => p.id));
for (const product of catalog) {
  if (product.fit_note) {
    assert.ok(Array.isArray(product.compatible_with) && product.compatible_with.length, product.id);
    assert.equal(new Set(product.compatible_with).size, product.compatible_with.length, product.id);
    for (const id of product.compatible_with) assert.ok(ids.has(id), id);
  }
  context.fixture = product;
  const output = vm.runInContext('renderCompatibleAccessories(fixture)', context);
  const note = vm.runInContext('renderAccessoryFit(fixture)', context);
  const file = resolve(root, `public/product/${product.slug}.html`);
  const original = readFileSync(file, 'utf8');
  let html = original;
  if (product.category === 'hamster-cages') {
    assert.ok(html.includes('<nav class="model-links"'), 'Generate model links before syncing '+product.slug);
    assert.equal(output, '');
  }
  // Only replace the two sections this generator owns. Other product-specific
  // features, comparison tables, ordering links and inquiry boxes stay intact.
  const oldNote = html.indexOf('<div class="product-fit"');
  if (oldNote >= 0) {
    const b = bounds(html, oldNote);
    html = html.slice(0, b.start) + html.slice(b.end);
  }
  if (note) {
    const spec = html.indexOf('<table class="spec-table">');
    const end = html.indexOf('</table>', spec);
    assert.ok(spec >= 0 && end > spec, product.slug + ' missing specifications');
    html = html.slice(0, end + 8) + note + html.slice(end + 8);
    html = html.replace(/\s*<li>Compatible with most standard cage models<\/li>/g, '');
  }
  const at = html.indexOf('<div class="compatible-accessories-section">');
  if (at >= 0) {
    const b = bounds(html, at);
    html = html.slice(0, b.start) + output + html.slice(b.end);
  } else if (output) {
    const detail = /<div\b[^>]*id="product-detail"[^>]*>/.exec(html);
    assert.ok(detail, product.slug);
    const b = bounds(html, detail.index);
    html = html.slice(0, b.close) + output + html.slice(b.close);
  }
  if (html !== original) {
    changed++;
    if (!check) writeFileSync(file, html);
    else console.error('Accessory content out of sync: ' + product.slug);
  }
}
if (check) assert.equal(changed, 0);
console.log(`Accessory fit verified for ${catalog.length} products; ${changed} pages changed.`);
