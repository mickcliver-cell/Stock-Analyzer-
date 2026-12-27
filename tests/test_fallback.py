import unittest
from unittest.mock import patch
import app


class FallbackTests(unittest.TestCase):
    def test_sec_values_win_and_missing_values_are_marked(self):
        years = [{'end': '2025-09-27', 'values': {'Revenue': 100, 'Gross profit': None}}]
        reference = {'currency': 'USD', 'statements': {
            '2025-09-30': {'Revenue': 101, 'Gross profit': 40}}}
        with patch.object(app, 'company', return_value={'ticker': 'AAPL', 'cik': '1',
                          'annual': [{'reportDate': '2025-09-27'}]}), \
             patch.object(app, 'fetch_json', return_value={'facts': {}}), \
             patch.object(app, 'build_financials', return_value=years), \
             patch.object(app, 'yahoo_reference', return_value=reference), \
             patch.object(app, 'market_prices', return_value={}):
            result = app.financials('AAPL')['years'][0]
        self.assertEqual(result['values']['Revenue'], 100)
        self.assertEqual(result['values']['Gross profit'], 40)
        self.assertEqual(result['sources'], {'Gross profit': 'Yahoo'})


if __name__ == '__main__':
    unittest.main()
