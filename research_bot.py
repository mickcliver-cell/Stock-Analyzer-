"""Transparent, non-trading research signals based on annual financial data."""
from functools import lru_cache
import time
from urllib.parse import urlencode, urlparse
from urllib.request import Request, urlopen
from xml.etree import ElementTree

from yahoo_reference import yahoo_report


def change(current, previous):
    if current is None or previous is None or previous <= 0:
        return None
    return current / previous - 1


def evaluate(years, headlines, quote=None):
    latest = years[0]['metrics'] if years else {}
    prior = years[1]['metrics'] if len(years) > 1 else {}
    evidence = []
    def add(name, value, score, explanation):
        evidence.append({'factor': name, 'value': value, 'score': score, 'explanation': explanation})

    growth = latest.get('Revenue Growth')
    if growth is not None:
        score = 1 if growth >= .05 else -1 if growth <= 0 else 0
        add('Revenue growth', growth, score, 'Positive at 5% or more, negative at 0% or less.')
    margin = latest.get('Operating Profit Margin')
    prior_margin = prior.get('Operating Profit Margin')
    margin_change = margin - prior_margin if margin is not None and prior_margin is not None else None
    if margin_change is not None:
        score = 1 if margin_change >= .02 else -1 if margin_change <= -.02 else 0
        add('Operating margin change', margin_change, score, 'A change of at least 2 percentage points counts.')
    fcf = latest.get('Free Cash Flow (FCF)')
    prior_fcf = prior.get('Free Cash Flow (FCF)')
    fcf_growth = change(fcf, prior_fcf)
    if fcf is not None and (fcf < 0 or fcf_growth is not None):
        score = -1 if fcf < 0 or (fcf_growth is not None and fcf_growth <= -.10) else 1 if fcf_growth >= .10 else 0
        add('Free cash flow growth', fcf_growth, score, 'Negative FCF or a 10% decline is negative. Growth of 10% or more is positive.')
    quote = quote or {}
    current_pe = quote.get('trailingPE')
    historical = sorted(y['metrics']['Price-to-Earnings (P/E) Ratio'] for y in years
                        if y['metrics'].get('Price-to-Earnings (P/E) Ratio') is not None
                        and y['metrics']['Price-to-Earnings (P/E) Ratio'] > 0)
    if current_pe is not None and current_pe > 0 and len(historical) >= 2:
        n = len(historical)
        median = (historical[(n - 1) // 2] + historical[n // 2]) / 2
        premium = current_pe / median - 1
        score = 1 if premium <= -.15 else -1 if premium >= .15 else 0
        add('P/E versus annual history', premium, score, 'Current trailing P/E versus the median annual P/E. A discount or premium of at least 15% counts.')
    total = sum(e['score'] for e in evidence)
    signal = 'Insufficient data' if len(evidence) < 3 else 'Buy' if total >= 2 else 'Sell' if total <= -2 else 'Hold'

    def news_link(words):
        return next((h for h in headlines if any(w in h['title'].lower() for w in words)), None)
    watch = [
        {'topic': 'Revenue and guidance',
         'baseline': latest.get('Revenue Growth'), 'unit': 'percent',
         'buy': 'An earnings release raises revenue guidance and reports at least 5% year-over-year revenue growth.',
         'sell': 'An earnings release cuts revenue guidance or reports a year-over-year revenue decline.',
         'headline': news_link(['revenue', 'sales', 'guidance', 'earnings'])},
        {'topic': 'Operating profitability',
         'baseline': latest.get('Operating Profit Margin'), 'unit': 'percent',
         'buy': 'Reported operating margin rises by at least 2 percentage points year over year.',
         'sell': 'Reported operating margin falls by at least 2 percentage points year over year.',
         'headline': news_link(['margin', 'profit', 'cost', 'earnings'])},
        {'topic': 'Cash generation',
         'baseline': latest.get('Free Cash Flow (FCF)'), 'unit': 'currency',
         'buy': 'An earnings release shows positive free cash flow growing at least 10% year over year.',
         'sell': 'An earnings release shows negative free cash flow or a decline of at least 10% year over year.',
         'headline': news_link(['cash flow', 'cashflow', 'cash', 'earnings'])},
    ]
    return {'signal': signal, 'score': total, 'evidence': evidence, 'watch': watch,
            'quote': {'price': quote.get('regularMarketPrice'), 'currency': quote.get('currency')},
            'headlines': headlines, 'period': years[0]['end'] if years else None}


def parse_news(items):
    headlines = []
    for item in items:
        content = item.get('content') or item
        title = content.get('title')
        link = ((content.get('canonicalUrl') or {}).get('url')
                or (content.get('clickThroughUrl') or {}).get('url') or content.get('link'))
        if title and link and urlparse(link).scheme in ('https', 'http'):
            provider = content.get('provider') or {}
            headlines.append({'title': title, 'url': link,
                              'publisher': provider.get('displayName') or content.get('publisher', ''),
                              'date': content.get('pubDate') or content.get('providerPublishTime')})
    return headlines[:8]


def news_fallback(ticker, name=None):
    """Read public Google News RSS headlines if Yahoo news is unavailable."""
    query = f'"{name}" stock' if name else f'"{ticker}" stock'
    url = 'https://news.google.com/rss/search?' + urlencode({
        'q': query, 'hl': 'en-US', 'gl': 'US', 'ceid': 'US:en'})
    try:
        request = Request(url, headers={'User-Agent': 'StockAnalyzer/1.0'})
        with urlopen(request, timeout=15) as response:
            root = ElementTree.fromstring(response.read(2_000_000))
        headlines = []
        for item in root.findall('./channel/item')[:8]:
            title, link = item.findtext('title'), item.findtext('link')
            if title and link and urlparse(link).scheme in ('https', 'http'):
                headlines.append({'title': title, 'url': link,
                                  'publisher': item.findtext('source') or 'Google News',
                                  'date': item.findtext('pubDate')})
        return headlines
    except Exception as exc:
        print(f'News feed unavailable for {ticker}: {type(exc).__name__}: {exc}', flush=True)
        return []


@lru_cache(maxsize=64)
def _daily_bot(ticker, day):
    report = yahoo_report(ticker)
    quote = {}
    try:
        import yfinance as yf
        stock = yf.Ticker(ticker)
        try:
            quote = stock.get_info() or {}
        except Exception:
            pass
        headlines = parse_news(stock.get_news(count=12) or [])
    except Exception:
        headlines = []
    if not headlines:
        headlines = news_fallback(ticker)
    result = evaluate(report['years'], headlines, quote)
    result['currency'] = report.get('currency')
    return result


def research(ticker):
    # yahoo_report validates ticker before any provider request.
    ticker = ticker.strip().upper()
    return _daily_bot(ticker, int(time.time() // 86400))
