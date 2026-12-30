// Kanapet Website — Main JS
let products = [];
let categories = {};

// Language belongs to the document. Catalog IDs, filter keys, SKUs and
// inquiry field names are invariant, including on a language change.
const kpLocale = globalThis.window?.KP_LOCALE;
const kpWords = kpLocale?.words;
function kpText(text) {
  if (kpWords && Object.prototype.hasOwnProperty.call(kpWords, text)) return kpWords[text];
  if (['es','it'].includes(kpLocale?.lang) && typeof text === 'string' && /^[\d\s×.,*/()~+–\-a-z³]+$/.test(text) && /\b(?:cm|in|kg|mm)\b/.test(text)) {
    return text.replace(/(\d)\.(?=\d)/g, '$1,');
  }
  return text;
}
const kpRoot = kpLocale?.root || '';
const kpCount = count => kpText(count === 1 ? '{n} product' : '{n} products').replace('{n}', count);
const kpPhoto = src => kpRoot && /(?:^|\/)product-photo-pending\.svg$/.test(src)
  ? kpRoot + '/images/product-photo-pending.svg' : absImg(src);
const kpDetail = slug => (kpLocale?.products && !kpLocale.products.includes(slug) ? '' : kpRoot) + '/product/' + slug + '.html';
const KEYBOARD_BUTTON_ATTRS = `role="button" tabindex="0" onkeydown="if(event.key==='Enter'||event.key===' '){event.preventDefault();this.click();}"`;
const KEYBOARD_LINK_ATTRS = `role="link" tabindex="0" onkeydown="if(event.key==='Enter'){event.preventDefault();this.click();}"`;

// Color name to hex mapping
const COLOR_MAP = {
  'White': '#ffffff',
  'Black': '#1a1a1a',
  'Blue': '#4a90d9',
  'Pink': '#f8b4c4',
  'Green': '#7cb342',
  'Light Green': '#9bdcd2',
  'Light Blue': '#79d2e5',
  'Dark Blue': '#2369b5',
  'Yellow': '#ffd54f',
  'Purple': '#9c27b0',
  'Gray': '#9e9e9e',
  'Red': '#e74c3c',
  'Orange': '#F8AC15',
  'Transparent': 'transparent',
  'Semi-Transparent': '#b0bec5',
  'Multi-color': 'multi',
  'White/Blue': '#4a90d9',
  'White/Pink': '#f8b4c4',
};

// Normalize data-layer image paths to site-absolute paths.
// 详情页现位于 /product/<slug>.html 子目录，data 里的相对路径（如 images/...）
// 会被浏览器解析成 /product/images/... 导致 404（表现为切换颜色后图片消失）。
function absImg(src) {
  return src && !/^(?:[a-z]+:)?\//i.test(src) ? '/' + src : src;
}

// 换主图前先恢复显示：图片加载失败的 onerror 会隐藏 <img> 并显示占位盒，
// 若不恢复，之后即使换成正常 URL 也永远停在占位状态，直到刷新页面。
function setMainImage(img, src, alt) {
  img.style.display = '';
  const ph = img.nextElementSibling;
  if (ph && ph.classList.contains('placeholder')) ph.style.display = 'none';
  if (alt) img.alt = alt;
  img.src = src;
}

// Render color swatches HTML
function renderSwatches(colors, size = 'small', activeColor = null, productId = null, palette = {}) {
  if (!colors || colors.length === 0) return '';
  const sizeClass = size === 'large' ? '' : '';
  const swatches = colors.map((c, i) => {
    const colorVal = palette[c] || COLOR_MAP[c] || '#cccccc';
    const isTransparent = c === 'Transparent' || colorVal === 'transparent';
    const isMulti = c === 'Multi-color' || colorVal === 'multi';
    const cls = isTransparent ? 'color-swatch transparent' : (isMulti ? 'color-swatch multi' : 'color-swatch');
    const active = activeColor === c ? 'active' : '';
    const bg = isTransparent || isMulti ? '' : `background-color:${colorVal};`;
    const onclick = productId ? `onclick="switchProductColor('${productId}', '${c}')"` : '';
    return `<span class="${cls} ${active}" style="${bg};cursor:pointer;" title="${escapeProductText(kpText(c))}" aria-label="${escapeProductText(kpText(c))}" data-color="${c}" ${onclick} ${productId ? KEYBOARD_BUTTON_ATTRS : ''}></span>`;
  }).join('');
  const label = colors.length > 1 ? `<span class="color-swatch-label">${kpText('{n} colors').replace('{n}', colors.length)}</span>` : '';
  return `<div class="color-swatches">${swatches}${label}</div>`;
}


// Resolve material and color together; never show another combination as a fallback.
const productImageSelections = new Map();
function resolveProductImageVariant(product, selection) {
  return product.image_variants?.find(variant => !variant.gallery_only &&
    ['material', 'color', 'configuration'].every(key => !selection[key] || variant[key] === selection[key])) || null;
}
function selectProductImageVariant(productId, change) {
  const product = products.find(item => item.id === productId);
  if (!product?.image_variants?.length) return;
  const initial = product.image_variants.find(item => item.id === product.default_image_variant) || product.image_variants[0];
  const current = productImageSelections.get(productId) || Object.fromEntries(
    ['material', 'color', 'configuration'].filter(key => initial[key]).map(key => [key, initial[key]]));
  const selection = {...current, ...change};
  productImageSelections.set(productId, selection);
  const variant = resolveProductImageVariant(product, selection);
  const detail = document.getElementById('product-detail');
  if (!detail) return;
  detail.dataset.variantImage = variant?.image || '';
  detail.dataset.variantSelected = 'true';
  const mainImage = document.getElementById('product-main-image');
  const message = document.getElementById('variant-photo-status');
  const label = ['material', 'color', 'configuration'].map(key => kpText(selection[key])).filter(Boolean).join(' / ');
  detail.dataset.variantLabel = label;
  detail.dataset.variantKey = variant?.id || '';
  detail.dataset.selection = JSON.stringify(selection);
  if (variant && mainImage) {
    mainImage.style.display = '';
    setMainImage(mainImage, kpPhoto(variant.image), kpText(variant.title || product.name));
  }
  if (!variant && mainImage) mainImage.style.display = 'none';
  if (message) message.textContent = variant ? label : [label, kpText('Photo for this option is not available yet. Please enquire.')].filter(Boolean).join(' · ');
  detail.querySelectorAll('[data-variant-dimension]').forEach(button => {
    const active = selection[button.dataset.variantDimension] === button.dataset.variantValue;
    button.classList.toggle('active', active);
    button.setAttribute('aria-pressed', String(active));
  });
  updateQuoteLinks(detail, product);
  detail.dispatchEvent(new CustomEvent('kanapet:variant-image', {detail:{variant, selection, label}}));
}

const escapeProductText = value => String(value).replaceAll('&','&amp;').replaceAll('"','&quot;').replaceAll('<','&lt;').replaceAll('>','&gt;');

function renderProductImageOptions(product) {
  if (!product.image_variants?.length) return '';
  const initial = product.image_variants.find(v => v.id === product.default_image_variant) || product.image_variants[0];
  const groups = [
    ['material','Material',(product.material_options || []).map(v=>v.name)],
    ['color','Color',product.colors || []],
    ['configuration','Configuration',product.configuration_options || []]
  ];
  return '<div id="product-image-options">' + groups.filter(([, , values])=>values.length>1).map(([key,title,values])=>
    `<div class="variant-option-group" role="group" aria-label="${title}"><h3>${title}</h3><div class="variant-options">${values.map(value=>{
      const selected = initial[key]===value;
      const onclick = escapeProductText(`selectProductImageVariant(${JSON.stringify(product.id)}, ${JSON.stringify({[key]:value})})`);
      return `<button type="button" class="variant-option ${selected?'active':''}" data-variant-dimension="${key}" data-variant-value="${escapeProductText(value)}" aria-pressed="${selected}" onclick="${onclick}">${key==='color'?`<span class="variant-color-dot" style="background:${COLOR_MAP[value] || '#fff'}"></span>`:''}${escapeProductText(value)}</button>`;
    }).join('')}</div></div>`).join('') + '<p id="variant-photo-status" role="status" aria-live="polite"></p></div>';
}

// Switch product image by color
function switchProductColor(productId, colorName) {
  const bound = products.find(p => p.id === productId);
  if (bound?.image_variants?.length) { selectProductImageVariant(productId, {color: colorName}); return; }
  const product = products.find(p => p.id === productId);
  if (!product || !product.color_images) return;
  
  const colorImg = product.color_images[colorName];
  if (!colorImg) return;
  
  // Update main image
  const mainImg = document.getElementById('product-main-image');
  if (mainImg) {
    setMainImage(mainImg, absImg(colorImg), `${product.name} - ${colorName}`);
  }
  
  // Update active swatch
  document.querySelectorAll('.product-colors .color-swatch').forEach(sw => {
    sw.classList.remove('active');
    if (sw.dataset.color === colorName) sw.classList.add('active');
  });
  
  // Update thumbnails active state
  document.querySelectorAll('.product-thumb').forEach(t => t.classList.remove('active'));
}

// Switch product image by material/configuration
function switchProductMaterial(productId, materialIndex) {
  const bound = products.find(p => p.id === productId);
  if (bound?.image_variants?.length) {
    const name = bound.material_options?.[materialIndex]?.name;
    if (name) selectProductImageVariant(productId, {material: name});
    return;
  }
  const product = products.find(p => p.id === productId);
  if (!product || !product.material_options) return;
  
  const material = product.material_options[materialIndex];
  if (!material || !material.image) return;
  
  // Update main image
  const mainImg = document.getElementById('product-main-image');
  if (mainImg) {
    setMainImage(mainImg, absImg(material.image), `${product.name} - ${material.name}`);
  }
  
  // Update active material button
  document.querySelectorAll('.material-btn').forEach((btn, i) => {
    btn.classList.remove('active');
    if (i === materialIndex) btn.classList.add('active');
  });
  
  // Update thumbnails active state
  document.querySelectorAll('.product-thumb').forEach(t => t.classList.remove('active'));
}

// Load data (embedded first, fetch fallback)
async function loadData() {
  // Use embedded data if available (works with file:// protocol)
  if (window.KANAPET_PRODUCTS && window.KANAPET_CATEGORIES) {
    products = window.KANAPET_PRODUCTS;
    categories = window.KANAPET_CATEGORIES;
    await applyPublishedCovers();
    return;
  }
  try {
    const [pRes, cRes] = await Promise.all([
      fetch('/data/products.json'),
      fetch('/data/categories.json')
    ]);
    products = await pRes.json();
    categories = await cRes.json();
    await applyPublishedCovers();
  } catch (e) {
    console.error('Data load failed:', e);
    products = [];
    categories = {};
  }
}

async function applyPublishedCovers() {
  if(location.protocol==='file:')return;
  const covers=window.KANAPET_MEDIA_COVERS ?? (await fetch('/api/media/covers',{cache:'no-store'}).then(r=>r.ok?r.json():{}).then(d=>d.covers||{}).catch(()=>({})));
  products=products.map(p=>p.image_source!=='excel'&&covers[p.slug]?.src?{...p,image:covers[p.slug].src,mediaCover:true}:p);
}

// Format size: cm primary + inch conversion
function formatSize(size) {
  if (!size) return '';
  // Normalize non-string sizes: {w,d,h} objects (cm) -> "w*d*h cm", numbers -> string
  let s;
  if (typeof size === 'string') {
    s = size;
  } else if (typeof size === 'object') {
    const dims = ['w', 'd', 'h'].map(k => size[k]).filter(v => v !== undefined && v !== null && v !== '');
    if (dims.length) {
      s = dims.join('*');
    } else {
      const kv = Object.entries(size).filter(([, v]) => v !== undefined && v !== null && v !== '');
      if (!kv.length) return '';
      s = kv.map(([k, v]) => `${k}: ${v}`).join(', ');
    }
  } else {
    s = String(size);
  }

  // 替换分隔符 * 和 x 为 ×
  s = s.replace(/\*/g, ' × ').replace(/(\d)x(\d)/gi, '$1 × $2');
  
  // 中文括号转英文
  s = s.replace(/（/g, '(').replace(/）/g, ')');
  
  // 如果是 W×D×H 纯数字格式，添加单位和inch换算
  if (/\bcm\s*\([^)]*\bin\)/i.test(s)) return s;

  const dimMatch = s.match(/^([\d.]+)\s*×\s*([\d.]+)\s*×\s*([\d.]+)/);
  if (dimMatch) {
    const w = parseFloat(dimMatch[1]);
    const d = parseFloat(dimMatch[2]);
    const h = parseFloat(dimMatch[3]);
    const rest = s.substring(dimMatch[0].length).trim();
    const inchW = (w / 2.54).toFixed(1);
    const inchD = (d / 2.54).toFixed(1);
    const inchH = (h / 2.54).toFixed(1);
    return `${w} × ${d} × ${h} cm (${inchW} × ${inchD} × ${inchH} in)${rest ? ' ' + rest : ''}`;
  }
  
  // 直径格式 Φ17 或 Φ5.5-6
  const phiMatch = s.match(/^[Φφ]\s*([\d.]+)(?:-([\d.]+))?/);
  if (phiMatch) {
    const d1 = parseFloat(phiMatch[1]);
    const d2 = phiMatch[2] ? parseFloat(phiMatch[2]) : null;
    const inch1 = (d1 / 2.54).toFixed(1);
    if (d2) {
      const inch2 = (d2 / 2.54).toFixed(1);
      return `Φ${d1}-${d2} cm (Φ${inch1}-${inch2} in)`;
    }
    return `Φ${d1} cm (Φ${inch1} in)`;
  }
  
  // 单数字尺寸（如19.3）
  const singleMatch = s.match(/^([\d.]+)$/);
  if (singleMatch) {
    const v = parseFloat(singleMatch[1]);
    return `${v} cm (${(v / 2.54).toFixed(1)} in)`;
  }
  
  // 其他格式：如果没有cm单位，加上cm
  if (!/cm|inch|in\b/i.test(s)) {
    s = s + ' cm';
  }
  
  return s;
}

// MOQ values may already include a unit or condition. Append "pcs" only to
// bare numeric values so output never becomes "sets per color pcs".
function formatMoq(moq) {
  if (moq === undefined || moq === null || moq === '') return '';
  const value = String(moq).trim();
  return /^\d+(?:\.\d+)?$/.test(value) ? `${value} pcs` : value;
}

// Display groups can span multiple product categories. Preserve legacy filter URLs.
const BIRD_STAND_IDS = new Set(['bird-400-frame', 'bird-470-frame', 'bird-490-climbing-rack']);
const HAMSTER_EXERCISE_PATTERN = /Running Wheel|Exercise Wheel|Exercise Disc|Running Ball/;
const CATALOG_GROUPS = [
  { id: 'all', label: 'All Products', matches: () => true },
  {
    id: 'bird', label: 'Bird Cages & Habitats',
    matches: p => p.category.startsWith('bird-') || p.category === 'smart-pet-products',
    subcategories: [
      { id: 'cages', label: 'Cages', matches: p => p.category === 'bird-cages' && !BIRD_STAND_IDS.has(p.id) },
      { id: 'stands', label: 'Cage Stands', matches: p => BIRD_STAND_IDS.has(p.id) },
      { id: 'smart-products', label: 'Smart Bird Products', matches: p => p.category === 'smart-pet-products' },
      { id: 'accessories', label: 'Accessories', matches: p => p.category === 'bird-accessories', subcategories: [
        { id: 'feeding', label: 'Feeders & Water Bottles', matches: p => ['bird-feeder-cup-no1','bird-feeder-cup-no3-white','bird-feeder-cup-no3-transparent-hook','bird-feeder-cup-no4','bird-feeder-cup-no10','bird-feeding-cup-spring-door','bird-feeder-cup-anti-spill','bird-no-mess-parrot-feeder','bird-130ml-kettle','bird-200ml-kettle','travel-feeding-set'].includes(p.id) },
        { id: 'seed-blowers', label: 'Seed Blowers', matches: p => p.id === 'bird-seed-huller' },
        { id: 'breeding', label: 'Nests & Breeding Boxes', matches: p => ['bird-parrot-nest','bird-parrot-nest-small','bird-parrot-nest-large','bird-breeding-box'].includes(p.id) },
        { id: 'enrichment', label: 'Toys & Perches', matches: p => ['bird-windmill-toy','bird-perch-stick'].includes(p.id) },
      ] },
      { id: 'baths', label: 'Bird Baths', matches: p => p.category === 'bird-baths' },
      { id: 'travel', label: 'Travel Carriers', matches: p => p.category === 'bird-travel' },
    ],
  },
  {
    id: 'hamster', label: 'Hamster Habitats', matches: p => p.category.startsWith('hamster-'),
    subcategories: [
      { id: 'cages', label: 'Cages & Enclosures', matches: p => p.category === 'hamster-cages' },
      { id: 'habitat', label: 'Habitat Accessories', matches: p => p.category === 'hamster-accessories' && !HAMSTER_EXERCISE_PATTERN.test(p.name) },
      { id: 'exercise', label: 'Exercise & Play', matches: p => p.category === 'hamster-accessories' && HAMSTER_EXERCISE_PATTERN.test(p.name) },
    ],
  },
  { id: 'rabbits-guinea-pigs', label: 'Rabbit & Small Pet Supplies', matches: p => ['rabbit-650-cage', 'guinea-pig-650-cage', 'hay-rack'].includes(p.id) },
  { id: 'cat', label: 'Cat Care Products', matches: p => p.id === 'cat-litter-box-75' || p.id === 'cat-feeder-automatic' },
  { id: 'reptile', label: 'Reptile Habitats', matches: p => ['turtle-tank', 'hamster-70-reptile-fine-mesh'].includes(p.id) },
];

const LEGACY_CATEGORY_TO_CATALOG = {
  'bird-cages': { group: 'bird' },
  'bird-accessories': { group: 'bird', subcategory: 'accessories' },
  'bird-baths': { group: 'bird', subcategory: 'baths' },
  'bird-travel': { group: 'bird', subcategory: 'travel' },
  'smart-pet-products': { group: 'bird', subcategory: 'smart-products' },
  'hamster-cages': { group: 'hamster', subcategory: 'cages' },
  'hamster-accessories': { group: 'hamster' },
  'other-small-pets': { group: 'all' },
};
const LEGACY_PRESERVED_CATEGORIES = new Set(['bird-cages', 'hamster-accessories', 'other-small-pets']);

function catalogGroup(id) {
  return CATALOG_GROUPS.find(group => group.id === id) || CATALOG_GROUPS[0];
}

function catalogLabel(product) {
  const group = CATALOG_GROUPS.find(item => item.id !== 'all' && item.matches(product));
  if (!group) return categories[product.category]?.name || product.category;
  const subcategory = group.subcategories?.find(item => item.matches(product));
  return subcategory ? `${group.label} · ${subcategory.label}` : group.label;
}

function isCatalogProduct(product) {
  return product.accessory_type !== 'dedicated';
}

function updateCatalogCategoryCounts() {
  document.querySelectorAll('[data-category-count]').forEach(el => {
    const group = catalogGroup(el.dataset.categoryCount);
    const count = products.filter(product => isCatalogProduct(product) && group.matches(product)).length;
    el.textContent = kpCount(count);
  });
}

// Product card HTML
function productCard(p, variantCount = 1, featured = false) {
  const catName = kpText(catalogLabel(p));
  const url = kpDetail(p.slug);
  const fallback = kpRoot && !url.startsWith(kpRoot + '/')
    ? ' data-english="true" hreflang="en" title="' + escapeProductText(kpText('Open in English')) + '"' : '';
  const name = escapeProductText(kpText(p.name));
  const moq = p.moq ? `MOQ: ${formatMoq(p.moq)}` : 'Contact for MOQ';
  return `
    <div class="product-card" data-cat="${p.category}">
      <a href="${url}"${fallback} class="product-img-link">
        <div class="product-img">
          <img src="${kpPhoto(p.image)}" alt="${name}" width="800" height="800" loading="lazy" decoding="async" onerror="this.style.display='none';this.nextElementSibling.style.display='flex'">
          <div class="placeholder" style="display:none;align-items:center;justify-content:center;width:100%;height:100%;font-size:48px;color:var(--primary-light);opacity:0.3;">📦</div>
        </div>
      </a>
      <div class="product-info">
        <a href="${url}"${fallback} class="product-name-link"><h3>${name}</h3></a>
        <div class="product-meta">${kpText(formatSize(p.size))}</div>
        <div class="product-meta">${catName}</div>
        ${featured ? `<div class="product-programs"><span>${kpText('Wholesale')}</span><span>${kpText('Private Label')}</span></div>` : ''}
        ${renderSwatches(p.colors, 'small', null, null, p.color_swatches)}
        <div class="product-moq">${escapeProductText(kpText(moq))}</div>
        <a href="${url}"${fallback} class="btn btn-primary">${kpText('Request Quote')}</a>
      </div>
    </div>
  `;
}

// Transparent enclosure range on homepage
function renderFeatured(containerId, count = 8) {
  const el = document.getElementById(containerId);
  if (!el || !products.length) return;
  const transparentEnclosureIds = [
    'hamster-43-cage',
    'hamster-62-cage',
    'hamster-75-cage',
    'hamster-external-enclosure',
    'bird-650-glass-door',
    'bird-490-transparent-door-single',
    'bird-490-transparent-door-splash',
    'bird-490-double-transparent-door'
  ];
  const enclosures = transparentEnclosureIds
    .map(id => products.find(product => product.id === id))
    .filter(Boolean);
  const sceneImages = {
    'hamster-43-cage': 'images/products/gallery/43-hamster-scene.jpg',
    'hamster-62-cage': 'images/products/gallery/62-hamster-scene.jpg',
    'hamster-75-cage': 'images/products/gallery/75-hamster-scene.jpg'
  };
  el.innerHTML = enclosures
    .slice(0, count)
    .map(product => productCard({ ...product, image: product.mediaCover ? product.image : sceneImages[product.id] || product.image }, 1, true))
    .join('');
}

// Keep the grid, visible count and ItemList in the same filtered and sorted order.
function renderCatalog(list, displayTitle) {
  const grid = document.getElementById('all-products');
  grid.innerHTML = list.length
    ? list.map(p => productCard(p, 0)).join('')
    : `<p class="empty-results">${kpText('No products found.')}</p>`;
  const count = kpCount(list.length);
  displayTitle = kpText(displayTitle);
  const title = document.getElementById('catalog-page-title');
  title.innerHTML = `${escapeProductText(displayTitle)} <span>— <span id="catalog-count">${count}</span></span>`;
  const summary = document.getElementById('catalog-summary');
  if (summary) summary.textContent = `${displayTitle} — ${count}`;

  const schema = document.getElementById('catalog-schema');
  if (schema) {
    const page = JSON.parse(schema.textContent);
    page.mainEntity.numberOfItems = list.length;
    page.mainEntity.itemListElement = list.map((p, i) => ({
      '@type': 'ListItem', position: i + 1, name: kpText(p.name),
      url: new URL(kpDetail(p.slug), page.url).href,
    }));
    schema.textContent = JSON.stringify(page).replaceAll('<', '\\u003c');
  }
}

// Only product.html?slug=… uses this fallback. Canonical pages already contain
// the complete, crawlable comparison. Do not infer relationships from series.
function renderProductComparison(product) {
  const data = document.getElementById('product-comparison-groups');
  if (!data) return '';
  const group = JSON.parse(data.textContent).find(item => item.slugs.includes(product.slug));
  if (!group) return '';
  const start = '<section id="product-comparison" class="product-comparison">';
  const title = escapeProductText(group.title);
  if (group.browse) {
    return start + '<a href="' + escapeProductText(group.browse) + '">' + title + '</a></section>';
  }
  const items = group.slugs.map(slug => products.find(p => p.slug === slug));
  if (items.some(item => !item)) return '';
  const rows = items.map(item => {
    const slug = escapeProductText(item.slug);
    const name = escapeProductText(item.name);
    const model = item.slug === product.slug
      ? name + ' <span class="comparison-current" aria-current="page">Current</span>'
      : '<a href="/product/' + slug + '.html">' + name + '</a>';
    const size = escapeProductText(formatSize(item.size) || 'Ask for size')
      .replace(/ (\([^()]+ in\))$/, ' <span class="comparison-inches">$1</span>');
    const moq = escapeProductText(formatMoq(item.moq) || 'Contact for order-specific MOQ');
    return '<tr data-product="' + slug + '"><th scope="row">' + model + '</th>' +
      '<td data-label="Size">' + size + '</td><td data-label="MOQ">' + moq + '</td></tr>';
  });
  return start + '<h3 id="comparison-title">' + title + '</h3>' +
    (group.note ? '<p>' + escapeProductText(group.note) + '</p>' : '') +
    '<table class="comparison-table" aria-labelledby="comparison-title"><thead><tr>' +
    '<th scope="col">Model</th><th scope="col">Size</th><th scope="col">MOQ</th></tr></thead>' +
    '<tbody>' + rows.join('') + '</tbody></table></section>';
}

// Product detail page
function renderProductDetail() {
  const params = new URLSearchParams(window.location.search);
  const slug = params.get('slug');
  if (!slug) return;
  const p = products.find(x => x.slug === slug);
  const el = document.getElementById('product-detail');
  if (el?.dataset?.prerendered === '1') return;
  if (!el || !p) {
    if (el) el.innerHTML = '<p style="text-align:center;padding:60px;">Product not found. <a href="products.html">Back to products</a></p>';
    return;
  }
  const catName = categories[p.category]?.name || '';
  
  // SEO: Optimized title with keywords
  document.title = `${p.name} | Wholesale ${catName} Manufacturer — Kanapet Since 1991`;
  
  // SEO: Optimized meta description with selling points
  const descParts = [
    `Buy ${p.name} wholesale from Kanapet — leading ${catName.toLowerCase()} manufacturer since 1991.`,
    p.size ? ` Product size: ${formatSize(p.size)}.` : '',
    p.moq ? ` MOQ from ${formatMoq(p.moq)}.` : '',
    ' OEM/ODM available, custom colors, logos and packaging. 20,000㎡ factory in Foshan, China. Request a quote today.'
  ];
  document.querySelector('meta[name="description"]')?.setAttribute('content', descParts.join(''));
  
  // SEO: Keywords meta tag
  let keywords = document.querySelector('meta[name="keywords"]');
  if (!keywords) {
    keywords = document.createElement('meta');
    keywords.name = 'keywords';
    document.head.appendChild(keywords);
  }
  keywords.content = `${p.name}, wholesale ${catName.toLowerCase()}, ${catName.toLowerCase()} manufacturer, OEM pet cage, custom bird cage, hamster cage factory, Kanapet`;
  
  // Add canonical link
  let canonical = document.querySelector('link[rel="canonical"]');
  if (!canonical) {
    canonical = document.createElement('link');
    canonical.rel = 'canonical';
    document.head.appendChild(canonical);
  }
  canonical.href = `https://www.kanapet.com/product/${p.slug}.html`;
  
  // Add Product JSON-LD structured data
  let jsonLd = document.getElementById('product-jsonld');
  if (!jsonLd) {
    jsonLd = document.createElement('script');
    jsonLd.type = 'application/ld+json';
    jsonLd.id = 'product-jsonld';
    document.head.appendChild(jsonLd);
  }
  const productJsonLd = {
    "@context": "https://schema.org",
    "@type": "Product",
    "name": p.name,
    "sku": p.sku || p.id.toUpperCase(),
    "image": [p.image, ...(Array.isArray(p.gallery) ? p.gallery : [])]
      .filter((value, index, values) => value && values.indexOf(value) === index)
      .map(value => `https://www.kanapet.com/${value.replace(/^\//, '')}`),
    "description": `${p.name} — ${catName}.${p.size ? ` Size: ${formatSize(p.size)}.` : ''} OEM/ODM available from Kanapet, pet cage manufacturer since 1991.`,
    "url": `https://www.kanapet.com/product/${p.slug}.html`,
    "brand": {
      "@type": "Brand",
      "name": "Kanapet"
    },
    "category": catName,
    ...(p.material ? { "material": p.material } : {})
  };
  jsonLd.textContent = JSON.stringify(productJsonLd);
  
  // Use the same collection and order links as the canonical product pages.
  const nav = document.getElementById('product-navigation');
  const [crumbName, crumbHref, modelLinks = ''] = (nav && JSON.parse(nav.textContent)[p.slug])
    || [catName, '/products.html?cat=' + encodeURIComponent(p.category)];
  const breadcrumb = document.getElementById('breadcrumb');
  if (breadcrumb) {
    breadcrumb.innerHTML = '<a href="/">Home</a> / <a href="/products.html">Products</a> / '
      + `<a href="${escapeProductText(crumbHref)}">${escapeProductText(crumbName)}</a> / ${escapeProductText(p.name)}`;
  }
  
  // Generate product description based on category
  const isCage = p.category.includes('cages');
  const isAccessory = p.category.includes('accessories');
  const isBird = p.category.includes('bird');
  const isHamster = p.category.includes('hamster');
  
  let keyFeatures = [];
  if (isCage) {
    keyFeatures = [
      'Premium quality construction with durable materials',
      'Easy cleaning with removable tray and grille',
      'Multiple door designs for convenient access',
      'Compatible with range of accessories and add-ons',
      'OEM/ODM available — custom colors, logos and packaging'
    ];
  } else if (isAccessory) {
    keyFeatures = [
      // Fit, material grades, sizes and colors must come from this product's data.
      'Designed for routine installation, use and cleaning',
      'Bulk pricing available for wholesale orders'
    ];
  } else {
    keyFeatures = [
      'High-quality construction for long-lasting use',
      'Designed for pet safety and comfort',
      'Competitive wholesale pricing',
      'OEM/ODM customization available'
    ];
  }
  
  if (p.features && p.features.length) keyFeatures = p.features;

  const materials = p.material || 'Material specifications available on request.';
  
  const accessories = p.accessories || 'Contact us for the accessory configuration.';
  
  const descriptionHTML = `
    <div style="margin:20px 0;">
      <h3 style="font-size:16px;margin-bottom:10px;color:var(--text);">Key Features</h3>
      <ul style="padding-left:20px;margin:0;color:var(--text-light);font-size:14px;line-height:1.8;">
        ${keyFeatures.map(f => `<li>${f}</li>`).join('')}
      </ul>
    </div>
    ${p.material ? `<div style="margin:20px 0;">
      <h3 style="font-size:16px;margin-bottom:10px;color:var(--text);">Materials</h3>
      <p style="color:var(--text-light);font-size:14px;margin:0;">${materials}</p>
    </div>` : ''}
    ${p.accessories ? `<div style="margin:20px 0;">
      <h3 style="font-size:16px;margin-bottom:10px;color:var(--text);">Included Accessories</h3>
      <p style="color:var(--text-light);font-size:14px;margin:0;">${accessories}</p>
    </div>` : ''}
    <div style="margin:20px 0;">
      <h3 style="font-size:16px;margin-bottom:10px;color:var(--text);">Customization</h3>
      <p style="color:var(--text-light);font-size:14px;margin:0;">We offer OEM/ODM services including custom colors, logo printing, custom packaging and private label. Minimum order quantities apply — contact us for details.</p>
    </div>
  `;

  const specs = [];
  if (p.type) specs.push(['Type', p.type]);
  if (p.size) {
    const semanticSize = typeof p.size === 'string' && /^length\s/i.test(p.size.trim());
    specs.push([semanticSize ? 'Product Size' : 'Product Size (W×D×H)', formatSize(p.size)]);
  }
  const cartonSize = p.carton_size || p.meas;
  if (cartonSize) specs.push(['Carton Size (W×D×H)', formatSize(cartonSize)]);
  if (p.net_weight) specs.push(['Net Weight', p.net_weight + ' kg']);
  if (p.gross_weight) specs.push(['Gross Weight', p.gross_weight + ' kg']);
  if (p.cbm) specs.push(['CBM', p.cbm + ' m³']);
  if (p.pcs_per_ctn) specs.push(['PCS per Carton', p.pcs_per_ctn]);
  if (p.color) specs.push(['Color', p.color]);
  if (p.colors?.length) specs.push(['Available Colors', p.colors.join('; ')]);
  if (p.accessories) specs.push(['Included Accessories', p.accessories]);
  if (p.configuration_options?.length) specs.push(['Available Versions', p.configuration_options.join('; ')]);
  specs.push(['MOQ', formatMoq(p.moq) || 'Contact for order-specific MOQ']);
  if (p.notes) specs.push(['Notes', p.notes]);

  // Build gallery images (main image + gallery array)
  // If product has color_images or material_options, use first option image as default main image
  let defaultMainImage = p.image;
  if (p.material_options && p.material_options.length > 0) {
    defaultMainImage = p.material_options[0].image || p.image;
  } else if (p.color_images && p.colors && p.colors.length > 0) {
    defaultMainImage = p.color_images[p.colors[0]] || p.image;
  }
  const galleryImages = [absImg(defaultMainImage)];
  if (p.gallery && Array.isArray(p.gallery)) {
    p.gallery.forEach(g => {
      const gAbs = absImg(g);
      if (gAbs && !galleryImages.includes(gAbs)) galleryImages.push(gAbs);
    });
  }
  
  const thumbnailsHTML = galleryImages.length > 1 ? `
    <div class="product-thumbnails">
      ${galleryImages.map((img, i) => `
        <div class="product-thumb ${i === 0 ? 'active' : ''}" onclick="switchProductImage(this, '${img}')" ${KEYBOARD_BUTTON_ATTRS}>
          <img src="${img}" alt="${p.name} view ${i+1}" loading="lazy">
        </div>
      `).join('')}
    </div>
  ` : '';
  
  el.innerHTML = `
    <div class="product-gallery">
      <div class="product-main-image-wrap">
        <img id="product-main-image" src="${galleryImages[0]}" alt="${p.name}" class="zoomable" onclick="openLightbox(this.src)" ${KEYBOARD_BUTTON_ATTRS} onerror="this.style.display='none';this.nextElementSibling.style.display='flex'">
        <div class="placeholder" style="display:none;align-items:center;justify-content:center;width:100%;height:100%;">📦</div>
      </div>
      ${thumbnailsHTML}
      <div style="margin-top:8px;font-size:12px;color:var(--text-light);text-align:center;">🔍 Click image to zoom ${galleryImages.length > 1 ? '| Click thumbnails to switch' : ''}</div>
    </div>
    <div class="product-detail-info">
      <div style="font-size:13px;color:var(--primary);font-weight:600;margin-bottom:8px;">${catName}</div>
      <h1>${p.name}</h1>
      <div class="product-sku">SKU: ${p.sku || p.id.toUpperCase()} | OEM/ODM Available</div>
      ${renderProductImageOptions(p)}
      ${!p.image_variants?.length && p.colors && p.colors.length > 1 ? `
      <div class="product-colors">
        <h3>Available Colors</h3>
        ${renderSwatches(p.colors, 'large', p.colors[0], p.id, p.color_swatches)}
      </div>` : ''}
      ${!p.image_variants?.length && p.material_options && p.material_options.length > 1 ? `
      <div class="product-colors">
        <h3>Material / Configuration</h3>
        <div class="material-options">
          ${p.material_options.map((m, i) => `
            <button type="button" class="material-btn ${i === 0 ? 'active' : ''}" onclick="switchProductMaterial('${p.id}', ${i})">${m.name}</button>
          `).join('')}
        </div>
      </div>` : ''}
      <table class="spec-table">
        ${specs.map(([k,v]) => `<tr><th>${k}</th><td>${v}</td></tr>`).join('')}
      </table>
      ${renderAccessoryFit(p)}
      ${descriptionHTML}
      ${renderProductComparison(p)}
      <div class="inquiry-box">
        <h3>Interested in this product?</h3>
        <p>Send us your quantity and requirements — we'll reply within one business day with a wholesale quote.</p>
        <a href="contact.html?product=${encodeURIComponent(p.name)}" class="btn btn-primary" style="width:100%;">Request a Quote</a>
        <div style="margin-top:12px;text-align:center;">
          <a href="https://wa.me/8615625986407?text=${encodeURIComponent('Hi Kanapet, I am interested in ' + p.name)}" target="_blank" rel="noopener" style="font-size:14px;font-weight:600;">💬 Or chat on WhatsApp</a>
        </div>
      </div>
    </div>
    ${modelLinks}
    ${renderCompatibleAccessories(p)}
  `;
  
  // Render related products
  renderRelatedProducts(p);
  
  // Add Product structured data (JSON-LD)
  const existingSchema = document.getElementById('product-schema');
  if (existingSchema) existingSchema.remove();
  const schema = document.createElement('script');
  schema.type = 'application/ld+json';
  schema.id = 'product-schema';
  schema.textContent = JSON.stringify({
    "@context": "https://schema.org/",
    "@type": "Product",
    "name": p.name,
    "sku": p.sku || p.id.toUpperCase(),
    "image": [p.image, ...(Array.isArray(p.gallery) ? p.gallery : [])]
      .filter((value, index, values) => value && values.indexOf(value) === index)
      .map(value => window.location.origin + '/' + value.replace(/^\//, '')),
    "description": `${p.name} — ${catName}. ${p.size ? 'Size: ' + formatSize(p.size) + '. ' : ''}MOQ: ${formatMoq(p.moq) || 'contact us'}. OEM/ODM available from Kanapet, manufacturer since 1991.`,
    "url": `https://www.kanapet.com/product/${p.slug}.html`,
    "brand": { "@type": "Brand", "name": "Kanapet" },
    "manufacturer": {
      "@type": "Organization",
      "name": "Kanapet",
      "url": "https://www.kanapet.com",
      "logo": "https://www.kanapet.com/favicon-180.png"
    },
    "category": catName,
    ...(p.material ? { "material": p.material } : {})
  });
  document.head.appendChild(schema);
}

// Render related products (same category, excluding current product)
function renderRelatedProducts(product) {
  const section = document.getElementById('related-products-section');
  const grid = document.getElementById('related-products-grid');
  if (!section || !grid) return;
  
  let selected = [];
  
  // If product has custom related_products, use that order
  if (product.related_products && product.related_products.length > 0) {
    selected = product.related_products
      .map(id => products.find(p => p.id === id))
      .filter(p => p && p.id !== product.id);
  } else {
    // Find products in same category, excluding current product and dedicated accessories
    const related = products.filter(p => 
      p.category === product.category && 
      p.id !== product.id &&
      p.accessory_type !== 'dedicated'
    );
    selected = related;
  }
  
  if (selected.length === 0) {
    section.style.display = 'none';
    return;
  }
  
  // Show up to 4 related products
  const showCount = Math.min(selected.length, 4);
  selected = selected.slice(0, showCount);
  
  grid.innerHTML = selected.map(p => `
    <div class="related-product-card" onclick="window.location.href='/product/${p.slug}.html'" ${KEYBOARD_LINK_ATTRS}>
      <div class="related-product-image">
        <img src="${p.image}" alt="${p.name}" loading="lazy" onerror="this.style.display='none';this.parentElement.innerHTML='<div class=\\'placeholder\\'>📦</div>'">
      </div>
      <div class="related-product-info">
        <h3>${p.name}</h3>
        ${p.size ? `<p class="related-product-size">${formatSize(p.size)}</p>` : ''}
        <span class="related-product-link">View Details →</span>
      </div>
    </div>
  `).join('');
  
  section.style.display = 'block';
}

// Cage-specific guidance comes from the same catalog used by the static build.
function renderAccessoryFit(product) {
  if (!product.fit_note) return '';
  const separate = product.sold_separately ? ' Sold separately.' : '';
  return `<div class="product-fit" style="margin:20px 0;">
      <h3 style="font-size:16px;margin-bottom:10px;color:var(--text);">Cage Compatibility</h3>
      <p style="color:var(--text-light);font-size:14px;margin:0;">${escapeProductText(product.fit_note)}${separate}</p>
    </div>`;
}

function renderCompatibleAccessories(product) {
  // Hamster configurations use their own ordering links. A category or
  // "universal" label alone is never evidence that an accessory fits.
  const category = {
    'bird-cages': 'bird-accessories',
    'bird-travel': 'bird-accessories',
    'other-small-pets': 'other-small-pets'
  }[product.category];
  if (!category) return '';
  const matches = products.filter(acc => acc.category === category &&
    Array.isArray(acc.compatible_with) && acc.compatible_with.includes(product.id));
  if (!matches.length) return '';

  const cards = matches.map(acc => {
    const image = acc.image && !acc.image.endsWith('/product-photo-pending.svg')
      ? `<div class="accessory-image">
              <img src="${escapeProductText(absImg(acc.image))}" alt="${escapeProductText(acc.name)}" loading="lazy">
            </div>` : '';
    return `<a class="accessory-card" href="/product/${escapeProductText(acc.slug)}.html">${image}
            <div class="accessory-info">
              <h3>${escapeProductText(acc.name)}</h3>${acc.size ? `<p class="accessory-size">${formatSize(acc.size)}</p>` : ''}
              <span class="universal-badge">${acc.sold_separately ? 'Sold separately' : 'Fits this model'}</span>
            </div>
          </a>`;
  });
  return `<div class="compatible-accessories-section">
      <h3 style="margin:32px 0 16px;color:var(--primary);">⭐ Compatible Accessories</h3>
      <div class="accessory-grid">
        ${cards.join('\n        ')}
      </div>
    </div>`;
}

// Two-level catalog filters: pet type first, product type second, optional color in a compact panel.
function setupFilters() {
  const primaryBar = document.getElementById('primary-filter-bar');
  // Leave pre-rendered cards and their count intact if data loading fails.
  if (!primaryBar || !products.length) return;
  const secondaryGroup = document.getElementById('secondary-filter-group');
  const secondaryBar = document.getElementById('secondary-filter-bar');
  const secondarySelect = document.getElementById('catalog-secondary-select');
  const colorBar = document.getElementById('color-filter-bar');
  const filterToggle = document.getElementById('filter-toggle');
  const filterPanel = document.getElementById('filter-panel');
  const filterClear = document.getElementById('filter-clear');
  const filterCount = document.getElementById('active-filter-count');
  const filterToggleLabel = document.getElementById('filter-toggle-label');
  const sidebarOptions = document.getElementById('catalog-sidebar-options');
  const sortSelect = document.getElementById('catalog-sort-select');
  const params = new URLSearchParams(window.location.search);
  const legacy = LEGACY_CATEGORY_TO_CATALOG[params.get('cat')];
  let activeGroup = params.get('group') || legacy?.group || 'all';
  let activeSubcategory = params.get('sub') || legacy?.subcategory || null;
  let activeTertiary = params.get('type') || legacy?.tertiary || null;
  // Previously shared Bird Baths & Care links point to the independent filter.
  if (activeGroup === 'bird' && activeSubcategory === 'accessories' && activeTertiary === 'care') {
    activeSubcategory = 'baths';
    activeTertiary = null;
  }
  // Older links use lowercase color names. Match them to actual option keys
  // so the selected button and its translation agree with the results.
  const colorParam = params.get('color');
  let activeColor = colorParam ? products.flatMap(p => p.colors || []).find(
    value => value.toLowerCase() === colorParam.toLowerCase()) || colorParam : null;
  let legacyCategory = LEGACY_PRESERVED_CATEGORIES.has(params.get('cat')) ? params.get('cat') : null;
  let sortBy = params.get('sort') === 'name' ? 'name' : 'featured';
  if (sortSelect) sortSelect.value = sortBy;
  filterPanel.hidden = params.get('panel') !== 'open';
  filterToggle.setAttribute('aria-expanded', String(!filterPanel.hidden));

  const categoryProducts = () => {
    let list = products.filter(isCatalogProduct);
    const group = catalogGroup(activeGroup);
    if (group.id !== 'all') list = list.filter(group.matches);
    const subcategory = group.subcategories?.find(item => item.id === activeSubcategory);
    if (subcategory) list = list.filter(subcategory.matches);
    const tertiary = subcategory?.subcategories?.find(item => item.id === activeTertiary);
    if (tertiary) list = list.filter(tertiary.matches);
    if (legacyCategory) list = list.filter(p => p.category === legacyCategory);
    return list;
  };

  const updateUrl = () => {
    const next = new URLSearchParams();
    if (legacyCategory) next.set('cat', legacyCategory);
    else if (activeGroup !== 'all') next.set('group', activeGroup);
    if (activeSubcategory) next.set('sub', activeSubcategory);
    if (activeTertiary) next.set('type', activeTertiary);
    if (activeColor) next.set('color', activeColor);
    if (sortBy === 'name') next.set('sort', sortBy);
    if (!filterPanel.hidden) next.set('panel','open');
    const url = new URL(location.href);
    url.search = next.toString();
    history.replaceState(history.state, '', url);
    document.dispatchEvent(new Event('kanapet:catalog'));
  };

  const renderControls = () => {
    const group = catalogGroup(activeGroup);
    const subcategories = group.subcategories || [];
    primaryBar.innerHTML = CATALOG_GROUPS.map(item => `<button type="button" class="filter-btn ${item.id === group.id ? 'active' : ''}" data-group="${item.id}">${kpText(item.label)}</button>`).join('');
    primaryBar.querySelectorAll('[data-group]').forEach(button => button.addEventListener('click', () => {
      activeGroup = button.dataset.group;
      activeSubcategory = null;
      activeTertiary = null;
      activeColor = null;
      legacyCategory = null;
      render();
    }));

    if (sidebarOptions) {
      const primaryOptions = CATALOG_GROUPS.map(item => {
        const selected = item.id === group.id;
        const chevron = item.subcategories?.length ? `<span class="catalog-sidebar-chevron" aria-hidden="true">${selected ? '⌃' : '›'}</span>` : '';
        return `<button type="button" class="catalog-sidebar-option ${selected ? 'active' : ''}" data-sidebar-group="${item.id}" aria-pressed="${selected}"><span>${kpText(item.label)}</span>${chevron}</button>`;
      }).join('');
      const secondaryOptions = subcategories.length
        ? `<div class="catalog-sidebar-suboptions catalog-top-suboptions">${subcategories.map(sub => `<button type="button" class="catalog-sidebar-suboption ${sub.id === activeSubcategory ? 'active' : ''}" data-sidebar-subcategory="${sub.id}" data-sidebar-parent="${group.id}">${kpText(sub.label)}</button>`).join('')}</div>`
        : '';
      const selectedSubcategory = subcategories.find(item => item.id === activeSubcategory);
      const tertiaryOptions = selectedSubcategory?.subcategories?.length
        ? `<div class="catalog-sidebar-suboptions catalog-top-suboptions catalog-tertiary-options">${selectedSubcategory.subcategories.map(sub => `<button type="button" class="catalog-sidebar-suboption ${sub.id === activeTertiary ? 'active' : ''}" data-sidebar-tertiary="${sub.id}">${kpText(sub.label)}</button>`).join('')}</div>`
        : '';
      sidebarOptions.innerHTML = `<div class="catalog-primary-options">${primaryOptions}</div>${secondaryOptions}${tertiaryOptions}`;
      sidebarOptions.querySelectorAll('[data-sidebar-group]').forEach(button => button.addEventListener('click', () => {
        activeGroup = button.dataset.sidebarGroup;
        activeSubcategory = null;
        activeTertiary = null;
        activeColor = null;
        legacyCategory = null;
        render();
      }));
      sidebarOptions.querySelectorAll('[data-sidebar-subcategory]').forEach(button => button.addEventListener('click', () => {
        activeGroup = button.dataset.sidebarParent;
        activeSubcategory = activeSubcategory === button.dataset.sidebarSubcategory ? null : button.dataset.sidebarSubcategory;
        activeTertiary = null;
        activeColor = null;
        legacyCategory = null;
        render();
      }));
      sidebarOptions.querySelectorAll('[data-sidebar-tertiary]').forEach(button => button.addEventListener('click', () => {
        activeTertiary = activeTertiary === button.dataset.sidebarTertiary ? null : button.dataset.sidebarTertiary;
        activeColor = null;
        legacyCategory = null;
        render();
      }));
    }
    secondaryGroup.hidden = subcategories.length === 0;
    secondaryBar.innerHTML = subcategories.map(item => `<button type="button" class="filter-btn ${item.id === activeSubcategory ? 'active' : ''}" data-subcategory="${item.id}">${kpText(item.label)}</button>`).join('');
    secondaryBar.querySelectorAll('[data-subcategory]').forEach(button => button.addEventListener('click', () => {
      activeSubcategory = activeSubcategory === button.dataset.subcategory ? null : button.dataset.subcategory;
      activeTertiary = null;
      activeColor = null;
      legacyCategory = null;
      render();
    }));
    secondarySelect.innerHTML = `<option value="">${kpLocale ? kpText('All {group}').replace('{group}', kpText(group.label)) : `Product type: All ${group.label} products`}</option>${subcategories.map(item => `<option value="${item.id}">${kpText(item.label)}</option>`).join('')}`;
    secondarySelect.value = activeSubcategory || '';
    secondarySelect.onchange = () => {
      activeSubcategory = secondarySelect.value || null;
      activeTertiary = null;
      activeColor = null;
      legacyCategory = null;
      render();
    };
  };

  const renderColors = candidates => {
    const colors = [...new Set(candidates.flatMap(p => p.colors || []))];
    colorBar.innerHTML = colors.map(color => {
      const colorValue = COLOR_MAP[color] || '#ccc';
      const transparent = colorValue === 'transparent';
      return `<button type="button" class="color-filter-btn ${color === activeColor ? 'active' : ''}" data-color="${color}"><span class="color-dot ${transparent ? 'transparent' : ''}" style="${transparent ? '' : `background:${colorValue}`}"></span>${kpText(color)}</button>`;
    }).join('');
    colorBar.querySelectorAll('[data-color]').forEach(button => button.addEventListener('click', () => {
      activeColor = activeColor === button.dataset.color ? null : button.dataset.color;
      render();
    }));
  };

  const render = () => {
    const candidates = categoryProducts();
    let list = candidates;
    if (activeColor) list = list.filter(p => p.colors?.some(color => color.toLowerCase() === activeColor.toLowerCase()));
    if (sortBy === 'name') {
      const cmp = new Intl.Collator(kpLocale?.lang || 'en', { numeric: true });
      list = [...list].sort((a, b) => cmp.compare(kpText(a.name), kpText(b.name)));
    }
    const group = catalogGroup(activeGroup);
    const subcategory = group.subcategories?.find(item => item.id === activeSubcategory);
    renderControls();
    renderColors(candidates);
    const tertiary = subcategory?.subcategories?.find(item => item.id === activeTertiary);
    const legacyTitle = {'bird-cages':'Bird Cages', 'hamster-accessories':'Hamster Accessories', 'other-small-pets':'Cats, Rabbits & Other Animals'};
    const displayTitle = legacyTitle[legacyCategory] || tertiary?.label || subcategory?.label || (group.id !== 'all' ? group.label : 'All products');
    renderCatalog(list, displayTitle);
    filterClear.hidden = !activeColor;
    filterCount.hidden = !activeColor;
    filterCount.textContent = activeColor ? '×' : '';
    filterToggleLabel.textContent = activeColor ? (kpLocale ? kpText('Color') + (kpRoot === '/zh' ? '　' : ' · ') + kpText(activeColor) : `Color: ${activeColor}`) : kpText('Color: All');
    updateUrl();
  };

  filterToggle.addEventListener('click', (event) => {
    if (activeColor && event.target === filterCount) {
      activeColor = null;
      render();
      return;
    }
    const opening = filterPanel.hidden;
    filterPanel.hidden = !opening;
    filterToggle.setAttribute('aria-expanded', String(opening));
    updateUrl();
  });
  filterClear.addEventListener('click', () => { activeColor = null; render(); });
  if (sortSelect) sortSelect.addEventListener('change', () => { sortBy = sortSelect.value; render(); });
  render();
  document.querySelectorAll('[data-catalog-controls]').forEach(el => { el.hidden = false; });
}

const QUOTE_OPTIONS = ['material', 'color', 'configuration'];

// A quote contains only the dimensions the buyer could select on this model.
// Use catalog keys between pages so switching languages translates the entire choice.
function quoteProductText(params) {
  const name = params.get('product');
  if (!name) return '';
  const plain = kpText(name);
  const item = products.find(p => p.name === name);
  if (!item?.image_variants?.length || params.getAll('product').length !== 1) return plain;
  const choices = {
    material: item.material_options?.map(m => m.name),
    color: item.colors,
    configuration: item.configuration_options
  };
  const selection = {};
  for (const key of QUOTE_OPTIONS) {
    const raw = params.getAll(key);
    if (!(choices[key]?.length > 1)) {
      if (raw.length) return plain;
      continue;
    }
    if (raw.length !== 1 || !choices[key].includes(raw[0])) return plain;
    selection[key] = raw[0];
  }
  const labels = Object.values(selection).map(kpText);
  if (!labels.length) return plain;
  let text = plain + ' — ' + labels.join(' / ');
  if (!resolveProductImageVariant(item, selection)) {
    text += ' (' + kpText('please confirm this option') + ')';
  }
  // Never send a truncated option to the inquiry worker.
  return text.length <= 160 ? text : plain;
}

function updateQuoteLinks(detail, product) {
  const params = new URLSearchParams({product: product.name});
  for (const button of detail.querySelectorAll('[data-variant-dimension][aria-pressed="true"]')) {
    params.set(button.dataset.variantDimension, button.dataset.variantValue);
  }
  const text = quoteProductText(params);
  if (text === kpText(product.name)) return;
  // Both header CTAs are quote actions. Leave general Contact and the 650 pair intact.
  const actions = [
    ...detail.querySelectorAll('a[href*="contact.html?"]'),
    ...document.querySelectorAll('header a.nav-cta[href*="contact.html"]')
  ];
  for (const link of actions) {
    const url = new URL(link.href);
    if (url.origin !== location.origin || !url.pathname.endsWith('/contact.html')) continue;
    if (url.searchParams.get('product') !== product.name &&
        !(link.classList.contains('nav-cta') && !url.searchParams.has('product'))) continue;
    for (const [key, value] of params) url.searchParams.set(key, value);
    link.href = url.href;
  }
  const message = kpText('Please quote {item}.').replace('{item}', () => text);
  for (const link of document.querySelectorAll('.inquiry-box a[href^="https://wa.me/"], a.whatsapp-float[href^="https://wa.me/"]')) {
    const url = new URL(link.href);
    url.searchParams.set('text', message);
    link.href = url.href;
  }
}

// Contact form — prefill product if coming from product page
function setupContactForm() {
  const form = document.getElementById('inquiry-form');
  if (!form) return;
  const params = new URLSearchParams(window.location.search);
  const product = params.get('product');
  if (product) {
    const productField = form.querySelector('[name="product"]');
    if (productField) {
      const value = quoteProductText(params);
      productField.defaultValue = value;
      // Keep a complete, editable selection visible even on narrow phones.
      // A general contact form, a partial link or a buyer already typing keeps its input.
      if (value !== kpText(product) && productField.value === value && document.activeElement !== productField) {
        const summary = document.createElement('textarea');
        summary.id = productField.id;
        summary.name = productField.name;
        summary.placeholder = productField.placeholder;
        summary.rows = 5;
        summary.style.cssText = 'display:block;field-sizing:content;line-height:1.5;min-height:3.4em;resize:vertical';
        summary.defaultValue = value;
        productField.replaceWith(summary);
      }
    }
  }

  let status = form.querySelector('[data-inquiry-status]');
  if (!status) {
    status = document.createElement('p');
    status.dataset.inquiryStatus = '';
    status.setAttribute('role', 'status');
    status.setAttribute('aria-live', 'polite');
    status.style.marginTop = '12px';
    form.appendChild(status);
  }

  // 询盘提交走站内 API（Cloudflare Worker 服务端转发到飞书）。
  // webhook 与签名密钥保存在 Cloudflare 环境变量中，绝不下发到浏览器。
  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    const btn = form.querySelector('button[type="submit"]');
    btn.textContent = kpText('Sending...');
    btn.disabled = true;
    status.textContent = kpText('Sending your inquiry securely…');

    // 获取表单数据
    const formData = new FormData(form);
    const data = {
      name: formData.get('name'),
      company: formData.get('company') || '-',
      email: formData.get('email'),
      country: formData.get('country'),
      inquiryType: formData.get('inquiryType') || '',
      product: formData.get('product') || '-',
      message: formData.get('message')
    };

    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 15000);

    try {
      const resp = await fetch('/api/inquiry', {
        method: 'POST',
        headers: {'Content-Type': 'application/json', 'X-Site-Source': siteSource(), 'X-Site-Privacy': sitePrivacy() ? 'on' : 'off'},
        body: JSON.stringify(data),
        signal: controller.signal
      });
      const out = await resp.json().catch(() => ({}));
      if (!resp.ok || !out.ok) {
        const error = new Error(out.error || ('HTTP ' + resp.status));
        error.deliveryUnknown = resp.status === 504 || out.error === 'Delivery status unknown';
        throw error;
      }
      form.innerHTML = `
        <div style="text-align:center;padding:40px 20px;">
          <div style="font-size:48px;margin-bottom:16px;">✅</div>
          <h3 style="font-size:22px;margin-bottom:10px;">${kpText('Thank You!')}</h3>
          <p style="color:var(--text-light);margin-bottom:8px;">${kpText('Your inquiry was accepted for delivery.')}</p>
          ${out.requestId ? `<p style="color:var(--text-light);font-size:13px;margin-bottom:8px;">${kpText('Reference')} ${escapeProductText(out.requestId)}</p>` : ''}
          <p style="color:var(--text-light);margin-bottom:20px;">${kpText('Thank you for sharing your requirements.')}</p>
          <a href="products.html" class="btn btn-ghost">${kpText('Browse More Products')}</a>
        </div>
      `;
    } catch (err) {
      btn.textContent = kpText('Send Inquiry');
      btn.disabled = false;
      status.textContent = err && (err.name === 'AbortError' || err.deliveryUnknown)
        ? kpText('Delivery could not be confirmed in time. Your details are still here; please do not resend automatically. You can wait and try once, or email sales@kanapet.com with the same inquiry.')
        : kpText('We could not confirm delivery. Your details are still here; please try again or email sales@kanapet.com.');
    } finally {
      clearTimeout(timeout);
    }
  });
}

function setupWeChatCopy() {
  document.querySelectorAll('.wechat-copy').forEach(button => {
    button.addEventListener('click', async () => {
      const wechatId = button.dataset.wechatId || '';
      const status = button.parentElement.querySelector('.wechat-copy-status');
      try {
        await navigator.clipboard.writeText(wechatId);
        status.textContent = kpText('Copied');
      } catch {
        status.textContent = kpText('Copy failed');
      }
      window.setTimeout(() => { status.textContent = ''; }, 2000);
    });
  });
}

function setupWeChatQr() {
  const modal = document.getElementById('wechat-qr-modal');
  const trigger = document.querySelector('.wechat-qr-trigger');
  if (!modal || !trigger) return;
  const closeButton = modal.querySelector('.wechat-qr-close');

  const closeModal = () => {
    modal.hidden = true;
    document.body.style.overflow = '';
    trigger.focus();
  };
  const openModal = () => {
    modal.hidden = false;
    document.body.style.overflow = 'hidden';
    closeButton.focus();
  };

  trigger.addEventListener('click', openModal);
  closeButton.addEventListener('click', closeModal);
  modal.addEventListener('click', event => {
    if (event.target === modal) closeModal();
  });
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && !modal.hidden) closeModal();
  });
}

// Init
document.addEventListener('DOMContentLoaded', async () => {
  // Auto-update "years since 1991" figures so they never go stale.
  // Usage: <span class="auto-years">35</span> → 35
  //        <span class="auto-years" data-suffix="+">35+</span> → 35+
  const yearsSinceFounding = new Date().getFullYear() - 1991;
  document.querySelectorAll('.auto-years').forEach(el => {
    el.textContent = el.dataset.suffix !== undefined
      ? yearsSinceFounding + el.dataset.suffix
      : String(yearsSinceFounding);
  });

  await loadData();
  updateCatalogCategoryCounts();
  renderFeatured('featured-products', 8);
  setupFilters();
  renderProductDetail();
  setupContactForm();
  setupWeChatCopy();
  setupWeChatQr();
  document.dispatchEvent(new Event('kanapet:ready'));
});

// Product image switch function
function switchProductImage(thumbEl, imgSrc) {
  const mainImg = document.getElementById('product-main-image');
  if (mainImg) {
    setMainImage(mainImg, absImg(imgSrc));
  }
  // Update active thumbnail
  document.querySelectorAll('.product-thumb').forEach(t => t.classList.remove('active'));
  if (thumbEl) thumbEl.classList.add('active');
}

// Lightbox functions
function openLightbox(src) {
  const lb = document.getElementById('lightbox');
  const img = document.getElementById('lightbox-img');
  if (lb && img) {
    img.src = src;
    lb.classList.add('active');
    lb.dispatchEvent(new Event('kanapet:zoom'));
    document.body.style.overflow = 'hidden';
  }
}
function closeLightbox() {
  const lb = document.getElementById('lightbox');
  if (lb) {
    if (lb.classList.contains('active')) lb.dispatchEvent(new Event('kanapet:unzoom'));
    lb.classList.remove('active');
    document.body.style.overflow = '';
  }
}
document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape') closeLightbox();
});

// Coarse source attribution within this tab; no visitor IDs or form contents.
function sitePrivacy() {
  return navigator.doNotTrack !== '1' && navigator.globalPrivacyControl !== true;
}
function siteSource() {
  if (!sitePrivacy()) return 'direct';
  let host = '';
  try { host = new URL(document.referrer).hostname; } catch {}
  const matches = domain => host === domain || host.endsWith('.' + domain);
  if (host === window.location.hostname) {
    try { return sessionStorage.getItem('kanapet-source') || 'internal'; } catch { return 'internal'; }
  }
  const source = !host ? 'direct' : /(^|\.)google\.[a-z.]+$/.test(host) ? 'google' : matches('bing.com') ? 'bing' : matches('chatgpt.com') || matches('chat.openai.com') ? 'chatgpt' : matches('perplexity.ai') ? 'perplexity' : matches('facebook.com') ? 'facebook' : 'other_external';
  try { sessionStorage.setItem('kanapet-source', source); } catch {}
  return source;
}
function trackSiteEvent(event) {
  if (!sitePrivacy()) return;
  const path = window.location.pathname.replace(/^\/(?:zh|ja|es|it)(?=\/)/, '');
  const group = path === '/' || path === '/index.html' ? 'home' : path === '/bird-cages.html' ? 'bird_cages' : path === '/hamster-cages.html' ? 'hamster_cages' : path.startsWith('/product/') || path === '/product.html' ? 'product' : path === '/contact.html' ? 'contact' : 'other';
  try {
    fetch('/api/events', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ event, group, source: siteSource() }), keepalive: true }).catch(() => {});
  } catch { /* Navigation and contact links remain independent of analytics. */ }
}
document.addEventListener('DOMContentLoaded', () => {
  trackSiteEvent('page_view');
  document.addEventListener('click', e => {
    const link = e.target.closest?.('a[href]');
    if (!link) return;
    if (link.protocol === 'mailto:') trackSiteEvent('email_click');
    else if (link.hostname === 'wa.me' || link.hostname === 'api.whatsapp.com') trackSiteEvent('whatsapp_click');
  });
});
