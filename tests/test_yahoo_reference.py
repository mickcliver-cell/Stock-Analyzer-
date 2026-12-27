import unittest
from yahoo_reference import extract_rows, yahoo_reference

try:
    import pandas as pd
except ImportError:
    pd = None


class YahooTests(unittest.TestCase):
    def test_invalid_ticker(self):
        with self.assertRaises(ValueError):
            yahoo_reference('invalid ticker')

    @unittest.skipIf(pd is None, 'pandas not installed')
    def test_extract_and_sign(self):
        frame = pd.DataFrame({pd.Timestamp('2025-12-31'): [-20, 100]},
                             index=['CapitalExpenditure', 'OperatingRevenue'])
        rows = extract_rows(frame, {'Capex': ['CapitalExpenditure'],
                                    'Revenue': ['TotalRevenue', 'OperatingRevenue']}, ('Capex',))
        self.assertEqual(rows['2025-12-31'], {'Capex': 20, 'Revenue': 100})


if __name__ == '__main__':
    unittest.main()
