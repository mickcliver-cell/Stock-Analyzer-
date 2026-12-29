"""Local stock filing explorer backed by SEC EDGAR public data."""
import json
import os
import re
import threading
import time
from datetime import datetime, timezone
from html.parser import HTMLParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlparse
from urllib.request import Request, urlopen
from financials import build_financials
from yahoo_reference import yahoo_reference, yahoo_report
from research_bot import research

ROOT = Path(__file__).resolve().parent
_lock = threading.Lock()
_last_request = 0.0
_cache = {}
ANNUAL = {'10-K', '20-F', '40-F'}
CONTACT_FILE = ROOT / '.sec-agent'


def contact_agent():
    configured = os.environ.get('SEC_USER_AGENT', '').strip()
    if configured:
        return configured
    try:
        return CONTACT_FILE.read_text(encoding='utf-8').strip()
    except FileNotFoundError:
        return ''


def save_contact(name, email):
    name, email = name.strip(), email.strip()
    if not name or len(name) > 100 or '\n' in name or '\r' in name:
        raise ValueError('Enter your name.')
    if len(email) > 254 or not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', email):
        raise ValueError('Enter a valid contact email.')
    CONTACT_FILE.write_text(f'{name} {email}', encoding='utf-8')


def utc_day():
    return datetime.now(timezone.utc).date().isoformat()


def fetch(url, ttl=900, daily=False):
    global _last_request
    agent = contact_agent()
    if not agent:
        raise ValueError('Enter your name and contact email in the SEC setup form.')
    with _lock:
        now = time.monotonic()
        if url in _cache and now - _cache[url][0] < ttl and (not daily or _cache[url][2] == utc_day()):
            return _cache[url][1]
        time.sleep(max(0, 0.16 - (now - _last_request)))
        _last_request = time.monotonic()
        req = Request(url, headers={'User-Agent': agent, 'Accept-Encoding': 'identity'})
        with urlopen(req, timeout=35) as response:
            data = response.read(40_000_001)
        if len(data) > 40_000_000:
            raise ValueError('SEC response exceeds the supported size.')
        if len(_cache) > 100:
            _cache.clear()
        _cache[url] = (time.monotonic(), data, utc_day())
        return data


def fetch_json(url, ttl=86400):
    return json.loads(fetch(url, ttl, daily=True))


def filing_rows(columns):
    forms = columns.get('form', [])
    keys = ('form', 'filingDate', 'reportDate', 'accessionNumber', 'primaryDocument')
    return [dict(zip(keys, (columns.get(key, [])[i] if i < len(columns.get(key, [])) else ''
                            for key in keys))) for i in range(len(forms))]


def select_filings(rows, year):
    ordered = sorted(rows, key=lambda r: (r['reportDate'], r['filingDate']), reverse=True)
    annual, seen = [], set()
    for row in ordered:
        if row['form'] in ANNUAL and row['reportDate'] and row['reportDate'] not in seen:
            annual.append(row)
            seen.add(row['reportDate'])
        if len(annual) == 3:
            break
    current = any(r['reportDate'].startswith(str(year)) for r in annual)
    quarter = next((r for r in ordered if r['form'] == '10-Q' and r['reportDate']
                    and (not annual or r['reportDate'] > annual[0]['reportDate'])), None)
    return annual, None if current else quarter


def filing_url(cik, row):
    accession = row['accessionNumber'].replace('-', '')
    document = row['primaryDocument']
    if not re.fullmatch(r'\d{18}', accession) or not re.fullmatch(r'[A-Za-z0-9_.-]+', document):
        return None
    return f'https://www.sec.gov/Archives/edgar/data/{int(cik)}/{accession}/{document}'


def company(ticker):
    ticker = ticker.strip().upper()
    if not re.fullmatch(r'[A-Z0-9][A-Z0-9.\-]{0,14}', ticker):
        raise ValueError('Enter a valid ticker symbol, such as AAPL.')
    mapping = fetch_json('https://www.sec.gov/files/company_tickers.json', 86400)
    match = next((v for v in mapping.values() if v['ticker'].upper() == ticker), None)
    if not match:
        raise LookupError('Ticker not found in the SEC company directory.')
    cik = f"{int(match['cik_str']):010d}"
    data = fetch_json(f'https://data.sec.gov/submissions/CIK{cik}.json')
    rows = filing_rows(data['filings']['recent'])
    year = datetime.now(timezone.utc).year
    annual, quarter = select_filings(rows, year)
    # Older submissions are listed in separate files when recent history is insufficient.
    for file in data['filings'].get('files', []):
        if len(annual) >= 3 and (quarter or any(r['reportDate'].startswith(str(year)) for r in annual)):
            break
        name = file['name']
        if not re.fullmatch(r'CIK\d{10}-submissions-\d+\.json', name):
            continue
        rows.extend(filing_rows(fetch_json(f'https://data.sec.gov/submissions/{name}')))
        annual, quarter = select_filings(rows, year)
    def present(row):
        return {**row, 'url': filing_url(cik, row)}
    return {'ticker': ticker, 'name': data.get('name', match['title']), 'cik': cik,
            'year': year, 'annual': [present(r) for r in annual],
            'quarter': present(quarter) if quarter else None}


def market_prices(ticker, periods):
    key = os.environ.get('ALPHAVANTAGE_API_KEY', '').strip()
    if not key:
        return {}
    from urllib.parse import urlencode
    url = 'https://www.alphavantage.co/query?' + urlencode({
        'function': 'TIME_SERIES_DAILY', 'symbol': ticker, 'outputsize': 'full', 'apikey': key})
    try:
        with urlopen(url, timeout=30) as response:
            series = json.load(response).get('Time Series (Daily)', {})
        prices = {}
        for end in periods:
            eligible = [day for day in series if 0 <= (datetime.fromisoformat(end) - datetime.fromisoformat(day)).days <= 7]
            if eligible:
                prices[end] = float(series[max(eligible)]['4. close'])
        return prices
    except (OSError, ValueError, KeyError):
        return {}


def financials(ticker):
    info = company(ticker)
    periods = [r['reportDate'] for r in info['annual']]
    data = fetch_json(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{info['cik']}.json")
    facts = data.get('facts', {})
    currency = 'USD'
    for taxonomy in ('us-gaap', 'ifrs-full'):
        for tag in ('RevenueFromContractWithCustomerExcludingAssessedTax', 'Revenues', 'SalesRevenueNet', 'Revenue'):
            units = facts.get(taxonomy, {}).get(tag, {}).get('units', {})
            currencies = [u for u in units if len(u) == 3 and u.isupper()]
            if currencies:
                currency = 'USD' if 'USD' in currencies else currencies[0]
                break
        else:
            continue
        break
    years = build_financials(facts, periods, currency)
    # Keep SEC values whenever present. Yahoo fills only missing line items
    # for comparable dates and the same reporting currency.
    if any(value is None for year in years for value in year['values'].values()):
        try:
            reference = yahoo_reference(info['ticker'])
            if reference['currency'] == currency:
                for year in years:
                    from datetime import date
                    end = date.fromisoformat(year['end'])
                    candidates = [(abs((date.fromisoformat(day) - end).days), day)
                                  for day in reference['statements']]
                    if not candidates:
                        continue
                    gap, day = min(candidates)
                    if gap > 7:
                        continue
                    fallback = reference['statements'][day]
                    year['sources'] = {}
                    for label, value in year['values'].items():
                        if value is None and fallback.get(label) is not None:
                            year['values'][label] = fallback[label]
                            year['sources'][label] = 'Yahoo'
        except (RuntimeError, ValueError, OSError):
            pass
        except Exception:
            # Yahoo is optional and must not prevent SEC statements from loading.
            pass
    prices = market_prices(info['ticker'], periods) if currency == 'USD' else {}
    for year in years:
        year['price'] = prices.get(year['end'])
    return {'ticker': info['ticker'], 'years': years}


class ReportText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ('script', 'style', 'head'):
            self.skip += 1
        if tag in ('p', 'div', 'tr', 'br', 'h1', 'h2', 'h3', 'li') and not self.skip:
            self.parts.append('\n')

    def handle_endtag(self, tag):
        if tag in ('script', 'style', 'head') and self.skip:
            self.skip -= 1

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data + ' ')

    def result(self):
        lines = [re.sub(r'\s+', ' ', s).strip() for s in ''.join(self.parts).splitlines()]
        return '\n'.join(s for s in lines if s)


def report_text(cik, accession, document):
    row = {'accessionNumber': accession, 'primaryDocument': document}
    if not re.fullmatch(r'\d{1,10}', cik):
        raise ValueError('Invalid CIK.')
    url = filing_url(cik, row)
    if not url:
        raise ValueError('Invalid filing reference.')
    parser = ReportText()
    parser.feed(fetch(url, 3600).decode('utf-8', errors='replace'))
    return {'text': parser.result(), 'url': url}


class Handler(BaseHTTPRequestHandler):
    def send(self, status, body, content_type):
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urlparse(self.path)
        params = parse_qs(parsed.query)
        try:
            if parsed.path == '/api/setup':
                result = {'configured': bool(contact_agent())}
            elif parsed.path == '/api/company':
                result = company(params.get('ticker', [''])[0])
            elif parsed.path == '/api/financials':
                result = financials(params.get('ticker', [''])[0])
            elif parsed.path == '/api/yahoo-reference':
                try:
                    result = yahoo_reference(params.get('ticker', [''])[0])
                except (ValueError, RuntimeError):
                    raise
                except Exception as exc:
                    raise RuntimeError('Yahoo Finance is unavailable. Please try again later.') from exc
            elif parsed.path == '/api/yahoo-report':
                try:
                    ticker = params.get('ticker', [''])[0]
                    result = yahoo_report(ticker)
                    if any(y['metrics'].get('Diluted EPS') is None for y in result['years']):
                        try:
                            from datetime import date
                            sec_years = financials(ticker)['years']
                            for year in result['years']:
                                if year['metrics'].get('Diluted EPS') is not None:
                                    continue
                                matches = [(abs((date.fromisoformat(s['end']) - date.fromisoformat(year['end'])).days), s)
                                           for s in sec_years if s['currency'] == result['currency']]
                                if matches:
                                    gap, sec = min(matches, key=lambda pair: pair[0])
                                    eps = sec['values'].get('Diluted earnings per share')
                                    if gap <= 7 and eps is not None and not sec.get('sources', {}).get('Diluted earnings per share'):
                                        year['metrics']['Diluted EPS'] = eps
                                        year['epsSource'] = 'SEC'
                        except (ValueError, LookupError, OSError):
                            pass
                except (ValueError, RuntimeError):
                    raise
                except Exception as exc:
                    raise RuntimeError('Yahoo Finance report data is unavailable. Please try again later.') from exc
            elif parsed.path == '/api/research':
                try:
                    result = research(params.get('ticker', [''])[0])
                except (ValueError, RuntimeError):
                    raise
                except Exception as exc:
                    raise RuntimeError('Research data is unavailable. Please try again later.') from exc
            elif parsed.path == '/api/report':
                result = report_text(*(params.get(k, [''])[0] for k in ('cik', 'accession', 'document')))
            elif parsed.path in ('/', '/style.css', '/app.js'):
                name, mime = {'/': ('index.html', 'text/html'), '/style.css': ('style.css', 'text/css'),
                              '/app.js': ('app.js', 'text/javascript')}[parsed.path]
                self.send(200, (ROOT / name).read_bytes(), mime + '; charset=utf-8')
                return
            else:
                self.send(404, b'Not found', 'text/plain')
                return
            self.send(200, json.dumps(result).encode(), 'application/json')
        except RuntimeError as exc:
            self.send(503, json.dumps({'error': str(exc)}).encode(), 'application/json')
        except (ValueError, LookupError) as exc:
            self.send(400, json.dumps({'error': str(exc)}).encode(), 'application/json')
        except (HTTPError, URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
            self.send(502, json.dumps({'error': f'SEC request failed: {exc}. Please try again later.'}).encode(), 'application/json')

    def do_POST(self):
        if urlparse(self.path).path != '/api/setup':
            self.send(404, b'Not found', 'text/plain')
            return
        try:
            length = int(self.headers.get('Content-Length', '0'))
            if not 0 < length <= 2048:
                raise ValueError('Invalid setup request.')
            data = json.loads(self.rfile.read(length))
            save_contact(data.get('name', ''), data.get('email', ''))
            self.send(200, b'{"configured":true}', 'application/json')
        except (ValueError, TypeError, AttributeError, OSError) as exc:
            self.send(400, json.dumps({'error': str(exc)}).encode(), 'application/json')


if __name__ == '__main__':
    port = int(os.environ.get('PORT', '8000'))
    print(f'Stock Analyzer running at http://localhost:{port}', flush=True)
    ThreadingHTTPServer(('127.0.0.1', port), Handler).serve_forever()
