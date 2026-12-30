// A normal page link decides the language. There is no browser-language redirect
// or persistent language cookie. Every unprefixed URL remains English.
(() => {
  'use strict';
  const $ = (sel, root = document) => root.querySelector(sel);
  const all = (sel, root = document) => Array.from(root.querySelectorAll(sel));
  const locale = window.KP_LOCALE;
  const t = key => locale?.words?.[key] || key;
  const initial = new URL(location.href);
  const current = initial.pathname.replace(/^\/(?:zh|ja|es|it)(?=\/)/, '').replace(/\/index\.html$/, '/');
  const links = all('.language-switch a[data-language]');
  const picker = $('.language-menu');
  const burger = $('.hamburger');
  const menu = $('.nav-links');
  const detail = $('#product-detail');
  const form = $('#inquiry-form');
  const filterKeys = ['cat','group','sub','type','color','sort','panel'];
  const prefix = locale?.root || '';
  const incoming = initial.searchParams;

  if (current === '/product.html') {
    const slug = (incoming.get('slug') || '').toLowerCase();
    const aliases = {'bird-parrot-nest-old':'bird-no-mess-parrot-feeder', 'hamster-bite-guard':'hamster-tube-anti-chew-ring'};
    const target = window.KANAPET_PRODUCTS?.find(p => p.slug === (aliases[slug] || slug));
    location.replace(prefix + (target ? '/product/' + target.slug + '.html' : '/products.html'));
    return;
  }

  menu.id = 'main-links';
  burger.setAttribute('aria-controls', menu.id);
  const menuState = () => burger.setAttribute('aria-expanded', String(menu.classList.contains('open')));
  const closeMenu = () => { menu.classList.remove('open'); menuState(); };
  menuState();
  burger.addEventListener('click', () => { picker.open = false; menuState(); });
  picker.addEventListener('toggle', () => { if (picker.open) closeMenu(); });
  document.addEventListener('click', event => {
    if (picker.open && !picker.contains(event.target)) picker.open = false;
  });
  picker.addEventListener('focusout', event => {
    if (event.relatedTarget && !picker.contains(event.relatedTarget)) picker.open = false;
  });
  picker.addEventListener('keydown', event => {
    if (event.key === 'Escape') {
      event.preventDefault();
      picker.open = false;
      $('summary', picker).focus();
    }
    if (['ArrowUp','ArrowDown'].includes(event.key)) {
      event.preventDefault();
      picker.open = true;
      const items = all('a', picker);
      const index = items.indexOf(document.activeElement);
      const next = event.key === 'ArrowUp' ? (index < 0 ? items.length - 1 : index - 1) : index + 1;
      items[(next + items.length) % items.length].focus();
    }
  });
  addEventListener('pagehide', () => { picker.open = false; });
  $('.nav-inner .logo').setAttribute('aria-label', 'KANAPET · ' + t('Home'));
  $('.nav-links a.active')?.setAttribute('aria-current', 'page');
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && menu.classList.contains('open')) { closeMenu(); burger.focus(); }
  });
  document.addEventListener('click', event => { if (!event.target.closest('.nav-inner')) closeMenu(); });
  matchMedia('(max-width: 979px)').addEventListener('change', closeMenu);

  function syncLinks() {
    for (const a of links) {
      const url = new URL(a.href);
      url.search = location.search;
      url.hash = location.hash;
      a.href = url.href;
    }
    document.dispatchEvent(new Event('kanapet:location'));
  }
  function update(values, hash) {
    const url = new URL(location.href);
    for (const [key, value] of Object.entries(values)) {
      if (value) url.searchParams.set(key, value);
      else url.searchParams.delete(key);
    }
    if (hash !== undefined) url.hash = hash;
    if (url.href !== location.href) history.replaceState(history.state, '', url);
    syncLinks();
  }
  syncLinks();
  addEventListener('hashchange', syncLinks);
  addEventListener('pageshow', syncLinks);
  const articleSlug = button => button.dataset.filter.toLowerCase().replace(/[^a-z0-9]+/g,'-').replace(/^-|-$/g,'');
  for (const button of all('.ins-filters button')) {
    button.addEventListener('click', () => update({}, button.dataset.filter === 'All' ? '' : articleSlug(button)));
  }
  for (const button of all('.bird-supply-filters button')) {
    button.addEventListener('click', () => update({section:button.dataset.filter === 'all' ? '' : button.dataset.filter}));
    if (incoming.get('section') === button.dataset.filter) button.click();
  }

  function catalogParams(source) {
    const pairs = new URLSearchParams();
    for (const key of filterKeys) if (source.get(key)) pairs.set(key, source.get(key).slice(0,64));
    return pairs.toString();
  }
  if (current === '/products.html') {
    const section = $('.catalog-category-section');
    if (section) section.id = 'collections';
    document.addEventListener('kanapet:catalog', () => {
      const from = catalogParams(new URL(location.href).searchParams);
      for (const a of all('#all-products a[href*="/product/"]')) {
        const url = new URL(a.href);
        if (from) url.searchParams.set('from', from);
        else url.searchParams.delete('from');
        a.href = url.href;
      }
      all('.catalog-sidebar-suboption,.color-filter-btn').forEach(button => {
        button.setAttribute('aria-pressed', String(button.classList.contains('active')));
      });
      syncLinks();
    });
  }

  // Keep the nearest visible item in view even when paragraph lengths change.
  const blocks = () => all('body>section,body>footer,.buyer-faq details,main>div,.ins-detail h2,.ins-detail p,.ins-card,.ins-product,.product-card,.product-detail-info>*,.catalog-filters,.catalog-list-heading,.faq-item,.form-group,.bird-supply-group h2,article>h3');
  function locationOnPage() {
    if (scrollY < 30) return null;
    let best = null;
    blocks().forEach((node, index) => {
      const box = node.getBoundingClientRect();
      if (!box.height || box.bottom < 80 || box.top > innerHeight) return;
      const score = Math.abs(box.top - 88);
      if (!best || score < best.score) best = {index, score, top:Math.round(box.top)};
    });
    return best;
  }
  // This same-tab transfer is consumed once. Never put draft contact fields in a
  // link, an analytics event, a request, or persistent localStorage.
  const pendingKey = 'kp-switch-once';
  let restore;
  try {
    const pending = JSON.parse(sessionStorage.getItem(pendingKey) || 'null');
    sessionStorage.removeItem(pendingKey);
    if (pending && pending.page === initial.href && Date.now() - pending.time < 30000) restore = pending;
  } catch {}
  for (const link of links) link.addEventListener('click', e => {
    if (link.hasAttribute('aria-current')) { e.preventDefault(); picker.open = false; $('summary', picker).focus(); return; }
    syncLinks();
    if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || e.button) return;
    const pending = {page:link.href, time:Date.now(), position:locationOnPage()};
    const sections = all('details:not(.language-menu)');
    if (sections.length) pending.open = sections.map(n => n.open);
    if (form && form.elements.namedItem('name')) {
      pending.fields = {};
      for (const key of ['name','company','email','country','product','message']) {
        const field = form.elements.namedItem(key);
        if (!field) continue;
        // Translate untouched catalog choices again, but preserve an edit or an explicit clear.
        if (key === 'product' ? field.value === field.defaultValue : !field.value) continue;
        pending.fields[key] = field.value;
      }
    }
    try { sessionStorage.setItem(pendingKey, JSON.stringify(pending)); } catch {}
  });
  function resume() {
    if (Array.isArray(restore?.open)) {
      all('details:not(.language-menu)').forEach((n, i) => {
        if (typeof restore.open[i] === 'boolean') n.open = restore.open[i];
      });
    }
    if (form && restore?.fields) {
      for (const key of ['name','company','email','country','product','message']) {
        const field = form.elements.namedItem(key);
        if (field && typeof restore.fields[key] === 'string') field.value = restore.fields[key];
      }
      delete restore.fields;
    }
    if (restore?.position) {
      const {index,top} = restore.position;
      const node = blocks()[index];
      if (node?.getClientRects().length) {
        window.scrollBy({top:node.getBoundingClientRect().top - top, behavior:'instant'});
      }
      restore = undefined;
    }
  }
  if (current.startsWith('/insights/')) addEventListener('load', resume, {once:true});
  else document.addEventListener('kanapet:ready', () => requestAnimationFrame(resume), {once:true});

  if (!detail) return;
  const breadcrumb = all('#breadcrumb a')[1];
  if (breadcrumb && incoming.has('from')) {
    const url = new URL(breadcrumb.href);
    url.search = catalogParams(new URLSearchParams(incoming.get('from')));
    url.hash = 'collections';
    breadcrumb.href = url.href;
  }
  const main = $('#product-main-image');
  const box = $('#lightbox');
  const large = $('#lightbox-img');
  if (!main || !box || !large) return;
  const thumbnails = () => all('button.product-thumb', detail);
  const images = () => thumbnails().filter(b => b.dataset.type === 'image');
  let restored = false;
  function reflect() {
    if (!restored) return;
    const key = detail.dataset.variantKey;
    const photo = +detail.dataset.photo;
    const missing = !!detail.dataset.selection && !key;
    const data = {variant:key, photo:photo > 1 ? String(photo) : ''};
    const selection = JSON.parse(detail.dataset.selection || '{}');
    for (const k of ['material','color','configuration']) data[k] = missing ? selection[k] : '';
    update(data);
    main.setAttribute('aria-label', t('Enlarge') + ' · ' + main.alt);
    if (box.classList.contains('active')) caption();
  }
  const captionNode = document.createElement('div');
  captionNode.id = 'photo-caption';
  captionNode.setAttribute('aria-live','polite');
  box.appendChild(captionNode);
  function caption() {
    large.src = main.src;
    large.alt = main.alt;
    const list = images();
    const at = list.findIndex(n => n.classList.contains('active'));
    captionNode.textContent = (list.length > 1 && at >= 0 ? `${at + 1} / ${list.length}　` : '') + main.alt;
  }
  const step = direction => {
    const list = images();
    if (list.length < 2) return;
    const at = list.findIndex(n => n.classList.contains('active'));
    list[(at+direction+list.length)%list.length].click();
  };
  function setupGallery() {
    if (restored || !detail.dataset.mediaReady) return;
    const product = window.KANAPET_PRODUCTS?.find(p => current === '/product/' + p.slug + '.html');
    const chosen = product?.image_variants?.find(v => v.id === incoming.get('variant') && !v.gallery_only);
    const selection = {};
    for (const key of ['material','color','configuration']) {
      let value = chosen?.[key] || incoming.get(key);
      if (key === 'material' && value === '304') value = '304 Stainless Steel';
      if (value && (chosen || all('[data-variant-dimension]',detail).some(n =>
          n.dataset.variantDimension === key && n.dataset.variantValue === value))) selection[key] = value;
    }
    if (product && (chosen || Object.keys(selection).length)) selectProductImageVariant(product.id, selection);
    const photo = Number(incoming.get('photo'));
    const target = Number.isInteger(photo) ? thumbnails()[photo - 1] : undefined;
    if (target && !target.classList.contains('active') && (!detail.dataset.selection || detail.dataset.variantKey)) target.click();
    restored = true;
    if (images().length > 1) {
      for (const move of [-1,1]) {
        const b = document.createElement('button');
        b.type = 'button';
        b.dataset.move = String(move);
        b.textContent = move > 0 ? '›' : '‹';
        b.setAttribute('aria-label', kpText(move > 0 ? 'Next image' : 'Previous image'));
        b.addEventListener('click', () => step(move));
        box.appendChild(b);
      }
    }
    reflect();
  }
  let dataReady = false;
  document.addEventListener('kanapet:ready', () => { dataReady = true; setupGallery(); });
  document.addEventListener('kanapet:media', () => { if (dataReady) setupGallery(); });
  detail.addEventListener('kanapet:photo', () => queueMicrotask(reflect));
  detail.addEventListener('kanapet:variant-image', () => queueMicrotask(reflect));
  main.setAttribute('aria-haspopup','dialog');
  box.addEventListener('kanapet:zoom', () => { caption(); $('.lightbox-close',box).focus(); });
  box.addEventListener('kanapet:unzoom', () => main.focus({preventScroll:true}));
  box.addEventListener('keydown', event => {
    if (event.key === 'ArrowLeft' || event.key === 'ArrowRight') {
      event.preventDefault();
      step(event.key === 'ArrowLeft' ? -1 : 1);
    }
    if (event.key === 'Tab') {
      const buttons = all('button',box);
      const i = buttons.indexOf(document.activeElement) + (event.shiftKey ? -1 : 1);
      event.preventDefault();
      buttons[(i+buttons.length)%buttons.length].focus();
    }
  });
  for (const img of [main,large]) {
    let start;
    img.addEventListener('touchstart', e => { start = e.touches.length === 1 ? e.touches[0] : null; },{passive:true});
    img.addEventListener('touchend', e => {
      if (!start || e.touches.length) return;
      const dx = e.changedTouches[0].clientX - start.clientX;
      const dy = e.changedTouches[0].clientY - start.clientY;
      if (Math.abs(dx) > 45 && Math.abs(dx) > Math.abs(dy)*1.4) step(dx < 0 ? 1 : -1);
      start = null;
    },{passive:true});
  }
})();
