"""Optional Yahoo Finance reference data for SEC statement comparisons."""
import math
import re
import time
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
