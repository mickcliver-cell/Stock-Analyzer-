import unittest
from financials import annual_value, build_financials, ratio


def fact(value, end='2025-12-31', start='2025-01-01', filed='2026-02-01'):
    item = {'val': value, 'end': end, 'form': '10-K', 'filed': filed}
    if start:
        item['start'] = start
    return item


def facts_for(**tags):
    return {'us-gaap': {tag: {'units': {'USD': entries}} for tag, entries in tags.items()}}


class FinancialTests(unittest.TestCase):
    def test_annual_duration_and_latest_restated_value(self):
        facts = facts_for(Revenues=[fact(100), fact(110, filed='2027-02-01'),
                                    fact(30, start='2025-10-01')])
        self.assertEqual(annual_value(facts, ['Revenues'], '2025-12-31', 'USD'), 110)

    def test_statements_and_growth(self):
        facts = facts_for(Revenues=[fact(120), fact(100, '2024-12-31', '2024-01-01')],
                          CostOfRevenue=[fact(70)], OperatingIncomeLoss=[fact(30)],
                          NetIncomeLoss=[fact(20)], AssetsCurrent=[fact(50, start=None)],
                          LiabilitiesCurrent=[fact(35, start=None)],
                          NetCashProvidedByUsedInOperatingActivities=[fact(40)],
                          PaymentsToAcquirePropertyPlantAndEquipment=[fact(10)])
        year = build_financials(facts, ['2025-12-31'])[0]
        self.assertAlmostEqual(year['metrics']['Revenue Growth'], .2)
        self.assertAlmostEqual(year['metrics']['Gross Profit Margin'], 50 / 120)
        self.assertEqual(year['metrics']['Working Capital'], 15)
        self.assertEqual(year['metrics']['Free Cash Flow (FCF)'], 30)
        self.assertIsNone(year['metrics']['Return on Equity (ROE)'])
        self.assertIsNone(ratio(1, 0))


if __name__ == '__main__':
    unittest.main()
