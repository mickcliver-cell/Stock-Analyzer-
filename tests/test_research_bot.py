import unittest
from research_bot import evaluate, parse_news


class ResearchTests(unittest.TestCase):
    def test_buy_and_watchlist(self):
        years = [
            {'end': '2025-12-31', 'metrics': {'Revenue Growth': .12, 'Operating Profit Margin': .25,
                'Free Cash Flow (FCF)': 120, 'Price-to-Earnings (P/E) Ratio': 20}},
            {'end': '2024-12-31', 'metrics': {'Operating Profit Margin': .20,
                'Free Cash Flow (FCF)': 100, 'Price-to-Earnings (P/E) Ratio': 20}},
        ]
        result = evaluate(years, [], {'trailingPE': 15})
        self.assertEqual(result['signal'], 'Buy')
        self.assertEqual(result['score'], 4)
        self.assertEqual(len(result['watch']), 3)

    def test_sell_and_missing_data(self):
        years = [
            {'end': '2025-12-31', 'metrics': {'Revenue Growth': -.1, 'Operating Profit Margin': .1,
                'Free Cash Flow (FCF)': 70}},
            {'end': '2024-12-31', 'metrics': {'Operating Profit Margin': .2, 'Free Cash Flow (FCF)': 100}},
        ]
        self.assertEqual(evaluate(years, [])['signal'], 'Sell')
        self.assertEqual(evaluate([], [])['signal'], 'Insufficient data')

    def test_news_links(self):
        news = parse_news([{'content': {'title': 'Revenue rises', 'canonicalUrl': {'url': 'https://example.com/news'},
                                       'provider': {'displayName': 'Publisher'}}},
                           {'title': 'No link'}])
        self.assertEqual(len(news), 1)
        self.assertEqual(evaluate([], news)['watch'][0]['headline']['title'], 'Revenue rises')


if __name__ == '__main__':
    unittest.main()
