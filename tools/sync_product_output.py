#!/usr/bin/env python3
"""Synchronize static product facts from public/data/products.json.

The script preserves page-specific galleries and marketing sections while
refreshing facts that must have one source of truth: specs, SEO descriptions,
Product/Breadcrumb JSON-LD, catalog cards and llms.txt entries.
"""
import argparse
import difflib
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import quote

from category_navigation import category_link, footer_links, model_links, sync_footer


ROOT = Path(__file__).resolve().parents[1]
PUBLIC = ROOT / "public"
SITE = "https://www.kanapet.com"
PRIORITY = json.loads((ROOT / "content/seo-priority-products.json").read_text())

# Keep renamed products consistent across prerendered related-product cards and
# consolidate any old URLs through the matching redirects in worker/index.js.
LEGACY_PRODUCT_ALIASES = {
    "bird-parrot-nest-old": ("bird-no-mess-parrot-feeder", None),
    "hamster-bite-guard": ("hamster-tube-anti-chew-ring", "Bite Guard (Pipe Connector)"),
}

LEGACY_PRODUCT_NAME_ALIASES = {
    "6.7\" Running Wheel + Hanging Bracket": "17 cm Hamster Running Wheel",
    "8.3\" Running Wheel + Hanging Bracket": "21 cm Hamster Running Wheel",
}

# Keep historical asset filenames out of static product pages after a product
# is renamed. The source records above use the canonical filenames.
LEGACY_ASSET_ALIASES = {
    "images/products/bird-parrot-nest-old.jpg": "images/products/bird-no-mess-parrot-feeder.jpg",
    "images/products/hamster-bite-guard-v3.jpg": "images/products/hamster-tube-anti-chew-ring.jpg",
}


def text(value):
    return html.escape(str(value), quote=True)


def compact_json(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def format_number(value):
    value = float(value)
    return str(int(value)) if value.is_integer() else str(value)


def format_size(value):
    if value in (None, ""):
        return ""
    if isinstance(value, dict):
        if not all(key in value for key in ("w", "d", "h")):
            return ""
        source = "*".join(str(value[key]) for key in ("w", "d", "h"))
    else:
        source = str(value).strip()
    source = source.replace("*", " × ")
    source = re.sub(r"(?<=\d)[xX](?=\d)", " × ", source)
    match = re.fullmatch(
        r"\s*(\d+(?:\.\d+)?)\s*×\s*(\d+(?:\.\d+)?)\s*×\s*(\d+(?:\.\d+)?)\s*(?:cm)?\s*",
        source,
    )
    if match:
        dims = [float(value) for value in match.groups()]
        metric = " × ".join(format_number(value) for value in dims)
        imperial = " × ".join(f"{value / 2.54:.1f}" for value in dims)
        return f"{metric} cm ({imperial} in)"
    match = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*", source)
    if match:
        value = float(match.group(1))
        return f"{format_number(value)} cm ({value / 2.54:.1f} in)"
    return source if re.search(r"\b(?:cm|in|inch)\b", source, re.I) else source + " cm"


def format_moq(value):
    if value in (None, ""):
        return ""
    value = str(value).strip()
    return value + " pcs" if re.fullmatch(r"\d+(?:\.\d+)?", value) else value


def image_paths(product):
    ordered = []

    def add(value):
        if isinstance(value, str) and value.startswith("images/") and value not in ordered:
            ordered.append(value)

    add(product.get("image"))
    for value in product.get("gallery", []):
        add(value)
    for value in product.get("color_images", {}).values():
        add(value)
    for field in ("color_options", "material_options"):
        for option in product.get(field, []):
            if isinstance(option, dict):
                add(option.get("image"))
    return ordered


def replace_once(source, pattern, replacement, label, flags=0):
    updated, count = re.subn(pattern, replacement, source, count=1, flags=flags)
    if count != 1:
        raise ValueError(f"{label}: expected one match, got {count}")
    return updated


def rewrite_legacy_product_references(source, products):
    names_by_slug = {product["slug"]: product["name"] for product in products}
    for old_slug, (new_slug, old_name) in LEGACY_PRODUCT_ALIASES.items():
        source = source.replace(f"/product/{old_slug}.html", f"/product/{new_slug}.html")
        if old_name and new_slug in names_by_slug:
            new_name = names_by_slug[new_slug]
            source = source.replace(old_name, new_name)
            source = source.replace(quote(old_name, safe=""), quote(new_name, safe=""))
    for old_name, new_name in LEGACY_PRODUCT_NAME_ALIASES.items():
        source = source.replace(old_name, new_name)
        source = source.replace(text(old_name), text(new_name))
        source = source.replace(quote(old_name, safe=""), quote(new_name, safe=""))
    return source


def rewrite_legacy_asset_references(source):
    for old_path, new_path in LEGACY_ASSET_ALIASES.items():
        source = source.replace(old_path, new_path)
    return source


ACCESSORY_SNIPPETS = {'bird-seed-huller': ('Contact us', 'Source the Bird Seed Husk Separator from KANAPET in orange and white. Made from ABS and PET. Contact us for the minimum order quantity.'),
    'hamster-wheel-adapter': ('Selected with cage order', 'Hamster Cage Caster Adapter Set for 62 and 75 hamster cages. Four ABS adapters. {size}. Select this set with your cage order.'),
    'hamster-70-bottom-mesh': ('Selected with cage order', 'The Bottom Grille for 70 Folding Cage is a separate powder-coated wire accessory. Select the grille with your cage order.'),
    'hamster-universal-wheel': ('No fixed MOQ; selected with cage order', 'The Universal Wheel (4pcs) set includes two locking and two non-locking casters. {size}. No fixed MOQ. Select this set with your cage order.')}


def meta_description(product, category):
    if product['category'] == 'bird-baths':
        size = format_size(product.get('size'))
        return f"{product['name']} measures {size}. Order wholesale without purchasing a cage. MOQ from {format_moq(product.get('moq'))}."
    snippet = ACCESSORY_SNIPPETS.get(product["slug"])
    if snippet and product.get("moq") == snippet[0]:
        return snippet[1].format(size=format_size(product.get("size")))
    if product['slug'] == 'hamster-43-cage':
        size = format_size(product.get('size')).split(' (')[0]
        return f"43 Transparent Hamster Cage wholesale: {size}. PET enclosure; opening or non-opening version. MOQ from {format_moq(product.get('moq'))}. Request a quote."
    if product['slug'] in PRIORITY:
        name = PRIORITY[product['slug']]
        size = format_size(product.get('size')).split(' (')[0]
        return f"Source the {name} wholesale from KANAPET. {size}; MOQ from {format_moq(product.get('moq'))}. Compare specifications and request a quote."
    parts = [
        f"Buy {product['name']} wholesale from Kanapet — leading {category.lower()} manufacturer since 1991."
    ]
    size = format_size(product.get("size"))
    if size:
        parts.append(f" Product size: {size}.")
    moq = format_moq(product.get("moq"))
    if moq:
        parts.append(f" MOQ from {moq}.")
    parts.append(
        " OEM/ODM available, custom colors, logos and packaging. 20,000㎡ factory in Foshan, China. Request a quote today."
    )
    return "".join(parts)


def product_schema(product, category):
    size = format_size(product.get("size"))
    description = f"{product['name']} — {category}."
    if size:
        description += f" Size: {size}."
    description += " OEM/ODM available from Kanapet, pet cage manufacturer since 1991."
    schema = {
        "@context": "https://schema.org",
        "@type": "Product",
        "name": product["name"],
        "sku": product.get("sku") or product["id"].upper(),
        "image": [f"{SITE}/{path.lstrip('/')}" for path in image_paths(product)],
        "description": description,
        "url": f"{SITE}/product/{product['slug']}.html",
        "brand": {"@type": "Brand", "name": "Kanapet"},
        "manufacturer": {
            "@type": "Organization",
            "name": "Kanapet",
            "url": SITE,
            "logo": f"{SITE}/favicon-180.png",
            "foundingDate": "1991",
            "address": {
                "@type": "PostalAddress",
                "addressLocality": "Foshan",
                "addressRegion": "Guangdong",
                "addressCountry": "CN",
            },
        },
        "category": category,
    }
    if product.get("material"):
        schema["material"] = product["material"]
    if product.get('configuration_options'):
        schema['additionalProperty'] = [
            {'@type': 'PropertyValue', 'name': 'Available versions', 'value': '; '.join(product['configuration_options'])},
        ]
    if product.get('expansion_note'):
        schema.setdefault('additionalProperty', []).append({'@type': 'PropertyValue', 'name': 'Tunnel expansion', 'value': product['expansion_note']})
    return schema


def breadcrumb_schema(product, category):
    slug = product["slug"]
    label, href = category_link(product, category)
    items = [
        ("Home", f"{SITE}/"),
        ("Products", f"{SITE}/products.html"),
        (label, SITE + href),
        (product["name"], f"{SITE}/product/{slug}.html"),
    ]
    return {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": position, "name": name, "item": url}
            for position, (name, url) in enumerate(items, 1)
        ],
    }


def specs_html(product):
    rows = []

    def add(label, value, suffix=""):
        if value not in (None, ""):
            rows.append((label, str(value) + suffix))

    add("Type", product.get("type"))
    if product.get("size"):
        semantic_size = isinstance(product["size"], str) and product["size"].strip().lower().startswith("length ")
        add("Product Size" if semantic_size else "Product Size (W×D×H)", format_size(product["size"]))
    carton = product.get("carton_size") or product.get("meas")
    if carton:
        add("Carton Size (W×D×H)", format_size(carton))
    add("Net Weight", product.get("net_weight"), " kg")
    add("Gross Weight", product.get("gross_weight"), " kg")
    add("CBM", product.get("cbm"), " m³")
    add("PCS per Carton", product.get("pcs_per_ctn"))
    add("Color", product.get("color"))
    add("Available Colors", "; ".join(product.get("colors", [])))
    add("Included Accessories", product.get("accessories"))
    add("Available Versions", "; ".join(product.get("configuration_options", [])))
    add("MOQ", format_moq(product.get("moq")) or "Contact for order-specific MOQ")
    add("Notes", product.get("notes"))
    return "\n".join(f"        <tr><th>{text(label)}</th><td>{text(value)}</td></tr>" for label, value in rows)


def gallery_html(product):
    paths = []
    for path in [product.get("image"), *product.get("gallery", [])]:
        if path and path not in paths:
            paths.append(path.lstrip("/"))
    if len(paths) < 2:
        return '<div style="margin-top:8px;font-size:12px;color:var(--text-light);text-align:center;">🔍 Click image to zoom </div>'
    thumbs = "\n".join(
        f'        <div class="product-thumb{" active" if index == 0 else ""}" '
        f'onclick="switchProductImage(this, \'/{text(path)}\')" role="button" tabindex="0" '
        f'onkeydown="if(event.key===\'Enter\'||(this.getAttribute(\'role\')===\'button\'&&event.key===\' \')){{event.preventDefault();this.click();}}">'
        f'<img src="/{text(path)}" alt="{text(product["name"])} view {index + 1}" loading="lazy"></div>'
        for index, path in enumerate(paths)
    )
    return (
        '      <div class="product-thumbnails">\n' + thumbs + '\n      </div>\n'
        '      <div style="margin-top:8px;font-size:12px;color:var(--text-light);text-align:center;">'
        '🔍 Click image to zoom | Click thumbnails to switch</div>'
    )


def features_html(product):
    return "\n".join(f"        <li>{text(feature)}</li>" for feature in product.get("features", []))


def transparent_cage_guide(products):
    family = [p for p in products if p.get('series') == 'hamster-transparent-cage']
    links = ', '.join('<a href="/product/' + text(p['slug']) + '.html">' + text(p['name']) + '</a>' for p in family)
    content = '<p>Our transparent cage range includes three models: ' + links + '. Compare their product dimensions to choose your model.</p>'
    for p in family:
        if p.get('configuration_options'):
            content += '<h3>' + text(p['name']) + (': two versions' if len(p['configuration_options']) == 2 else ': one version only') + '</h3><ul style="padding-left:20px;line-height:1.8;">' + ''.join('<li>' + text(option) + '</li>' for option in p['configuration_options']) + '</ul><p>' + text(p['expansion_note']) + '</p>'
    content += '<p>Choose from our <a href="/hamster-supplies.html">existing tunnel range</a> and <a href="/product/hamster-pipe-joint.html">tube connectors</a>. Product dimensions are listed on each accessory page; specify the matching parts when requesting a bundle.</p>'
    return content



def image_variant_controls(product):
    variants = product.get('image_variants', [])
    if not variants:
        return ''
    initial = next((v for v in variants if v['id'] == product.get('default_image_variant')), variants[0])
    groups = [
        ('material', 'Material', [item['name'] for item in product.get('material_options', [])]),
        ('color', 'Color', product.get('colors', [])),
        ('configuration', 'Configuration', product.get('configuration_options', [])),
    ]
    sections = []
    for key, title, values in groups:
        if len(values) < 2:
            continue
        buttons = []
        for value in values:
            active = value == initial.get(key)
            payload = compact_json({key: value})
            handler = 'selectProductImageVariant(' + compact_json(product['id']) + ', ' + payload + ')'
            color = COLOR_MAP.get(value.lower()) if key == 'color' else None
            dot = '<span class="variant-color-dot" style="background:' + text(color or '#fff') + '"></span>' if key == 'color' else ''
            buttons.append('<button type="button" class="variant-option' + (' active' if active else '') + '" data-variant-dimension="' + key + '" data-variant-value="' + text(value) + '" aria-pressed="' + str(active).lower() + '" onclick="' + text(handler) + '">' + dot + text(value) + '</button>')
        sections.append('<div class="variant-option-group" role="group" aria-label="' + title + '"><h3>' + title + '</h3><div class="variant-options">' + ''.join(buttons) + '</div></div>')
    return '<div id="product-image-options">' + ''.join(sections) + '<p id="variant-photo-status" role="status" aria-live="polite"></p></div>'

def comparison_groups(entries):
    """Ordered navigation only. Series, categories and compatibility are separate facts."""
    groups = []
    seen = set()
    for entry in entries:
        slugs = list(dict.fromkeys(entry["slugs"]))
        if not slugs or seen.intersection(slugs):
            raise ValueError(f"Empty or overlapping product comparison: {slugs}")
        seen.update(slugs)
        if "browse" in entry:
            if len(slugs) != 1 or not re.fullmatch(r"/[a-z0-9-]+\.html", entry["browse"]):
                raise ValueError(f"Expected a single product and a local catalog link: {slugs}")
            groups.append({**entry, "slugs": slugs})
            continue
        if len(slugs) < 2 or entry["unit"] not in ("options", "models", "items", "parts"):
            raise ValueError(f"Invalid product comparison: {slugs}")
        title = f'{entry["title"]} ({len(slugs)} {entry["unit"]})'
        groups.append({"title": title, "slugs": slugs, "note": entry.get("note", "")})
    return groups


COMPARISONS = comparison_groups(json.loads(
    (ROOT / "content/product-comparisons.json").read_text(encoding="utf-8")
))
COMPARISON_BY_SLUG = {slug: group for group in COMPARISONS for slug in group["slugs"]}


def comparison_html(group, current, by_slug):
    title = text(group["title"])
    if "browse" in group:
        return (f'<section id="product-comparison" class="product-comparison">'
                f'<a href="{text(group["browse"])}">{title}</a></section>')
    rows = []
    for slug in group["slugs"]:
        item = by_slug[slug]
        name = text(item["name"])
        if slug == current:
            name += ' <span class="comparison-current" aria-current="page">Current</span>'
        else:
            name = f'<a href="/product/{text(slug)}.html">{name}</a>'
        size = text(format_size(item.get("size")) or "Ask for size")
        size = re.sub(r" (\([^()]+ in\))$", r' <span class="comparison-inches">\1</span>', size)
        moq = text(format_moq(item.get("moq")) or "Contact for order-specific MOQ")
        rows.append(f'            <tr data-product="{text(slug)}"><th scope="row">{name}</th>'
                    f'<td data-label="Size">{size}</td><td data-label="MOQ">{moq}</td></tr>')
    note = f'<p>{text(group["note"])}</p>' if group["note"] else ""
    return "\n".join([
        '<section id="product-comparison" class="product-comparison">',
        f'        <h3 id="comparison-title">{title}</h3>{note}',
        '        <table class="comparison-table" aria-labelledby="comparison-title">',
        '          <thead><tr><th scope="col">Model</th><th scope="col">Size</th>'
        '<th scope="col">MOQ</th></tr></thead>',
        '          <tbody>', *rows, '          </tbody>',
        '        </table>',
        '      </section>',
    ])


# Only migrate the old comparison wrapper. Never match across a table boundary.
COMPARISON_BLOCK = re.compile(
    r'<section id="product-comparison"[^>]*>.*?</section>|'
    r'<div[^>]*>\s*<h3[^>]*>Available Configurations[^<]*</h3>\s*'
    r'<div[^>]*>\s*<table\b[^>]*>(?:(?!</table>).)*</table>\s*</div>\s*</div>',
    re.S,
)


def sync_comparison(source, slug, by_slug):
    group = COMPARISON_BY_SLUG.get(slug)
    matches = list(COMPARISON_BLOCK.finditer(source))
    if len(matches) > 1 or (matches and not group):
        raise ValueError(f"{slug}: ambiguous comparison block or missing group")
    if not matches and ('Available Configurations' in source or 'id="product-comparison"' in source):
        raise ValueError(f"{slug}: unrecognized comparison markup")
    if not group:
        return source
    block = comparison_html(group, slug, by_slug)
    if matches:
        match = matches[0]
        return source[:match.start()] + block + source[match.end():]
    return replace_once(source, r'\s*(<div class="inquiry-box">)',
                        lambda m: "\n      " + block + "\n      " + m[1], slug + " comparison")


def sync_page(source, product, categories):
    category = categories[product["category"]]["name"]
    slug = product["slug"]
    url = f"{SITE}/product/{slug}.html"
    source = re.sub(r'(<h1[^>]*>).*?(</h1>)', lambda m: m[1] + text(product['name']) + m[2], source, count=1, flags=re.DOTALL)
    if text(product['name']) not in re.search(r'<title>(.*?)</title>', source).group(1):
        source = re.sub(r'<title>.*?</title>', lambda m: '<title>' + text(product['name']) + ' Wholesale | KANAPET</title>', source, count=1)
    if text(product['name']) not in re.search(r'<meta property="og:title" content="([^"]*)', source).group(1):
        source = re.sub(r'(<meta property="og:title" content=").*?("\s*/?>)', lambda m: m[1] + text(product['name']) + ' Wholesale | KANAPET' + m[2], source, count=1)
    source = re.sub(r'(/contact\.html\?product=)[^"&]*', lambda m: m[1] + quote(product['name'], safe=''), source)
    source = re.sub(r'(https://wa\.me/8615625986407\?text=)[^"]*', lambda m: m[1] + quote('Hi Kanapet, I am interested in ' + product['name'], safe=''), source)
    accessory_pattern = r'(<h3[^>]*>Included Accessories</h3>\s*<p[^>]*>).*?(</p>)'
    if product.get('accessories'):
        source = re.sub(accessory_pattern, lambda m: m[1] + text(product['accessories']) + m[2], source, flags=re.DOTALL)
    else:
        source = re.sub(r'<div style="margin:20px 0;">\s*<h3[^>]*>Included Accessories</h3>\s*<p[^>]*>.*?</p>\s*</div>', '', source, flags=re.DOTALL)
    label, href = category_link(product, category)
    trail = ('<a href="/">Home</a> / <a href="/products.html">Products</a> / '
             f'<a href="{text(href)}">{text(label)}</a> / ' + text(product['name']))
    source = replace_once(source, r'(<div[^>]*id="breadcrumb"[^>]*>).*?(</div>)',
                          lambda m: m[1] + trail + m[2], slug + ' breadcrumb', re.S)
    source = re.sub(r'(<div class="product-detail-info">\s*<div[^>]*>).*?(</div>)', lambda m: m[1] + text(product.get('display_category', category)) + m[2], source, count=1, flags=re.DOTALL)
    description = meta_description(product, category)
    escaped_description = text(description)
    if product['category'] == 'bird-baths':
        title = text(f"{product['name']} | Wholesale {category} | KANAPET")
        keywords = text(f"{product['name']}, wholesale bird baths, hanging bird bath")
        source = replace_once(source, r'<title>.*?</title>', lambda m: '<title>' + title + '</title>', slug + ' title')
        source = replace_once(source, r'(<meta property="og:title" content=").*?("\s*/?>)', lambda m: m[1] + title + m[2], slug + ' OG title')
        source = re.sub(r'(<meta name="keywords" content=").*?("\s*/?>)', lambda m: m[1] + keywords + m[2], source, count=1)
        source = source.replace('Explore more products in this category', 'Explore other bird supplies')
    if slug in PRIORITY:
        title = PRIORITY[slug] + ' Wholesale | KANAPET'
        source = replace_once(source, r'<title>.*?</title>', lambda m: '<title>' + text(title) + '</title>', slug + ' title')
        source = replace_once(source, r'(<meta property="og:title" content=").*?("\s*/?>)', lambda m: m[1] + text(title) + m[2], slug + ' OG title')
        kind = 'bird' if product['category'] == 'bird-cages' else 'hamster'
        paragraph = ('Compare the door configuration and overall dimensions with other bird cage models. Confirm the required material option and any stand or accessory as separate line items in your quote.' if kind == 'bird' else 'Compare overall dimensions with other transparent and folding hamster cage models. Confirm the included configuration and accessory compatibility before choosing wheels, tunnels or an enclosure.')
        section = '<section id="procurement-guide" style="margin:24px 0;"><h2 style="font-size:20px;">Wholesale ordering guide</h2><p>' + paragraph + '</p><p>Send this model name, order quantity, destination market and any color or packaging requirements. Confirm the final specification, carton arrangement and customization scope with our team.</p><p><a href="/' + kind + '-cages.html">Compare ' + kind + ' cage models</a> · <a href="/oem-odm.html">Explore OEM &amp; ODM services</a> · <a href="/contact.html?product=' + quote(product['name'], safe='') + '">Request a model quote</a></p></section>'
        if product.get('series') == 'hamster-transparent-cage':
            section = '<section id="procurement-guide" style="margin:24px 0;"><h2 style="font-size:20px;">43, 62 and 75: model and version guide</h2>' + transparent_cage_guide(categories['_products']) + '<p>When requesting a quote, specify the model and whether you need openings. For opening versions of the 43 and 62 models, select tunnels and connectors separately or request a bundle. They are not included in the cage package.</p><p><a href="/hamster-cages.html">Compare hamster cage models</a> · <a href="/contact.html?product=' + quote(product['name'], safe='') + '">Request a model quote</a></p></section>'
        if slug == 'hamster-75-cage':
            section = '<section id="procurement-guide" style="margin:24px 0;"><h2 style="font-size:20px;">75 model: one version only</h2><p>The 75 Hamster Transparent Cage is available in one version only, without side openings. It does not support direct tunnel connections.</p><p>When requesting a quote, specify the 75 model, order quantity, destination market and packaging requirements.</p><p><a href="/hamster-cages.html">Compare hamster cage models</a> · <a href="/contact.html?product=' + quote(product['name'], safe='') + '">Request a model quote</a></p></section>'
        if slug == 'hamster-43-cage':
            options = ''.join('<li>' + text(option) + '</li>' for option in product['configuration_options'])
            section = (
                '<section id="procurement-guide" style="margin:24px 0;">'
                '<h2 style="font-size:20px;">43 transparent hamster cage: wholesale ordering guide</h2>'
                '<p>Model 43 measures ' + text(format_size(product.get('size'))) + '. The model number is not an exact width measurement. '
                'The transparent enclosure is PET. Four feet are included; other accessories are sold separately.</p>'
                '<h3>Choose the opening or non-opening version</h3><ul style="padding-left:20px;line-height:1.8;">' + options + '</ul>'
                '<p>' + text(product['expansion_note']) + '</p>'
                '<h3>MOQ and carton packing</h3><p>Catalog MOQ: ' + text(format_moq(product.get('moq'))) + '. '
                'Each carton contains ' + text(product.get('pcs_per_ctn')) + ' cage; carton dimensions are ' + text(format_size(product.get('meas'))) + '. '
                'Confirm the selected version, colors and packaging in your quote.</p>'
                '<h3>Request a quote for model 43</h3><p>Include the opening or non-opening version, quantity, destination market and packaging requirements. '
                'List tunnels and connectors separately, or request an optional accessory bundle.</p>'
                '<p><a href="/contact.html?product=' + quote(product['name'], safe='') + '">Request a 43 cage quote</a> · '
                '<a href="/hamster-cages.html">Compare wholesale hamster cage models</a> · '
                '<a href="/hamster-supplies.html">Browse matching accessories</a> · '
                '<a href="/oem-odm.html">Discuss OEM &amp; ODM requirements</a></p></section>'
            )
            source = re.sub(
                r'(<h3[^>]*>Included Accessories</h3>\s*<p[^>]*>).*?(</p>)',
                lambda m: m[1] + 'Confirm the included parts for your selected version in the quote. Tunnels and connectors are ordered separately or as an optional bundle.' + m[2],
                source, count=1, flags=re.S,
            )
        source = re.sub(r'<section id="procurement-guide".*?</section>', '', source, flags=re.S)
        source = re.sub(r'(<table class="spec-table">.*?</table>)', lambda m: m[0] + section, source, count=1, flags=re.S)
        # Replace the generic feature list with facts already approved in the catalog.
        facts = ['Product dimensions: ' + format_size(product.get('size')), 'Materials: ' + product.get('material', 'Confirm with our team'), 'MOQ: ' + format_moq(product.get('moq')), 'Confirm colors, packaging and accessory configuration when requesting a quote.']
        if not product.get('features'):
            source = re.sub(r'(<h3[^>]*>Key Features</h3>\s*<ul[^>]*>).*?(</ul>)', lambda m: m[1] + ''.join('<li>' + text(f) + '</li>' for f in facts) + m[2], source, count=1, flags=re.S)

    source = replace_once(
        source,
        r'(<meta name="description" content=").*?("\s*/?>)',
        lambda match: match.group(1) + escaped_description + match.group(2),
        f"{slug} meta description",
    )
    source = replace_once(
        source,
        r'(<meta property="og:description" content=").*?("\s*/?>)',
        lambda match: match.group(1) + escaped_description + match.group(2),
        f"{slug} og description",
    )
    source = replace_once(
        source,
        r'(<link rel="canonical" href=").*?("\s*/?>)',
        lambda match: match.group(1) + url + match.group(2),
        f"{slug} canonical",
    )
    source = replace_once(
        source,
        r'(<meta property="og:url" content=").*?("\s*/?>)',
        lambda match: match.group(1) + url + match.group(2),
        f"{slug} og url",
    )
    main_image = product["image"].lstrip("/")
    source = replace_once(
        source,
        r'(<meta property="og:image" content=").*?("\s*/?>)',
        lambda match: match.group(1) + f"{SITE}/{main_image}" + match.group(2),
        f"{slug} og image",
    )
    source = replace_once(
        source,
        r'(<img id="product-main-image" src=").*?(" alt=").*?("\s+class=)',
        lambda match: (match.group(1) + "/" + text(main_image) + match.group(2) +
                       text(product["name"]) + match.group(3)),
        f"{slug} main image",
    )
    source = replace_once(
        source,
        r'(<div class="product-main-image-wrap">.*?</div>\s*</div>)\s*'
        r'(?:<div class="product-thumbnails">.*?</div>\s*)?'
        r'<div style="margin-top:8px;font-size:12px;color:var\(--text-light\);text-align:center;">.*?</div>',
        lambda match: match.group(1) + "\n" + gallery_html(product),
        f"{slug} gallery",
        re.DOTALL,
    )
    source = replace_once(
        source,
        r'(<script[^>]*id="product-jsonld"[^>]*>).*?(</script>)',
        lambda match: match.group(1) + compact_json(product_schema(product, category)) + match.group(2),
        f"{slug} product schema",
        re.DOTALL,
    )
    source = replace_once(
        source,
        r'(<script[^>]*id="breadcrumb-jsonld"[^>]*>).*?(</script>)',
        lambda match: match.group(1) + compact_json(breadcrumb_schema(product, category)) + match.group(2),
        f"{slug} breadcrumb schema",
        re.DOTALL,
    )
    source = replace_once(
        source,
        r'(<div class="product-sku">SKU:\s*).*?(\s*\|\s*OEM/ODM Available</div>)',
        lambda match: match.group(1) + text(product.get("sku") or product["id"].upper()) + match.group(2),
        f"{slug} SKU",
    )
    source = replace_once(
        source,
        r'(<table class="spec-table">).*?(</table>)',
        lambda match: match.group(1) + "\n" + specs_html(product) + "\n      " + match.group(2),
        f"{slug} primary spec table",
        re.DOTALL,
    )
    if product.get('colors'):
        swatch_html = swatches(product)
        for index, color in enumerate(product['colors']):
            marker = 'data-color="' + text(color) + '"'
            attrs = ' onclick="switchProductColor(\'' + product['id'] + '\', \'' + color + '\')" role="button" tabindex="0" onkeydown="if(event.key===\'Enter\'||event.key===\' \'){event.preventDefault();this.click();}"'
            swatch_html = swatch_html.replace(marker, marker + attrs, 1)
        source = re.sub(r'<div class="color-swatches">.*?</div>', lambda m: swatch_html, source, count=1, flags=re.DOTALL)
    for index, option in enumerate(product.get('material_options', [])):
        pattern = r'(<button[^>]*onclick="switchProductMaterial\(\'' + re.escape(product['id']) + r'\', ' + str(index) + r'\)"[^>]*>).*?(</button>)'
        source = re.sub(pattern, lambda m: m[1] + text(option['name']) + m[2], source)
    if product.get('image_variants'):
        source = re.sub(r'<div id="product-image-options">.*?</p></div>\n?', '', source, flags=re.DOTALL)
        source = re.sub(r'<div class="product-colors">.*?</div>\s*</div>', '', source, flags=re.DOTALL)
        source = replace_once(source, r'(<table class="spec-table">)', lambda m: image_variant_controls(product) + '\n' + m[1], slug + ' image selectors')
    material = product.get("material") or "Material specifications available on request."
    source = re.sub(
        r'(<h3[^>]*>Materials</h3>\s*<p[^>]*>).*?(</p>)',
        lambda match: match.group(1) + text(material) + match.group(2),
        source,
        count=1, flags=re.DOTALL,
    )
    if not product.get("material"):
        source = re.sub(r'<div style="margin:20px 0;">\s*<h3[^>]*>Materials</h3>\s*<p[^>]*>.*?</p>\s*</div>', "", source, flags=re.DOTALL)
    source = source.replace(
        "Made from food-grade, pet-safe materials",
        "Designed for routine installation, use and cleaning",
    )
    if product.get("features"):
        source = replace_once(
            source,
            r'(<h3[^>]*>Key Features</h3>\s*<ul[^>]*>).*?(</ul>)',
            lambda match: match.group(1) + "\n" + features_html(product) + "\n      " + match.group(2),
            f"{slug} features",
            re.DOTALL,
        )

    for variant in categories["_products"]:
        # Related-product and accessory cards are prerendered into many pages.
        # Keep their image paths aligned when a product image is replaced or renamed.
        variant_name = re.escape(text(variant["name"]))
        variant_image = "/" + text(variant["image"].lstrip("/"))
        image_pattern = r'(<img src=")[^"]*(" alt="' + variant_name + r'")'
        source = re.sub(
            image_pattern,
            lambda match: match.group(1) + variant_image + match.group(2),
            source,
        )
    by_slug = {item['slug']: item for item in categories['_products']}
    source = sync_comparison(source, slug, by_slug)
    # Regenerate independently of the same-model configuration table.
    source = re.sub(r'\n *<nav class="model-links"[^>]*>.*?</nav>', '', source, flags=re.S)
    links = model_links(product, by_slug)
    if links:
        # Keep the quotation path before extra browsing choices, even on mobile.
        after_info = r'<div class="inquiry-box">(?:(?!</section>).)*?</div>\s*</div>\s*</div>'
        source = replace_once(source, after_info, lambda m: m[0] + '\n    ' + links,
                              slug + ' ordering links', re.S)

    def refresh_related_card(match):
        card = match.group()
        linked = re.search(r"/product/([^'\"]+)\.html", card)
        related = by_slug.get(linked[1]) if linked else None
        if not related:
            return card
        card = re.sub(r'(<h3[^>]*>).*?(</h3>)', lambda m: m[1] + text(related['name']) + m[2], card, count=1)
        card = re.sub(r'(<img[^>]*src=")[^"]*("[^>]*alt=")[^"]*(")', lambda m: m[1] + '/' + text(related['image']) + m[2] + text(related['name']) + m[3], card, count=1)
        card = re.sub(r'(<p class="related-product-size">).*?(</p>)', lambda m: m[1] + text(format_size(related.get('size'))) + m[2], card, count=1)
        return card
    source = re.sub(r'<div class="related-product-card"[^>]*>.*?<div class="related-product-info">.*?</div>\s*</div>', refresh_related_card, source, flags=re.DOTALL)
    source = "\n".join(line.rstrip() for line in source.split("\n"))
    return source


COLOR_MAP = {
    'light green': '#9bdcd2', 'light blue': '#79d2e5', 'dark blue': '#2369b5',
    "green": "#7cb342", "blue": "#4a90d9", "yellow": "#ffd54f",
    "white": "#fff", "black": "#222", "pink": "#f48fb1", "grey": "#999",
    "gray": "#999", "purple": "#9c6ade", "orange": "#f5a623", "red": "#e55",
}


def swatches(product):
    colors = product.get("colors") or []
    if not colors:
        return ""
    spans = []
    for color in colors:
        key = color.lower()
        special = " transparent" if key == "transparent" else ""
        style = "cursor:pointer;" if special else f"background-color:{(product.get('color_swatches') or {}).get(color, COLOR_MAP.get(key, '#ddd'))};cursor:pointer;"
        spans.append(
            f'<span class="color-swatch{special}" style="{style}" title="{text(color)}" data-color="{text(color)}"></span>'
        )
    if len(colors) > 1:
        spans.append(f'<span class="color-swatch-label">{len(colors)} colors</span>')
    return '<div class="color-swatches">' + "".join(spans) + "</div>"


def catalog_products(products):
    """Select the main catalog in source order. Detail and supply pages keep their own scopes."""
    return [p for p in products if p.get("accessory_type") != "dedicated"]


def catalog_cards(products, categories):
    """Render the exact selection supplied by the calling page."""
    cards = []
    for product in products:
        slug = product["slug"]
        size = format_size(product.get("size"))
        moq = format_moq(product.get("moq"))
        cards.append(f'''      <div class="product-card" data-cat="{text(product['category'])}">
        <a href="/product/{slug}.html" class="product-img-link">
          <div class="product-img">
            <img src="/{text(product['image'].lstrip('/'))}" alt="{text(product['name'])}" width="800" height="800" loading="lazy" decoding="async" onerror="this.style.display='none';this.nextElementSibling.style.display='flex'">
            <div class="placeholder" style="display:none;align-items:center;justify-content:center;width:100%;height:100%;font-size:48px;color:var(--primary-light);opacity:0.3;">📦</div>
          </div>
        </a>
        <div class="product-info">
          <a href="/product/{slug}.html" class="product-name-link"><h3>{text(product['name'])}</h3></a>
          {f'<div class="product-meta">{text(size)}</div>' if size else ''}
          <div class="product-meta">{text(categories[product['category']]['name'])}</div>
          {swatches(product)}
          <div class="product-moq">{f'MOQ: {text(moq)}' if moq else 'Contact for MOQ'}</div>
          <a href="/product/{slug}.html" class="btn btn-primary">Request Quote</a>
        </div>
      </div>''')
    return "\n".join(line.rstrip() for line in "\n".join(cards).splitlines())


def product_count(count):
    return f"{count} product{'' if count == 1 else 's'}"


def sync_catalog(source, listed, categories):
    """The heading, structured list and no-script cards describe the same products."""
    def schema(match):
        page = json.loads(match[1])
        if page.get("@type") != "CollectionPage" or page.get("url") != SITE + "/products.html":
            raise ValueError("Expected the main product collection")
        # Remove the old category summary from the CollectionPage itself.
        page.pop("numberOfItems", None)
        page.pop("itemListElement", None)
        page["mainEntity"] = {
            "@type": "ItemList",
            "numberOfItems": len(listed),
            "itemListElement": [
                {"@type": "ListItem", "position": pos, "name": p["name"],
                 "url": f"{SITE}/product/{p['slug']}.html"}
                for pos, p in enumerate(listed, 1)
            ],
        }
        payload = compact_json(page).replace("<", r"\u003c")
        return f'<script type="application/ld+json" id="catalog-schema">{payload}</script>'

    source = replace_once(
        source, r'<script type="application/ld\+json"(?: id="catalog-schema")?>(.*?)</script>',
        schema, "catalog structured data", re.DOTALL,
    )
    source = replace_once(
        source, r'(<span id="catalog-count">)[^<]*(</span>)',
        lambda m: m[1] + product_count(len(listed)) + m[2], "catalog count",
    )
    pattern = r'(<div class="products-grid" id="all-products" data-prerendered="1">).*?(\n    </div>\n  </div>\n</section>\n\n<section class="cta-banner">)'
    return replace_once(
        source, pattern,
        lambda m: m[1] + "\n" + catalog_cards(listed, categories) + m[2],
        "product catalog grid", re.DOTALL,
    )


def sync_catalog_stat(source, count):
    return replace_once(
        source,
        r'<div class="stat-num"(?: id="catalog-total")?>[^<]*</div>'
        r'<div class="stat-label">(?:SKUs — Bird, Hamster & Small Pet Products|Products in Our Catalog)</div>',
        f'<div class="stat-num" id="catalog-total">{count}</div><div class="stat-label">Products in Our Catalog</div>',
        "homepage catalog total",
    )


def sync_catalog_cta(source, count):
    return replace_once(
        source, r'(<h2>Browse Our Full Catalog</h2>\s*<p>)[^<]*(</p>)',
        lambda m: m[1] + product_count(count) + " for birds, hamsters and other small pets." + m[2],
        "product catalog call to action",
    )


CATEGORY_INTROS = {
    "bird-cages": "Premium bird cages in transparent, wire and stainless steel options — 650, 490, 470 and 400 series.",
    "bird-accessories": "Nesting boxes, feeders, water bottles, perches and more.",
    "bird-baths": "Hanging bird baths for wholesale buyers.",
    "bird-travel": "Compact travel cages for birds — 23cm to 42cm, multi-color options.",
    "smart-pet-products": "Smart feeders and water dispensers for modern pet care.",
    "hamster-cages": "Transparent PET hamster cages and folding cage models. Compare model-specific dimensions, materials and ordering details on the linked product pages.",
    "hamster-accessories": "Running wheels, tunnels, sand baths, platforms and feeding cups.",
    "other-small-pets": "Rabbit cages, cat litter boxes and feeders, turtle tanks and supplies for other small animals.",
}


def llms_catalog(products, categories):
    lines = ["## Product catalog", ""]
    for category_id, category in categories.items():
        lines.extend([f"### {category['name']}", f"- {CATEGORY_INTROS.get(category_id, 'Wholesale products for OEM/ODM buyers.')}" ])
        for product in products:
            if product["category"] != category_id:
                continue
            facts = []
            size = format_size(product.get("size"))
            if size:
                facts.append("size " + size)
            moq = format_moq(product.get("moq"))
            facts.append("MOQ " + (moq or "contact for order-specific quantity"))
            if product.get("material"):
                facts.append(product["material"])
            if product["category"] == "bird-baths":
                facts.append("available wholesale without a cage purchase")
            lines.append(
                f"- [{product['name']}]({SITE}/product/{product['slug']}.html) — " + ", ".join(facts)
            )
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def build_outputs():
    products = json.loads((PUBLIC / "data/products.json").read_text(encoding="utf-8"))
    categories = json.loads((PUBLIC / "data/categories.json").read_text(encoding="utf-8"))
    slugs = {p["slug"] for p in products}
    if len(slugs) != len(products) or not COMPARISON_BY_SLUG.keys() <= slugs:
        raise ValueError(f"Duplicate product or missing comparison targets: {sorted(COMPARISON_BY_SLUG.keys() - slugs)}")
    for group in COMPARISONS:
        if "browse" in group and not (PUBLIC / group["browse"].lstrip("/")).is_file():
            raise ValueError(f"Missing catalog page: {group['browse']}")
    categories_for_pages = dict(categories)
    categories_for_pages["_products"] = products
    outputs = {}
    listed = catalog_products(products)
    home = PUBLIC / "index.html"
    outputs[home] = sync_catalog_stat(home.read_text(encoding="utf-8"), len(listed))
    for product in products:
        path = PUBLIC / "product" / f"{product['slug']}.html"
        page = sync_page(path.read_text(encoding="utf-8"), product, categories_for_pages)
        page = sync_catalog_cta(page, len(listed))
        outputs[path] = rewrite_legacy_asset_references(
            rewrite_legacy_product_references(page, products)
        )

    # The legacy local detail renderer needs the same display groups. Keep this
    # small payload on product.html only, separate from the product data.
    legacy_path = PUBLIC / "product.html"
    legacy = sync_catalog_cta(legacy_path.read_text(encoding="utf-8"), len(listed))
    by_slug = {p['slug']: p for p in products}
    navigation = {
        p['slug']: [*category_link(p, categories[p['category']]['name']), model_links(p, by_slug)]
        for p in products
    }
    nav_json = compact_json(navigation).replace('<', r'\u003c')
    legacy = re.sub(r'<script type="application/json" id="product-navigation">[^<]*</script>\s*', '', legacy)
    payload = compact_json(COMPARISONS).replace("<", r"\u003c")
    outputs[legacy_path] = replace_once(
        legacy,
        r'(?:<script type="application/json" id="product-comparison-groups">[^<]*</script>\s*)?'
        r'(?=<script src="js/data\.js[?"])',
        lambda m: ('<script type="application/json" id="product-navigation">' + nav_json + '</script>\n'
                   '<script type="application/json" id="product-comparison-groups">' + payload + '</script>\n'),
        "legacy comparison groups",
    )

    products_path = PUBLIC / "products.html"
    outputs[products_path] = sync_catalog(products_path.read_text(encoding="utf-8"), listed, categories)

    # All generated collections and Insights reuse either products.html or the homepage.
    links = footer_links(outputs[products_path])
    for path in [*outputs, *(PUBLIC / name for name in ('contact.html', 'factory.html', 'oem-odm.html', 'privacy.html'))]:
        source = outputs[path] if path in outputs else path.read_text(encoding='utf-8')
        outputs[path] = sync_footer(source, links)

    llms_path = PUBLIC / "llms.txt"
    source = llms_path.read_text(encoding="utf-8")
    prefix = source.split("## Product catalog", 1)[0]
    outputs[llms_path] = prefix + llms_catalog(products, categories)

    sitemap_path = PUBLIC / "sitemap.xml"
    outputs[sitemap_path] = rewrite_legacy_product_references(
        sitemap_path.read_text(encoding="utf-8"), products
    )
    return outputs


def patch_for(path, old, new):
    rel = path.relative_to(ROOT).as_posix()
    diff = list(difflib.unified_diff(
        old.splitlines(keepends=True), new.splitlines(keepends=True),
        fromfile=rel, tofile=rel, n=3,
    ))
    return "*** Update File: " + rel + "\n" + "".join(diff[2:])


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="report drift without writing")
    parser.add_argument("--patch", action="store_true", help="print an apply_patch-compatible patch")
    args = parser.parse_args()
    outputs = build_outputs()
    changed = [(path, path.read_text(encoding="utf-8"), new) for path, new in outputs.items()
               if path.read_text(encoding="utf-8") != new]
    if args.patch:
        print("*** Begin Patch")
        for path, old, new in changed:
            print(patch_for(path, old, new), end="")
        print("*** End Patch")
    elif args.check:
        for path, _, _ in changed:
            print(path.relative_to(ROOT).as_posix())
        if changed:
            print(f"Product output drift: {len(changed)} file(s)", file=sys.stderr)
            return 1
    else:
        for path, _, new in changed:
            path.write_text(new, encoding="utf-8")
            print(path.relative_to(ROOT).as_posix())
        print(f"Synchronized {len(changed)} file(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

