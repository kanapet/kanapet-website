"""Offline regression cases for the shared five-language build. No store writes."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import build_release
from build_bilingual import LANG, PILOT, Translator
from locale_sync import (POLICY, business_id, check_copy, check_guide, check_language_css,
                         check_pending, check_scope, compare_specs, digest, read_json)
from localized_guide import COPY


class LocaleSyncTests(unittest.TestCase):
    def test_invalid_json_copy(self):
        with TemporaryDirectory() as folder:
            path = Path(folder, 'example.json')
            path.write_text('{"a":"first","a":"last"}')
            with self.assertRaisesRegex(ValueError, 'duplicate key'):
                read_json(path)

    def test_incomplete_and_untranslated_copy(self):
        for phrase in ['', 'Compare the wholesale sizes']:
            with self.subTest(phrase=phrase), self.assertRaises(ValueError):
                Translator({'ui':{'Compare the wholesale sizes':phrase}}, set(), [], 'it', set())

    def test_simple_vs_conditional_quantity(self):
        t = Translator({'catalog':{'MOQ: 100 pcs':'Pedido mínimo de 100 unidades'},
                        'navigation':{},'ui':{'100 pcs':'100 unidades'}}, set(), [], 'es', set())
        self.assertEqual(t.label('137 pcs'), '137 unidades')
        self.assertEqual(t.label('MOQ: 137 pcs'), 'Pedido mínimo de 137 unidades')
        t.label('MOQ: 137 pcs per carton')
        self.assertIn('MOQ: 137 pcs per carton', t.missing)

    def test_all_languages_and_template_slots(self):
        check_guide(COPY, LANG)
        for key in LANG:
            with self.subTest(language=key):
                probe = deepcopy(COPY)
                probe[key]['size_a'] = probe[key]['size_a'].replace('{moq}', '')
                with self.assertRaises(ValueError):
                    check_guide(probe, LANG)
        with self.assertRaises(ValueError):
            check_guide({k:v for k,v in COPY.items() if k != 'ja'}, LANG)

    def test_stale_independent_text(self):
        data = {key:'original-' + key for key in LANG}
        reviewed = {'guide.order_a':digest(data)}
        check_copy({'guide.order_a':data}, reviewed)
        for code in LANG:
            with self.subTest(language=code), self.assertRaisesRegex(ValueError, 'guide.order_a'):
                check_copy({'guide.order_a':{**data, code:'changed'}}, reviewed)

    def test_expanded_pages_cannot_revert_to_bilingual(self):
        for path in ('/product/bird-travel-42.html', '/privacy.html', '/insights/'):
            remaining = [p for p in PILOT if p != path]
            with self.subTest(path=path), self.assertRaisesRegex(ValueError, 'requires all five'):
                check_scope(set(PILOT), remaining)

    def test_catalog_templates_must_have_all_five_languages_and_variables(self):
        import catalog_guide as cg
        cg.copy_groups(LANG)
        for code in LANG:
            with self.subTest(language=code):
                templates = deepcopy(cg.LABELS)
                del templates[code]
                with patch.object(cg,'LABELS',templates), self.assertRaisesRegex(ValueError,'All languages'):
                    cg.copy_groups(LANG)
                templates = deepcopy(cg.LABELS)
                templates[code]['size'] = 'placeholder'
                with patch.object(cg,'LABELS',templates), self.assertRaisesRegex(ValueError,'invalid catalog'):
                    cg.copy_groups(LANG)

    def test_unknown_size_is_not_inferred_from_model_or_carton(self):
        from catalog_guide import catalog_copy
        product = dict(slug='example', name='Model 250', category='accessories',
                       meas='35 × 25 × 20 cm', pcs_per_ctn=500)
        title, desc, pairs = catalog_copy(product, 'en', None)
        self.assertIn('Model 250', title)
        self.assertNotIn('500', desc)
        self.assertNotIn('35', desc)
        self.assertIn('confirm dimensions', pairs[0][1])
        self.assertIn('Ask KANAPET', desc)

    def test_structured_options_and_expansion_use_localized_facts(self):
        t = Translator({'catalog':{'Available versions':'可选版本','A mount':'A 型固定件','B mount':'B 型固定件',
                                  'Tunnel expansion':'隧道扩展','No openings; no tunnels.':'无侧孔，无法接管道。'},
                        'navigation':{},'ui':{}},set(),[],'zh',set())
        for name,value,expected in [('Available versions','A mount; B mount','A 型固定件 / B 型固定件'),
                                    ('Tunnel expansion','No openings; no tunnels.','无侧孔，无法接管道。')]:
            prop=t.schema({'@type':'PropertyValue','name':name,'value':value})
            self.assertEqual(prop['value'],expected)
            self.assertNotEqual(prop['name'],name)
        self.assertFalse(t.missing)

    def test_new_page_needs_all_languages(self):
        existing = set(PILOT) | set(POLICY['bilingualBaseline'])
        check_scope(existing, PILOT)
        with self.assertRaisesRegex(ValueError, 'New pages require five'):
            check_scope(existing | {'/new-sync-test.html'}, PILOT)

    def test_business_edits_not_shared_styles_require_promotion(self):
        path = '/product/example.html'
        source = '<head><title>Test</title><link href="/style.css?v=1"></head><body>Original</body>'
        product = {'size':'21 cm'}
        old = business_id(source, '原文', product)
        def check(en=source, zh='原文', facts=product):
            check_pending({path}, (), lambda code,_: en if code=='en' else zh, {'example':facts})
        with patch.dict(POLICY, bilingualBaseline={path:old}):
            check(en=source.replace('v=1','v=2'))
            for change in ({'en':source.replace('Original','Revised')}, {'zh':'已修改'},
                           {'en':source.replace('Test','Changed title')}, {'facts':{'size':'22 cm'}}):
                with self.subTest(change=change), self.assertRaisesRegex(ValueError, 'JA/ES/IT'):
                    check(**change)
            check_pending({path}, (path,), lambda *_: 'new', {})

    def test_shared_style(self):
        check_language_css(':lang(ja) .btn{white-space:normal}')
        for bad in ('.whatsapp-float{display:none}', ':root{--primary: red}',
                    ':lang(es) .btn{background-color:red}'):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                check_language_css(bad)

    def test_localized_numbers(self):
        table = '<table class="spec-table"><tr><th>Size</th><td>6.5 × 8 cm</td></tr></table>'
        self.assertEqual(compare_specs(table, table.replace('6.5','6,5'), 'it','/sample'), 1)
        with self.assertRaisesRegex(ValueError, 'row 1'):
            compare_specs(table, table.replace('6.5','7,5'), 'it','/sample')

    def test_build_check_never_writes_the_candidate(self):
        with TemporaryDirectory() as directory:
            base = Path(directory)
            for name in ('public', 'tools', 'content'):
                (base/name).mkdir()
            draft = base/'public/release.json'
            draft.write_text('existing')
            def mismatch(stage):
                (stage/'public/release.json').write_text('changed')
                return {}
            with patch.object(build_release, 'ROOT', base), patch.object(build_release, 'PUBLIC', base/'public'):
                with patch.object(build_release, 'generate', mismatch), self.assertRaisesRegex(SystemExit, 'Stale release'):
                    build_release.build(check=True)
                with patch.object(build_release, 'generate', side_effect=ValueError('missing')), self.assertRaises(ValueError):
                    build_release.build()
                self.assertEqual(draft.read_text(), 'existing')


if __name__ == '__main__':
    unittest.main()
