import ast
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from translation_numbers import missing_quantities, quantities


class TranslationNumbers(unittest.TestCase):
    def test_whole_number_not_substring(self):
        self.assertEqual(missing_quantities('5 businesses', '50 businesses'), ['5'])
        self.assertEqual(missing_quantities('1000 cases', '1,000 cases'), [])

    def test_full_width_percent_keeps_value_and_unit(self):
        self.assertEqual(missing_quantities('同比增长5％', 'grew by 5%'), [])
        self.assertEqual(missing_quantities('同比增长5％', 'grew by 50%'), ['5%'])
        self.assertEqual(missing_quantities('同比增长5％', 'grew by 5'), ['5%'])
        self.assertEqual(missing_quantities('hausse de 5,2 %', 'rose 5.2%'), [])

    def test_exact_magnitudes_and_qualified_counts(self):
        self.assertEqual(missing_quantities('服务2万家企业', 'serve 20,000 businesses'), [])
        self.assertEqual(missing_quantities('千余人参加', 'over 1,000 attended'), [])
        self.assertEqual(missing_quantities('近百家', 'nearly 100 companies'), [])
        self.assertEqual(missing_quantities('千余人参加', 'over 10,000 attended'), ['1000'])
        for text in ('千余', '千万不能', '三千余人', '两千余人', '数千余人'):
            self.assertNotIn('1000', quantities(text))

    def test_model_label_does_not_authorize_parameter_expansion(self):
        self.assertEqual(missing_quantities('70B model', '70B model'), [])
        self.assertEqual(missing_quantities('70B model', '70-billion-parameter model'), ['70'])
        self.assertEqual(missing_quantities('70 billion parameters', '70-billion-parameter model'), [])

    def test_french_grouping_and_decimal_are_preserved(self):
        self.assertEqual(missing_quantities('125\u202f000 documents, 4,6 %',
                                            '125,000 documents, 4.6%'), [])
        self.assertEqual(missing_quantities('120 million tokens', '12 million tokens'), ['120000000'])

    def test_actual_primary_qc_uses_quantity_check(self):
        # Load this small pure function without importing/downloading the
        # production translation models, database client or model server.
        tree = ast.parse((ROOT / 'scripts/translate_headlines.py').read_text())
        function = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'primary_qc')
        scope = {'missing_quantities': missing_quantities,
                 'quantities': quantities,
                 'contains_han': lambda text: any('\u4e00' <= c <= '\u9fff' for c in text)}
        exec(compile(ast.Module(body=[function], type_ignores=[]), '<primary_qc>', 'exec'), scope)
        check = scope['primary_qc']
        self.assertEqual(check('zh', '增长5％', 'Growth of 5%'), [])
        self.assertIn('numeric information not preserved: 5%', check('zh', '增长5％', 'Growth of 50%'))
        self.assertIn('numeric information not preserved: 5', check('en', '5 firms', '50 firms'))
        audit_function = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'nums')
        exec(compile(ast.Module(body=[audit_function], type_ignores=[]), '<nums>', 'exec'), scope)
        self.assertEqual(scope['nums']('5％ and 2万'), scope['nums']('20,000 and 5%'))
        self.assertNotEqual(scope['nums']('5%'), scope['nums']('50%'))


if __name__ == '__main__':
    unittest.main()
