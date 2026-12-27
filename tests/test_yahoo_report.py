import unittest
from yahoo_reference import report_years


class YahooReportTests(unittest.TestCase):
    def test_metrics_use_yahoo_inputs(self):
        statements = {
            '2025-12-31': {'Revenue': 120, 'Gross profit': 60, 'Operating income': 30,
                'Net income': 20, 'Stockholders’ equity': 100, 'Current assets': 50,
                'Current liabilities': 30, 'Total debt': 40, 'EBITDA': 40,
                'Operating cash flow': 35, 'Capital expenditures': 10,
                'Common shares outstanding': 10, 'Cash and cash equivalents': 10,
                'Diluted earnings per share': 2},
            '2024-12-31': {'Revenue': 100, 'Stockholders’ equity': 80},
        }
        metrics = report_years(statements, {'2025-12-31': {'close': 10, 'dividend': 1}})[0]['metrics']
        self.assertAlmostEqual(metrics['Revenue Growth'], .2)
        self.assertAlmostEqual(metrics['Return on Equity (ROE)'], 20 / 90)
        self.assertEqual(metrics['Free Cash Flow (FCF)'], 25)
        self.assertEqual(metrics['Price-to-Earnings (P/E) Ratio'], 5)
        self.assertEqual(metrics['Enterprise Value / EBITDA (EV/EBITDA)'], 3.25)
        self.assertEqual(metrics['Dividend Yield'], .1)
        self.assertEqual(metrics['Year-end stock price'], 10)
        self.assertEqual(metrics['Diluted EPS'], 2)
        self.assertEqual(len(metrics), 17)

    def test_missing_inputs_remain_missing(self):
        metrics = report_years({'2025-12-31': {'Revenue': 10}}, {})[0]['metrics']
        self.assertIsNone(metrics['Revenue Growth'])
        self.assertIsNone(metrics['Price-to-Earnings (P/E) Ratio'])

    def test_estimated_ebitda_and_market_cap_pe(self):
        metrics = report_years({'2025-12-31': {'Operating income': 30,
            'Depreciation and amortization': 10, 'Total debt': 20,
            'Net income': 10, 'Common shares outstanding': 10,
            'Cash and cash equivalents': 5}}, {'2025-12-31': {'close': 10}})[0]['metrics']
        self.assertEqual(metrics['Total Debt / EBITDA'], .5)
        self.assertEqual(metrics['Price-to-Earnings (P/E) Ratio'], 10)


if __name__ == '__main__':
    unittest.main()
