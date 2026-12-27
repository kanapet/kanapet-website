import assert from 'node:assert/strict';
import worker from '../worker/index.js';

const env = {
  ASSETS: {
    fetch: async () => new Response('asset', { status: 200 })
  }
};

async function request(url, init = {}) {
  return worker.fetch(new Request(url, init), env);
}

for (const path of ['/product/hamster-ball-180.html', '/data/products.json', '/js/data.js?v=17']) {
  const result = await request('https://www.kanapet.com' + path);
  assert.equal(result.headers.get('cache-control'), 'no-cache, must-revalidate');
}
const fingerprinted = await request('https://www.kanapet.com/js/data.js?v=abcdef123456');
assert.equal(fingerprinted.headers.get('cache-control'), 'public, max-age=31536000, immutable');

let response = await request('http://kanapet.com/contact.html?from=old');
assert.equal(response.status, 301);
assert.equal(response.headers.get('location'), 'https://www.kanapet.com/contact.html?from=old');

for (const path of ['/insights', '/insights/index.html', '/insights/custom-pet-product-development-process', '/insights/custom-pet-product-development-process/index.html']) {
  const result = await request('https://www.kanapet.com' + path);
  assert.equal(result.status, 301);
  assert.equal(result.headers.get('location'), 'https://www.kanapet.com' + path.replace(/\/index\.html$/, '/').replace(/\/?$/, '/'));
}
const insightsAssets = [];
const insightsEnv = { ASSETS: { fetch: async req => { insightsAssets.push(new URL(req.url).pathname); return new Response('Insights'); } } };
response = await worker.fetch(new Request('https://www.kanapet.com/insights/custom-pet-product-development-process/'), insightsEnv);
assert.equal(response.status, 200);
assert.equal(insightsAssets[0], '/insights/custom-pet-product-development-process/index.html');

// The page URL alone determines language, including when a browser prefers Chinese.
const localeRoutes = new Map([
  ['/ja', '/ja/'],
  ['/ja/index.html?from=home', '/ja/?from=home'],
  ['/it', '/it/'],
  ['/es/index.html', '/es/'],
  ['/zh', '/zh/'],
  ['/zh/index.html?from=home', '/zh/?from=home'],
  ['/zh/insights', '/zh/insights/'],
  ['/it/insights/sample/index.html?from=local', '/it/insights/sample/?from=local'],
  ['/ja/insights/sample', '/ja/insights/sample/'],
  ['/es/insights', '/es/insights/'],
  ['/zh/insights/custom-pet-product-quotation-checklist/index.html', '/zh/insights/custom-pet-product-quotation-checklist/'],
  ...['ja','es','it'].flatMap(lang => [
    [`/${lang}/product.html`, `/${lang}/products.html`],
    [`/${lang}/product.html?slug=bird-travel-42`, `/${lang}/product/bird-travel-42.html`],
    [`/${lang}/product.html?slug=bird-parrot-nest-old`, `/${lang}/product/bird-no-mess-parrot-feeder.html`],
    [`/${lang}/product/hamster-bite-guard.html?from=legacy`, `/${lang}/product/hamster-tube-anti-chew-ring.html?from=legacy`]
  ]),
  ['/zh/product.html', '/zh/products.html'],
  ['/zh/product.html?slug=bird-650-glass-door', '/zh/product/bird-650-glass-door.html'],
  ['/zh/product.html?slug=bird-parrot-nest-old', '/zh/product/bird-no-mess-parrot-feeder.html'],
  ['/zh/product/hamster-bite-guard.html?from=legacy', '/zh/product/hamster-tube-anti-chew-ring.html?from=legacy'],
]);
for (const [from, to] of localeRoutes) {
  const result = await request('https://www.kanapet.com' + from);
  assert.equal(result.status, 301, from);
  assert.equal(result.headers.get('location'), 'https://www.kanapet.com' + to, from);
}
for (const page of ['/', '/ja/', '/es/', '/it/', '/zh/', '/zh/insights/', '/zh/insights/custom-pet-product-development-process/']) {
  const req = new Request('https://www.kanapet.com' + page, {headers: {'Accept-Language': 'zh-CN,zh;q=0.9'}});
  const result = await worker.fetch(req, insightsEnv);
  assert.equal(result.status, 200);
  assert.equal(insightsAssets.at(-1), page + 'index.html');
}


response = await request('http://www.kanapet.com/api/inquiry', {
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: '{}'
});
assert.equal(response.status, 400);
assert.deepEqual(await response.json(), { ok: false, error: 'HTTPS required' });

response = await request('https://kanapet.com/api/inquiry', {
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: '{}'
});
assert.equal(response.status, 308);
assert.equal(response.headers.get('location'), 'https://www.kanapet.com/api/inquiry');

response = await request('https://preview.example.workers.dev/contact.html');
assert.equal(response.status, 200);
assert.equal(await response.text(), 'asset');

response = await request('https://www.kanapet.com/product/bird-parrot-nest-old.html?from=legacy');
assert.equal(response.status, 301);
assert.equal(response.headers.get('location'), 'https://www.kanapet.com/product/bird-no-mess-parrot-feeder.html?from=legacy');

response = await request('https://www.kanapet.com/product.html?slug=bird-parrot-nest-old');
assert.equal(response.status, 301);
assert.equal(response.headers.get('location'), 'https://www.kanapet.com/product/bird-no-mess-parrot-feeder.html');

response = await request('https://www.kanapet.com/product/hamster-bite-guard.html?from=legacy');
assert.equal(response.status, 301);
assert.equal(response.headers.get('location'), 'https://www.kanapet.com/product/hamster-tube-anti-chew-ring.html?from=legacy');

response = await request('https://www.kanapet.com/product.html?slug=hamster-bite-guard');
assert.equal(response.status, 301);
assert.equal(response.headers.get('location'), 'https://www.kanapet.com/product/hamster-tube-anti-chew-ring.html');

response = await request('https://www.kanapet.com/api/inquiry');
assert.equal(response.status, 405);
assert.equal(response.headers.get('cache-control'), 'no-store');

const validInquiry = {
  name: 'Test Buyer',
  company: 'Test Company',
  email: 'buyer@example.com',
  country: 'US',
  product: 'Test Product',
  message: 'Please send specifications.'
};
const inquiryEnv = {
  ...env,
  FEISHU_WEBHOOK_URL: 'https://open.feishu.cn/open-apis/bot/v2/hook/test-only'
};
const originalFetch = globalThis.fetch;

globalThis.fetch = async () => Response.json({ code: 0 });
response = await worker.fetch(new Request('https://www.kanapet.com/api/inquiry', {
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(validInquiry)
}), inquiryEnv);
assert.equal(response.status, 200);
const accepted = await response.json();
assert.equal(accepted.ok, true);
assert.match(accepted.requestId, /^[0-9a-f-]{36}$/);
assert.equal(response.headers.get('x-request-id'), accepted.requestId);

const originalSetTimeout = globalThis.setTimeout;
const originalClearTimeout = globalThis.clearTimeout;
globalThis.setTimeout = (callback) => {
  queueMicrotask(callback);
  return 1;
};
globalThis.clearTimeout = () => {};
globalThis.fetch = (_url, options) => new Promise((resolve, reject) => {
  options.signal.addEventListener('abort', () => reject(new DOMException('Aborted', 'AbortError')));
});
response = await worker.fetch(new Request('https://www.kanapet.com/api/inquiry', {
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(validInquiry)
}), inquiryEnv);
assert.equal(response.status, 504);
const timedOut = await response.json();
assert.equal(timedOut.error, 'Delivery status unknown');
assert.match(timedOut.requestId, /^[0-9a-f-]{36}$/);

for (const inquiryType of ['Wholesale', 'Private Label', 'OEM/ODM', 'Other']) {
  let delivered;
  globalThis.fetch = async (_url, options) => { delivered = JSON.parse(options.body); return Response.json({ code: 0 }); };
  const result = await worker.fetch(new Request('https://www.kanapet.com/api/inquiry', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'CF-Connecting-IP': 'test-' + inquiryType },
    body: JSON.stringify({ ...validInquiry, inquiryType })
  }), inquiryEnv);
  assert.equal(result.status, 200);
  assert.ok(delivered.card.elements[0].text.content.includes('**询盘类型：** ' + inquiryType));
}

globalThis.fetch = originalFetch;
globalThis.setTimeout = originalSetTimeout;
globalThis.clearTimeout = originalClearTimeout;

console.log('Worker routing tests passed');

// The unqualified legacy endpoint has no product to display.
for (const suffix of ['', '?from=legacy']) {
  const result = await request('https://www.kanapet.com/product.html' + suffix);
  assert.equal(result.status, 301);
  assert.equal(result.headers.get('location'), 'https://www.kanapet.com/products.html');
}
