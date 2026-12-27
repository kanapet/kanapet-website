import { handleEvent, recordEvent } from './analytics.js';
import { handleMedia, authenticate } from './media.js';
import { adminAssets } from './admin-assets.js';
import { applySiteMedia } from './site-media.js';
// Cloudflare Worker for kanapet-website.
//
// Three jobs:
//   1. Serve the static site from public/ (via the ASSETS binding).
//   2. Content negotiation: if the browser sends `Accept: image/webp` and a
//      WebP twin of the requested JPEG/PNG exists, serve that instead.
//      Same URL, no HTML/data changes, automatic fallback for old clients.
//   3. Proxy inquiry form submissions to the Feishu bot webhook so the
//      webhook URL and signing secret NEVER ship to browsers.
//      (main.js used to embed both in client-side JS — anyone could forge
//      inquiries; see the P0 in the 2026-09-20 site audit.)
//
// Required secrets (set with `wrangler secret put` or the dashboard,
// NEVER in this repo — it is public):
//   FEISHU_WEBHOOK_URL  e.g. https://open.feishu.cn/open-apis/bot/v2/hook/xxxx
//   FEISHU_SECRET       only if the bot has "签名校验" enabled; optional.

const LIMITS = {
  name: 80,
  company: 120,
  email: 120,
  country: 80,
  product: 160,
  message: 2000
};

const MAX_BODY_BYTES = 8 * 1024; // a legit inquiry is well under this

function jsonResp(obj, status = 200, extraHeaders = {}) {
  return new Response(JSON.stringify(obj), {
    status,
    headers: {
      'Content-Type': 'application/json; charset=utf-8',
      'Cache-Control': 'no-store',
      ...extraHeaders
    }
  });
}

function clean(value, max) {
  if (typeof value !== 'string') return '';
  // strip control chars, collapse excessive whitespace, cap length
  return value.replace(/[\u0000-\u0008\u000B\u000C\u000E-\u001F]/g, '')
    .replace(/\s+/g, ' ')
    .trim()
    .slice(0, max);
}

async function feishuSign(timestamp, secret) {
  // Feishu custom-bot signature: HMAC-SHA256 over the empty string,
  // keyed with `${timestamp}\n${secret}`, then base64.
  const enc = new TextEncoder();
  const key = await crypto.subtle.importKey(
    'raw',
    enc.encode(timestamp + '\n' + secret),
    { name: 'HMAC', hash: 'SHA-256' },
    false,
    ['sign']
  );
  const sig = await crypto.subtle.sign('HMAC', key, new Uint8Array(0));
  let bin = '';
  for (const b of new Uint8Array(sig)) bin += String.fromCharCode(b);
  return btoa(bin);
}

// Best-effort flood control. Uses per-isolate memory, so it is not a hard
// guarantee across Cloudflare's edge fleet — enough to stop naive spam.
const hits = new Map();
function tooManyRequests(ip) {
  const now = Date.now();
  const windowMs = 60_000;
  const recent = (hits.get(ip) || []).filter(t => now - t < windowMs);
  recent.push(now);
  hits.set(ip, recent);
  if (hits.size > 5000) hits.clear();
  return recent.length > 5;
}

function shanghaiTime() {
  return new Date().toLocaleString('en-US', { timeZone: 'Asia/Shanghai' });
}

function escapeLarkMd(s) {
  return s.replace(/([\\`*_{}[\]()#+!~])/g, '\\$1');
}

async function handleInquiry(request, env) {
  const requestId = crypto.randomUUID();
  if (request.method !== 'POST') {
    return jsonResp({ ok: false, error: 'Method not allowed' }, 405);
  }

  const ip = request.headers.get('CF-Connecting-IP') || 'unknown';
  if (tooManyRequests(ip)) {
    return jsonResp({ ok: false, error: 'Too many requests' }, 429);
  }

  const contentType = request.headers.get('Content-Type') || '';
  if (!contentType.includes('application/json')) {
    return jsonResp({ ok: false, error: 'Unsupported content type' }, 415);
  }

  const raw = await request.text();
  if (raw.length > MAX_BODY_BYTES) {
    return jsonResp({ ok: false, error: 'Payload too large' }, 413);
  }

  let body;
  try {
    body = JSON.parse(raw);
  } catch {
    return jsonResp({ ok: false, error: 'Invalid JSON' }, 400);
  }

  const data = {
    name: clean(body.name, LIMITS.name),
    company: clean(body.company, LIMITS.company),
    email: clean(body.email, LIMITS.email),
    country: clean(body.country, LIMITS.country),
    inquiryType: ['Wholesale', 'Private Label', 'OEM/ODM', 'Other'].includes(body.inquiryType) ? body.inquiryType : '',
    product: clean(body.product, LIMITS.product),
    message: clean(body.message, LIMITS.message)
  };

  if (!data.name || !data.email || !data.country || !data.message) {
    return jsonResp({ ok: false, error: 'Missing required fields' }, 400);
  }
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(data.email)) {
    return jsonResp({ ok: false, error: 'Invalid email' }, 400);
  }

  const webhook = env.FEISHU_WEBHOOK_URL;
  if (!webhook || !/^https:\/\/open\.feishu\.cn\/open-apis\/bot\/v2\/hook\//.test(webhook)) {
    // Server misconfigured — do not leak details to the caller.
    console.error('FEISHU_WEBHOOK_URL is missing or malformed');
    return jsonResp({ ok: false, error: 'Server configuration error' }, 500);
  }

  const card = {
    msg_type: 'interactive',
    card: {
      header: {
        title: { tag: 'plain_text', content: '🔔 新询盘 — Kanapet独立站' },
        template: 'blue'
      },
      elements: [
        {
          tag: 'div',
          text: {
            tag: 'lark_md',
            content:
              `**👤 姓名：** ${escapeLarkMd(data.name)}\n` +
              `**🏢 公司：** ${escapeLarkMd(data.company || '-')}\n` +
              `**📧 邮箱：** ${escapeLarkMd(data.email)}\n` +
              `**🌍 国家：** ${escapeLarkMd(data.country)}\n` +
              `**询盘类型：** ${escapeLarkMd(data.inquiryType || '-')}\n` +
              `**📦 产品：** ${escapeLarkMd(data.product || '-')}\n` +
              `**💬 留言：** ${escapeLarkMd(data.message)}\n` +
              `**⏰ 时间：** ${shanghaiTime()}`
          }
        }
      ]
    }
  };

  if (env.FEISHU_SECRET) {
    const ts = Math.floor(Date.now() / 1000).toString();
    card.timestamp = ts;
    card.sign = await feishuSign(ts, env.FEISHU_SECRET);
  }

  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 10000);
  try {
    const upstream = await fetch(webhook, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(card),
      signal: controller.signal
    });
    const out = await upstream.json().catch(() => ({}));
    // Feishu v2 webhooks: { code: 0 } — legacy: { StatusCode: 0 }
    const accepted = upstream.ok &&
      (out.code === 0 || out.StatusCode === 0 || out.statusCode === 0);
    if (accepted) {
      if (request.headers.get('DNT') !== '1' && request.headers.get('Sec-GPC') !== '1' && request.headers.get('X-Site-Privacy') !== 'off') {
        recordEvent(env, 'inquiry_accepted', 'contact', request.headers.get('X-Site-Source'));
      }
      return jsonResp({ ok: true, requestId }, 200, { 'X-Request-ID': requestId });
    }
    console.error('Feishu rejected inquiry', { requestId, status: upstream.status, code: out.code ?? out.StatusCode ?? out.statusCode ?? null });
    return jsonResp({ ok: false, error: 'Delivery failed', requestId }, 502, { 'X-Request-ID': requestId });
  } catch (err) {
    const timedOut = err && err.name === 'AbortError';
    console.error('Inquiry upstream error', { requestId, type: timedOut ? 'timeout' : 'fetch_error' });
    return jsonResp(
      { ok: false, error: timedOut ? 'Delivery status unknown' : 'Delivery failed', requestId },
      timedOut ? 504 : 502,
      { 'X-Request-ID': requestId }
    );
  } finally {
    clearTimeout(timeout);
  }
}

// ---------------------------------------------------------------------------
// Image content negotiation
// ---------------------------------------------------------------------------
// public/images/** now ships a .webp twin next to every .jpg/.png (generated
// 2026-09-20; total image payload 62.6 MB -> 19.1 MB at q80, visually
// indistinguishable). Rather than rewriting every reference in
// data/products.json + js/data.js (two sources that must stay in sync), we
// keep the URLs as they are and swap the file at the edge:
//
//   GET /images/products/foo.jpg  +  Accept: image/webp
//     -> serve /images/products/foo.webp
//     -> otherwise (old client, missing twin) serve the original
//
// `Vary: Accept` is mandatory: without it a shared cache could hand a WebP
// to a client that cannot decode it.

const NEGOTIABLE = /\.(jpe?g|png)$/i;

function webpPath(pathname) {
  return pathname.replace(NEGOTIABLE, '.webp');
}

async function serveAsset(request, env) {
  const url = new URL(request.url);

  // html_handling is "none" so that ".html" URLs are never rewritten. The
  // trade-off: the asset layer also stops resolving directories to
  // index.html, so do that ourselves ("/" -> "/index.html").
  if (url.pathname.endsWith('/')) {
    const indexUrl = new URL(request.url);
    indexUrl.pathname = url.pathname + 'index.html';
    const indexRes = await env.ASSETS.fetch(new Request(indexUrl.toString(), request));
    if (indexRes.ok) return indexRes;
  }

  // Extension-less URLs keep working. The asset layer used to run with the
  // default html_handling, which 301'd /products.html -> /products; search
  // engines may already have the bare form indexed. With html_handling:"none"
  // that form would 404, so resolve it explicitly.
  if (!url.pathname.endsWith('/') && !/\.[A-Za-z0-9]{1,8}$/.test(url.pathname)) {
    const htmlUrl = new URL(request.url);
    htmlUrl.pathname = url.pathname + '.html';
    const htmlRes = await env.ASSETS.fetch(new Request(htmlUrl.toString(), request));
    if (htmlRes.ok) return htmlRes;
  }

  const accept = request.headers.get('Accept') || '';

  const canNegotiate =
    request.method === 'GET' &&
    NEGOTIABLE.test(url.pathname) &&
    accept.includes('image/webp');

  if (!canNegotiate) {
    return env.ASSETS.fetch(request);
  }

  const twin = new URL(request.url);
  twin.pathname = webpPath(url.pathname);

  const res = await env.ASSETS.fetch(new Request(twin.toString(), request));
  if (!res.ok || !res.body) {
    // No twin (or a 304 with no body) — fall back to the original untouched.
    return env.ASSETS.fetch(request);
  }

  const headers = new Headers(res.headers);
  headers.set('Content-Type', 'image/webp');
  headers.set('Vary', 'Accept');
  headers.set('X-Content-Type-Options', 'nosniff');
  return new Response(res.body, { status: res.status, statusText: res.statusText, headers });
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const productionHost = url.hostname === 'kanapet.com' || url.hostname === 'www.kanapet.com';
    const locale = url.pathname.match(/^\/(?:zh|ja|es|it)(?=\/|$)/)?.[0] || '';
    // All five catalogs have their own canonical destinations for historical links.
    const languageRoot = locale;
    const pagePath = url.pathname.slice(languageRoot.length);
    // Insights uses directory URLs while existing pages keep .html URLs.
    if (['GET', 'HEAD'].includes(request.method) && (/^\/insights(?:\/|$)/.test(url.pathname.slice(locale.length)) || (locale && ['', '/index.html'].includes(url.pathname.slice(locale.length))))) {
      let canonicalPath = url.pathname.replace(/\/index\.html$/, '/');
      if (!canonicalPath.endsWith('/') && !canonicalPath.split('/').pop().includes('.')) canonicalPath += '/';
      if (canonicalPath !== url.pathname) {
        url.pathname = canonicalPath;
        if (productionHost) { url.protocol = 'https:'; url.hostname = 'www.kanapet.com'; }
        return Response.redirect(url.href, 301);
      }
    }
    let scheme = url.protocol.replace(':', '');
    try {
      scheme = JSON.parse(request.headers.get('CF-Visitor') || '{}').scheme || scheme;
    } catch {}

    // Canonicalize only production hosts. Preview/local URLs remain isolated.
    // Reject insecure API writes rather than redirecting with a status that
    // can change POST to GET and discard the inquiry body.
    if (productionHost && scheme === 'http') {
      if (url.pathname === '/api/inquiry' && request.method !== 'GET' && request.method !== 'HEAD') {
        return jsonResp({ ok: false, error: 'HTTPS required' }, 400);
      }
      url.protocol = 'https:';
      url.hostname = 'www.kanapet.com';
      return Response.redirect(url.href, 301);
    }
    if (url.hostname === 'kanapet.com') {
      url.hostname = 'www.kanapet.com';
      const status = request.method === 'GET' || request.method === 'HEAD' ? 301 : 308;
      return Response.redirect(url.href, status);
    }

    if (pagePath === '/product/bird-parrot-nest-old.html' ||
        pagePath === '/product/bird-parrot-nest-old') {
      url.pathname = languageRoot + '/product/bird-no-mess-parrot-feeder.html';
      return Response.redirect(url.href, 301);
    }

    if (pagePath === '/product/hamster-bite-guard.html' ||
        pagePath === '/product/hamster-bite-guard') {
      url.pathname = languageRoot + '/product/hamster-tube-anti-chew-ring.html';
      return Response.redirect(url.href, 301);
    }

    if (url.pathname.startsWith('/api/admin/') || url.pathname.startsWith('/api/media/') || url.pathname.startsWith('/media-assets/')) {
      return handleMedia(request, env);
    }
    if (url.pathname === '/admin' || url.pathname.startsWith('/admin/')) {
      try { await authenticate(request, env); }
      catch (error) { return jsonResp({ error: error.message }, error.status || 503); }
      const key = url.pathname === '/admin' || url.pathname === '/admin/' ? '/admin/index.html' : url.pathname;
      const asset = adminAssets[key];
      if (!asset) return jsonResp({ error: 'Not found' }, 404);
      return new Response(asset.body, { headers: { 'Content-Type': asset.type, 'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff', 'Content-Security-Policy': "default-src 'self'; img-src 'self' blob:; media-src 'self' blob:; style-src 'self'; script-src 'self'; frame-ancestors 'none'" } });
    }
    if (url.pathname === '/api/events') return handleEvent(request, env);
    if (url.pathname === '/api/inquiry') {
      return handleInquiry(request, env);
    }

    // Legacy product URLs (product.html?slug=X) -> canonical prerendered page.
    // 301 (not 302) so ranking signals consolidate on the static page, which is
    // the only version AI crawlers that skip JavaScript can actually read.
    if (pagePath === '/product.html') {
      const slug = url.searchParams.get('slug');
      if (slug === null) {
        return Response.redirect(new URL(languageRoot + '/products.html', url.origin).href, 301);
      }
      // Whitelist the slug: this value lands in the redirect target, so never
      // let arbitrary input through (open-redirect / cache-poisoning guard).
      if (slug && /^[A-Za-z0-9][A-Za-z0-9-]{0,80}$/.test(slug)) {
        const legacySlugs = {
          'bird-parrot-nest-old': 'bird-no-mess-parrot-feeder',
          'hamster-bite-guard': 'hamster-tube-anti-chew-ring'
        };
        const lowerSlug = slug.toLowerCase();
        const normalizedSlug = legacySlugs[lowerSlug] || lowerSlug;
        const target = new URL(languageRoot + '/product/' + normalizedSlug + '.html', url.origin);
        return Response.redirect(target.href, 301);
      }
    }

    // Everything else: static assets (404s handled by the assets layer).
    const response = await serveAsset(request, env);
    const headers = new Headers(response.headers);
    const versionedAsset = /\.(?:js|css)$/.test(url.pathname) && /^[a-f0-9]{12}$/.test(url.searchParams.get('v') || '');
    if (versionedAsset) headers.set('Cache-Control', 'public, max-age=31536000, immutable');
    else if (/\.(?:html|json|js|css)$/.test(url.pathname) || url.pathname.endsWith('/')) {
      headers.set('Cache-Control', 'no-cache, must-revalidate');
    }
    return applySiteMedia(new Response(response.body, {status: response.status, statusText: response.statusText, headers}), request, env);
  }
};
