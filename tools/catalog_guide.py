"""Data-driven buyer information for every product outside the original detailed guides."""
from pathlib import Path
from string import Formatter
from locale_sync import read_json
from sync_product_output import format_moq, format_size

LABELS = read_json(Path(__file__).resolve().parents[1] / 'content/i18n/catalog-guide.json')
FIELDS = {'title':('name',), 'item':('name',), 'size':('size',), 'minimum':('moq',),
          'order':('order',), 'packed':(), 'attachment':(), 'connection':(), 'missing':(),
          'sizes':(), 'terms':(), 'stand':(), 'purchase':(), 'colors':(), 'rings':(),
          'baths':(), 'opening':(), 'contact':(), 'tube':(), 'custom':(), 'wire':(), 'wireAnswer':()}

def copy_groups(languages):
    if set(LABELS) != set(languages):
        raise ValueError('All languages must have product guide templates')
    for code, entries in LABELS.items():
        if set(entries) != set(FIELDS):
            raise ValueError(f'{code} catalog guide keys: {set(entries)^set(FIELDS)}')
        for key, value in entries.items():
            variables = tuple(f for _,f,_,_ in Formatter().parse(value) if f is not None)
            if not value.strip() or variables != FIELDS[key] or (code!='en' and key not in ('item','order') and value == LABELS['en'][key]):
                raise ValueError(f'{code} invalid catalog guide template {key}')
    return {'catalog.'+key:{c:LABELS[c][key] for c in languages} for key in FIELDS}

def compact_size(product):
    return format_size(product.get('size')).split(' (')[0]

def catalog_copy(product, code, language):
    """Do not infer dimensions from model numbers, or minimums from carton quantities."""
    t = LABELS[code]
    label = language.label if language else str
    name = label(product['name'])
    slug = product['slug']
    size = compact_size(product)
    minimum = format_moq(product.get('moq'))
    pieces = [t['item'].format(name=name)]
    if size:
        if size.startswith('Length ') and code in ('en','es','it'):
            pieces.append(t['item'].format(name=label(size)))
        else:
            pieces.append(t['size'].format(size=label(size)))
    if not minimum:
        pieces.append(t['tube'] if slug in ('hamster-tube-anti-chew-ring','hamster-pipe-joint') else t['contact'])
    elif minimum == 'Contact us':
        pieces.append(t['contact'])
    elif minimum in ('Selected with cage order','No fixed MOQ; selected with cage order') or 'sets per color;' in minimum:
        pieces.append(t['order'].format(order=label(minimum).rstrip('.。')))
    else:
        pieces.append(t['minimum'].format(moq=label(minimum)))
    if product['category']=='bird-baths':
        pieces.append(t['baths'])
    elif (slug in ('hamster-43-cage','hamster-62-cage') and
          product.get('material')=='PET' and product.get('expansion_note') and
          'Without side openings' in product.get('configuration_options', [])):
        pieces.append(t['opening'])
    elif slug=='bird-seed-huller' and product.get('notes'):
        pieces.append(label(product['notes']))
    elif not size and product.get('fit_note'):
        pieces.append(label(product['fit_note'] + (' Sold separately.' if product.get('sold_separately') else '')))
    summary = ('' if code in ('ja','zh') else ' ').join(pieces)
    first = summary
    if not size:
        first += ('' if code in ('ja','zh') else ' ') + t['missing']
    if not size and not product.get('fit_note'):
        summary = first
    pairs = [(t['sizes'] if size else t['terms'],first)]
    # Specific compatibility and installation restrictions take priority over generic packing notes.
    if product.get('expansion_note'):
        restriction = label(product['expansion_note'])
        pairs.append((t['connection'],restriction))
        if slug=='hamster-75-cage' and product.get('configuration_options')==['Without side openings only']:
            summary += ('' if code in ('ja','zh') else ' ') + restriction
    elif product.get('fit_note'):
        text = product['fit_note'] + (' Sold separately.' if product.get('sold_separately') else '')
        if text and label(text) not in summary:
            pairs.append((t['attachment'],label(text)))
        elif slug=='travel-feeding-set' and product.get('notes'):
            pairs.append((t['packed'],label(product['notes'])))
    elif product.get('notes'):
        note=product['notes']
        if slug in ('bird-400-frame','bird-470-frame') and note=='Each cage is individually packaged. Custom packaging available upon request. Contact us for details.':
            answer=t['stand']
        else:
            answer=label(note)
        if slug in ('hamster-tube-anti-chew-ring','hamster-pipe-joint'):
            question=t['rings']
        elif slug=='bird-travel-42':
            question=t['wire']
            # The first answer already gives the minimum order per color.
            if not answer.startswith(t['wireAnswer'].rstrip('.。')):
                raise ValueError(f'{code} 42 travel cage answer differs from the confirmed note')
            answer=t['wireAnswer']
        elif note=='Colors can be customized.':
            question=t['custom']
        elif slug in ('bird-400-wire','bird-470-wire','hamster-multifunction-wall-mount','bird-seed-huller'):
            question=t['colors'] if slug in ('hamster-multifunction-wall-mount','bird-seed-huller') else t['purchase']
        else:
            question=t['packed']
        if answer and answer not in summary:
            pairs.append((question,answer))
    return t['title'].format(name=name), summary, pairs
