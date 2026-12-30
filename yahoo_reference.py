"""Optional Yahoo Finance reference data for SEC statement comparisons."""
import math
import re
import time
from datetime import date, timedelta
from functools import lru_cache

# Yahoo's standardized statement row names.
ROWS = {
    'income': {
        'Revenue': ['TotalRevenue', 'OperatingRevenue'],
        'Cost of revenue': ['CostOfRevenue'],
        'Gross profit': ['GrossProfit'],
        'Research and development': ['ResearchAndDevelopment'],
        'Selling, general and administrative': ['SellingGeneralAndAdministration'],
        'Operating income': ['OperatingIncome'],
        'Interest expense': ['InterestExpense'],
        'Income tax expense': ['TaxProvision'],
        'Net income': ['NetIncome'],
        'Diluted earnings per share': ['DilutedEPS'],
        'Diluted average shares': ['DilutedAverageShares'],
        'Net income to common': ['NetIncomeCommonStockholders'],
        'EBITDA': ['EBITDA'],
        'Depreciation and amortization': ['ReconciledDepreciation'],
    },
    'balance': {
        'Cash and cash equivalents': ['CashAndCashEquivalents'],
        'Accounts receivable': ['AccountsReceivable'],
        'Inventory': ['Inventory'],
        'Current assets': ['CurrentAssets'],
        'Property, plant and equipment': ['NetPPE'],
        'Total assets': ['TotalAssets'],
        'Current liabilities': ['CurrentLiabilities'],
        'Long-term debt, current portion': ['CurrentLongTermDebt'],
        'Long-term debt, noncurrent': ['LongTermDebt'],
        'Total liabilities': ['TotalLiabilitiesNetMinorityInterest'],
        'Stockholders’ equity': ['StockholdersEquity'],
        'Common shares outstanding': ['OrdinarySharesNumber'],
        'Total debt': ['TotalDebt'],
    },
    'cash': {
        'Operating cash flow': ['OperatingCashFlow'],
        'Depreciation and amortization': ['DepreciationAndAmortization', 'DepreciationAmortizationDepletion'],
        'Capital expenditures': ['CapitalExpenditure'],
        'Investing cash flow': ['InvestingCashFlow'],
        'Financing cash flow': ['FinancingCashFlow'],
        'Dividends paid': ['CashDividendsPaid'],
    },
}


def extract_rows(frame, mapping, negate=()):
    result = {}
    if frame is None or frame.empty:
        return result
    for column in frame.columns:
        end = column.strftime('%Y-%m-%d')
        values = result.setdefault(end, {})
        for label, candidates in mapping.items():
            for key in candidates:
                if key not in frame.index:
                    continue
                try:
                    value = float(frame.loc[key, column])
                except (TypeError, ValueError):
                    continue
                if math.isfinite(value):
                    values[label] = -value if label in negate else value
                    break
    return result


@lru_cache(maxsize=64)
def _cached_reference(ticker, cache_bucket):
    try:
        import yfinance as yf
    except ImportError as exc:
        raise RuntimeError('Install the project requirements to enable Yahoo comparisons.') from exc
    stock = yf.Ticker(ticker)
    statements = {}
    for frame, mapping, negate in (
        (stock.get_income_stmt(freq='yearly'), ROWS['income'], ()),
        (stock.get_balance_sheet(freq='yearly'), ROWS['balance'], ()),
        (stock.get_cash_flow(freq='yearly'), ROWS['cash'], ('Capital expenditures', 'Dividends paid')),
    ):
        for end, values in extract_rows(frame, mapping, negate).items():
            statements.setdefault(end, {}).update(values)
    if not statements:
        raise RuntimeError('Yahoo Finance returned no annual statements. Try again later.')
    try:
        currency = (stock.get_info() or {}).get('financialCurrency')
    except Exception:
        currency = None
    return {'currency': currency, 'statements': statements}


def yahoo_reference(ticker):
    ticker = ticker.strip().upper()
    if not re.fullmatch(r'[A-Z0-9][A-Z0-9.\-]{0,14}', ticker):
        raise ValueError('Enter a valid ticker symbol.')
    return _cached_reference(ticker, int(time.time() // 900))


def divide(a, b):
    return a / b if a is not None and b is not None and b > 0 else None


def subtract(a, b):
    return a - b if a is not None and b is not None else None


def report_years(statements, market):
    """Calculate annual metrics using only Yahoo statement and market data."""
    dates = sorted(statements, reverse=True)
    years = []
    for index, end in enumerate(dates[:3]):
        v = statements[end]
        prior = statements[dates[index + 1]] if index + 1 < len(dates) else {}
        revenue = v.get('Revenue')
        growth = divide(revenue, prior.get('Revenue'))
        equity, prior_equity = v.get('Stockholders’ equity'), prior.get('Stockholders’ equity')
        average_equity = (equity + prior_equity) / 2 if equity is not None and prior_equity is not None else None
        price = market.get(end, {}).get('close')
        dividend = market.get(end, {}).get('dividend')
        shares, debt, cash = v.get('Common shares outstanding'), v.get('Total debt'), v.get('Cash and cash equivalents')
        cap = price * shares if price is not None and shares is not None else None
        ev = cap + debt - cash if cap is not None and debt is not None and cash is not None else None
        ebitda = v.get('EBITDA')
        if ebitda is None and v.get('Operating income') is not None and v.get('Depreciation and amortization') is not None:
            ebitda = v['Operating income'] + v['Depreciation and amortization']
        eps = v.get('Diluted earnings per share')
        if eps is None:
            eps = divide(v.get('Net income to common'), v.get('Diluted average shares'))
        pe = divide(price, eps)
        if pe is None:
            pe = divide(cap, v.get('Net income'))
        metrics = {
            'Revenue Growth': growth - 1 if growth is not None else None,
            'Gross Profit Margin': divide(v.get('Gross profit'), revenue),
            'Operating Profit Margin': divide(v.get('Operating income'), revenue),
            'Net Profit Margin': divide(v.get('Net income'), revenue),
            'Return on Equity (ROE)': divide(v.get('Net income'), average_equity),
            'Current Ratio': divide(v.get('Current assets'), v.get('Current liabilities')),
            'Debt-to-Equity Ratio': divide(debt, equity),
            'Total Debt / EBITDA': divide(debt, ebitda),
            'Working Capital': subtract(v.get('Current assets'), v.get('Current liabilities')),
            'Operating Cash Flow': v.get('Operating cash flow'),
            'Free Cash Flow (FCF)': subtract(v.get('Operating cash flow'), v.get('Capital expenditures')),
            'Price-to-Earnings (P/E) Ratio': pe,
            'Price-to-Sales (P/S) Ratio': divide(cap, revenue),
            'Enterprise Value / EBITDA (EV/EBITDA)': divide(ev, ebitda),
            'Dividend Yield': divide(dividend, price),
            'Year-end stock price': price,
            'Diluted EPS': eps,
        }
        years.append({'end': end, 'metrics': metrics})
    return years


def historical_market(ticker, dates, currency):
    """Fetch prices separately from quote info and verify the listing currency."""
    market = {}
    if not dates or not currency:
        return market
    try:
        import yfinance as yf
        stock = yf.Ticker(ticker)
        dates = sorted(dates)
        start = date.fromisoformat(dates[0]) - timedelta(days=380)
        finish = date.fromisoformat(dates[-1]) + timedelta(days=1)
        history = stock.history(start=start.isoformat(), end=finish.isoformat(), auto_adjust=False, actions=True)
        if history.empty or 'Close' not in history:
            return market
        metadata = stock.get_history_metadata() or {}
        if metadata.get('currency') != currency:
            return market
        daily = history.copy()
        daily.index = daily.index.strftime('%Y-%m-%d')
        for i, end in enumerate(dates):
            eligible = [day for day in daily.index if 0 <= (date.fromisoformat(end) - date.fromisoformat(day)).days <= 7]
            if not eligible:
                continue
            close = float(daily.loc[max(eligible), 'Close'])
            dividend = None
            if 'Dividends' in daily:
                previous = dates[i - 1] if i else start.isoformat()
                dividend = float(daily.loc[(daily.index > previous) & (daily.index <= end), 'Dividends'].sum())
            market[end] = {'close': close if math.isfinite(close) else None,
                           'dividend': dividend if dividend is not None and math.isfinite(dividend) else None}
    except Exception as exc:
        print(f'Historical prices unavailable for {ticker}: {type(exc).__name__}', flush=True)
    return market


def sec_report(ticker, sec_years, price_fallback=None):
    """Build a report from verified SEC periods when Yahoo statements lack currency or EPS."""
    if not sec_years:
        return {'currency': None, 'years': []}
    currency = sec_years[0]['currency']
    years = [y for y in sec_years if y['currency'] == currency]
    market = historical_market(ticker, [y['end'] for y in years], currency)
    missing = [y['end'] for y in years if market.get(y['end'], {}).get('close') is None]
    if missing and currency == 'USD' and price_fallback:
        for end, close in price_fallback(ticker, missing).items():
            if close is not None and math.isfinite(close):
                market.setdefault(end, {})['close'] = close
    for year in years:
        dividend = year['values'].get('Dividends per share')
        if dividend is not None:
            market.setdefault(year['end'], {})['dividend'] = dividend
    statements = {}
    for year in years:
        values = dict(year['values'])
        values['Total debt'] = year.get('debt')
        values['EBITDA'] = year.get('ebitda')
        statements[year['end']] = values
    result = report_years(statements, market)
    by_end = {y['end']: y for y in years}
    for year in result:
        sec = by_end[year['end']]
        year['metrics'].update({k: v for k, v in sec.get('metrics', {}).items() if v is not None})
        if year['metrics'].get('Diluted EPS') is not None:
            year['epsSource'] = 'SEC'
    return {'currency': currency, 'years': result, 'source': 'SEC'}


@lru_cache(maxsize=64)
def _cached_report(ticker, cache_bucket):
    reference = _cached_reference(ticker, cache_bucket)
    statements = reference['statements']
    currency = reference['currency']
    market = historical_market(ticker, list(statements), currency)
    return {'currency': currency, 'years': report_years(statements, market)}


def yahoo_report(ticker):
    ticker = ticker.strip().upper()
    if not re.fullmatch(r'[A-Z0-9][A-Z0-9.\-]{0,14}', ticker):
        raise ValueError('Enter a valid ticker symbol.')
    return _cached_report(ticker, int(time.time() // 900))
