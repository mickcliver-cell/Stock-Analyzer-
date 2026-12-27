import unittest
from app import filing_rows, filing_url, select_filings, ReportText


def row(form, period, filed):
    return dict(form=form, reportDate=period, filingDate=filed,
                accessionNumber='0000123456-26-000001', primaryDocument='report.htm')


class FilingTests(unittest.TestCase):
    def test_latest_three_and_quarter(self):
        rows = [row('10-K', f'{y}-12-31', f'{y+1}-02-01') for y in range(2022, 2026)]
        rows += [row('10-Q', '2026-09-30', '2026-11-01'),
                 row('10-K/A', '2025-12-31', '2026-04-01')]
        annual, quarter = select_filings(rows, 2026)
        self.assertEqual([r['reportDate'][:4] for r in annual], ['2025', '2024', '2023'])
        self.assertEqual(quarter['reportDate'], '2026-09-30')

    def test_current_annual_suppresses_quarter(self):
        annual, quarter = select_filings([
            row('10-K', '2026-06-30', '2026-08-01'),
            row('10-Q', '2026-03-31', '2026-05-01')], 2026)
        self.assertEqual(len(annual), 1)
        self.assertIsNone(quarter)

    def test_foreign_and_missing_quarter(self):
        annual, quarter = select_filings([row('20-F', '2025-12-31', '2026-04-01')], 2026)
        self.assertEqual(annual[0]['form'], '20-F')
        self.assertIsNone(quarter)

    def test_columns_and_url(self):
        rows = filing_rows({'form': ['10-K'], 'reportDate': ['2025-12-31']})
        self.assertEqual(rows[0]['primaryDocument'], '')
        self.assertIsNone(filing_url('123', rows[0]))
        self.assertEqual(filing_url('123', row('10-K', '2025-12-31', '2026-02-01')),
                         'https://www.sec.gov/Archives/edgar/data/123/000012345626000001/report.htm')

    def test_text_extraction(self):
        parser = ReportText()
        parser.feed('<head>Title</head><p>Revenue</p><script>ignore()</script><p>100</p>')
        self.assertEqual(parser.result(), 'Revenue\n100')


if __name__ == '__main__':
    unittest.main()
