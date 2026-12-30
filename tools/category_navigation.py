"""Collection, breadcrumb and purchase links shared by static and legacy pages."""
from html import escape
import re

# A collection is a valid parent only if the item actually occurs in its grid.
COLLECTIONS = {
    'bird-cages': '/bird-cages.html',
    'bird-accessories': '/bird-supplies.html',
    'bird-baths': '/bird-supplies.html#bird-baths',
    'hamster-cages': '/hamster-cages.html',
    'hamster-accessories': '/hamster-supplies.html',
}
SMALL_PET_COLLECTIONS = {
    'rabbit-guinea-pig-cages': ('Rabbit & Guinea Pig Cages', ('rabbit-650-cage', 'guinea-pig-650-cage')),
    'cat-products': ('Cat Products', ('cat-litter-box-75', 'cat-feeder-automatic')),
    'turtle-tanks': ('Turtle Tanks', ('turtle-tank',)),
}
GROUP_FILTERS = {'hay-rack': 'rabbits-guinea-pigs', 'hamster-70-reptile-fine-mesh': 'reptile'}


def category_link(product, default_label):
    slug = product['slug']
    for page, (label, members) in SMALL_PET_COLLECTIONS.items():
        if slug in members:
            return label, '/' + page + '.html'
    label = product.get('display_category') or default_label
    if slug in GROUP_FILTERS:
        return label, '/products.html?group=' + GROUP_FILTERS[slug]
    key = product['category']
    return label, COLLECTIONS.get(key, '/products.html?cat=' + key)


def footer_links(catalog):
    """Keep the product column identical to the public catalog navigation."""
    hero = re.search(r'<nav class="catalog-hero-links"[^>]*>(.*?)</nav>', catalog, re.S)
    links = re.findall(r'<a href="/?([a-z-]+\.html)">([^<>]+)</a>', hero[1])
    expected = {p.partition('#')[0].lstrip('/') for p in COLLECTIONS.values()}
    expected.update(k + '.html' for k in SMALL_PET_COLLECTIONS)
    if {url for url, _ in links} != expected or len(links) != len(expected):
        raise ValueError('Review catalog collection links before updating footers')
    return '\n'.join(f'          <li><a href="/{url}">{label}</a></li>' for url, label in links)


def sync_footer(source, links):
    pattern = r'(<footer>.*?<div class="footer-col">\s*<h2>Products</h2>\s*<ul>).*?(</ul>)'
    source, count = re.subn(pattern, lambda m: m[1] + '\n' + links + '\n        ' + m[2],
                            source, count=1, flags=re.S)
    if not count:
        raise ValueError('Missing Products column in footer')
    return source


# Explicitly separate the three standard door heights from the same-height
# configuration tables. These links do not imply interchangeable parts.
STANDARD_490 = {
    'bird-490-transparent-door-single': 'Single layer',
    'bird-490-double-transparent-door': 'Double layer',
    'bird-490-triple-standard': 'Three layers',
}
MOUNT = 'hamster-multifunction-wall-mount'
CASTER = 'hamster-wheel-adapter'
GRILLE = 'hamster-70-bottom-mesh'
TUBES = {'hamster-pipe-set-43', 'hamster-pipe-set-62'}
TRANSPARENT = ('hamster-43-cage', 'hamster-62-cage', 'hamster-75-cage')


def model_links(product, catalog):
    """Only use named models in the published notes or compatible_with list."""
    slug = product['slug']

    def panel(title, note, links):
        rows = []
        for target, label, hint in links:
            photo = ''
            if target.startswith('/'):
                url = target
            else:
                item = catalog[target]
                url = '/product/' + item['slug'] + '.html'
                label = label or item['name']
                src = item.get('image', '').lstrip('/')
                if src and not src.endswith('product-photo-pending.svg'):
                    photo = (f'<img src="/{escape(src)}" alt="{escape(item["name"])}" '
                             'aria-hidden="true" width="64" height="64" '
                             'loading="lazy" decoding="async">')
            detail = f'<small>{escape(hint)}</small>' if hint else ''
            rows.append(f'<a href="{escape(url)}">{photo}<span>{escape(label)}{detail}</span>'
                        '<span aria-hidden="true">→</span></a>')
        if not rows:
            raise ValueError(f'Missing model links for {slug}')
        description = f'<p>{escape(note)}</p>' if note else ''
        return ('<nav class="model-links" aria-labelledby="model-links-title">'
                f'<h2 id="model-links-title">{escape(title)}</h2>{description}'
                '<div>' + ''.join(rows) + '</div></nav>')

    if slug in STANDARD_490:
        return panel('Other 490 transparent-door models', '', [
            (key, label, '') for key, label in STANDARD_490.items() if key != slug
        ])

    if slug == 'travel-feeding-set':
        models = product.get('compatible_with', [])
        if set(models) != {'bird-travel-23', 'bird-travel-26', 'bird-travel-30'} or len(models) != 3:
            raise ValueError('Review travel feeding set compatibility before updating links')
        return panel('Travel cages for this feeding set', '', [(key, None, '') for key in models])

    if product['category'] not in ('hamster-cages', 'hamster-accessories'):
        return ''

    if slug == 'hamster-external-enclosure':
        return panel('Explore hamster supplies', 'Confirm the mounting requirements for your enclosure.',
                     [('/hamster-supplies.html', 'Browse hamster supplies', '')])

    if slug not in TRANSPARENT and slug not in (CASTER, GRILLE, MOUNT, *TUBES) and product.get('series') != 'hamster-70-folding':
        return ''

    # The bracket's approved fit is documented in its Notes, not in a universal flag.
    if 'Compatible with 43, 62 and 75 cages' not in catalog[MOUNT].get('notes', ''):
        raise ValueError('Review mounting bracket model list')
    fits = {key: catalog[key]['compatible_with'] for key in (CASTER, GRILLE, *sorted(TUBES))}
    fits[MOUNT] = TRANSPARENT
    if slug in fits:
        if slug in TUBES:
            note = 'Choose the version with side openings. Order the cage and tube set separately.'
        elif slug == CASTER:
            note = 'Select the caster adapters with your cage order.'
        elif slug == GRILLE:
            versions = {'hamster-70-folding-low': ('70 × 43 × 34', 'Height: 34 cm'),
                        'hamster-70-folding-high': ('70 × 43 × 39.5', 'Height: 39.5 cm')}
            if set(fits[slug]) != set(versions) or any(
                catalog[k]['size'] != dims or 'Standard mesh top' not in catalog[k].get('notes', '')
                for k, (dims, _) in versions.items()
            ):
                raise ValueError('Review cage height and mesh top before changing the bottom grille guide')
            note = ('Both 70 folding cages come with a mesh top. '
                    'The bottom grille is optional. Add it to your cage order if needed.')
            return panel('Matching cage models', note, [(key, None, versions[key][1]) for key in fits[slug]])
        else:
            note = 'For mounting a running wheel or water bottle. Confirm the attachment dimensions before ordering.'
        return panel('Matching cage models', note, [(key, None, '') for key in fits[slug]])

    items = []
    for key, models in fits.items():
        if slug not in models:
            continue
        if key in TUBES:
            if not any(option.startswith('With side openings') for option in product.get('configuration_options', [])):
                raise ValueError(f'Review tube connection for {slug}')
            items.insert(0, (key, None, 'For the side-opening version · Sold separately'))
        elif key == MOUNT:
            items.append((key, None, 'For a running wheel or water bottle'))
        elif key == CASTER:
            items.append((key, None, 'For cage casters · Select with your cage order'))
        elif key == GRILLE:
            items.append((key, None, 'Separate grille · Select with your cage order'))
    for part in catalog.values():
        if part['slug'].startswith('hamster-shelf-') and slug in part.get('compatible_with', []):
            items.append((part['slug'], None, ''))
    if slug in TRANSPARENT:
        number = slug.split('-')[1]
        note = ('Model 75 has no side openings for tunnels.' if number == '75' else
                'Choose the version with side openings if you plan to add a tube set.')
        return panel('Options for model ' + number, note, items)
    return panel('Options for the 70 folding cage', '', items)
