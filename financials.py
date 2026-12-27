"""Build comparable fiscal-year statements from SEC company facts."""
from datetime import date

INCOME = [
    ('Revenue', ['RevenueFromContractWithCustomerExcludingAssessedTax', 'Revenues', 'SalesRevenueNet', 'Revenue']),
    ('Cost of revenue', ['CostOfRevenue', 'CostOfGoodsAndServicesSold', 'CostOfGoodsSold', 'CostOfSales']),
    ('Gross profit', ['GrossProfit']),
    ('Research and development', ['ResearchAndDevelopmentExpense']),
    ('Selling, general and administrative', ['SellingGeneralAndAdministrativeExpense']),
    ('Operating income', ['OperatingIncomeLoss', 'ProfitLossFromOperatingActivities']),
    ('Interest expense', ['InterestExpense', 'InterestExpenseNonOperating', 'FinanceCosts']),
    ('Income tax expense', ['IncomeTaxExpenseBenefit', 'IncomeTaxExpenseContinuingOperations']),
    ('Net income', ['NetIncomeLoss', 'ProfitLoss', 'ProfitLossAttributableToOwnersOfParent']),
    ('Diluted earnings per share', ['EarningsPerShareDiluted', 'DilutedEarningsLossPerShare']),
]
BALANCE = [
    ('Cash and cash equivalents', ['CashAndCashEquivalentsAtCarryingValue', 'CashAndCashEquivalents']),
    ('Accounts receivable', ['AccountsReceivableNetCurrent', 'TradeAndOtherCurrentReceivables']),
    ('Inventory', ['InventoryNet', 'Inventories']),
    ('Current assets', ['AssetsCurrent', 'CurrentAssets']),
    ('Property, plant and equipment', ['PropertyPlantAndEquipmentNet', 'PropertyPlantAndEquipment']),
    ('Total assets', ['Assets']),
    ('Current liabilities', ['LiabilitiesCurrent', 'CurrentLiabilities']),
    ('Long-term debt, current portion', ['LongTermDebtCurrent', 'CurrentPortionOfLongTermDebt']),
    ('Short-term borrowings', ['ShortTermBorrowings', 'ShorttermBorrowings']),
    ('Long-term debt, noncurrent', ['LongTermDebtNoncurrent', 'LongTermDebt']),
    ('Total liabilities', ['Liabilities']),
    ('Stockholders’ equity', ['StockholdersEquity', 'StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest', 'EquityAttributableToOwnersOfParent', 'Equity']),
    ('Common shares outstanding', ['CommonStockSharesOutstanding', 'NumberOfSharesOutstanding']),
]
CASH = [
    ('Operating cash flow', ['NetCashProvidedByUsedInOperatingActivities', 'CashFlowsFromUsedInOperatingActivities']),
    ('Depreciation and amortization', ['DepreciationDepletionAndAmortization', 'DepreciationAndAmortization', 'AdjustmentsForDepreciationAndAmortisationExpense']),
    ('Capital expenditures', ['PaymentsToAcquirePropertyPlantAndEquipment', 'PaymentsToAcquireProductiveAssets', 'PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities']),
    ('Investing cash flow', ['NetCashProvidedByUsedInInvestingActivities', 'CashFlowsFromUsedInInvestingActivities']),
    ('Financing cash flow', ['NetCashProvidedByUsedInFinancingActivities', 'CashFlowsFromUsedInFinancingActivities']),
    ('Dividends paid', ['PaymentsOfDividends', 'PaymentsOfDividendsCommonStock', 'DividendsPaidClassifiedAsFinancingActivities']),
    ('Dividends per share', ['CommonStockDividendsPerShareDeclared', 'CommonStockDividendsPerShareCashPaid', 'DividendsPerShareDeclared']),
]
INSTANT = {label for label, _ in BALANCE}
SHARES = {'Common shares outstanding'}
PER_SHARE = {'Diluted earnings per share', 'Dividends per share'}
STATEMENTS = {'Income statement': INCOME, 'Balance sheet': BALANCE, 'Cash flows': CASH}


def annual_value(facts, tags, end, unit, instant=False):
    """Prefer the first available tag and the latest annual filing for that period."""
    for tag in tags:
        candidates = []
        for taxonomy in ('us-gaap', 'ifrs-full'):
            entries = facts.get(taxonomy, {}).get(tag, {}).get('units', {}).get(unit, [])
            for item in entries:
                if item.get('end') != end or item.get('form') not in ('10-K', '20-F', '40-F'):
                    continue
                if instant:
                    if item.get('start'):
                        continue
                else:
                    try:
                        days = (date.fromisoformat(end) - date.fromisoformat(item['start'])).days
                    except (KeyError, ValueError):
                        continue
                    if not 330 <= days <= 380:
                        continue
                if isinstance(item.get('val'), (int, float)):
                    candidates.append(item)
        if candidates:
            return max(candidates, key=lambda x: x.get('filed', ''))['val']
    return None


def ratio(a, b, positive=False):
    if a is None or b is None or b == 0 or (positive and b < 0):
        return None
    return a / b


def difference(a, b):
    return None if a is None or b is None else a - b


def total(*values):
    return None if any(v is None for v in values) else sum(values)


def build_financials(facts, periods, currency='USD'):
    result = []
    for end in periods:
        values = {}
        for rows in STATEMENTS.values():
            for label, tags in rows:
                unit = 'shares' if label in SHARES else currency + '/shares' if label in PER_SHARE else currency
                values[label] = annual_value(facts, tags, end, unit, label in INSTANT)
        if values['Gross profit'] is None:
            values['Gross profit'] = difference(values['Revenue'], values['Cost of revenue'])
        # A prior-year revenue fact can come from the comparative column of a later filing.
        revenue_tags = INCOME[0][1]
        prior_ends = set()
        for taxonomy in ('us-gaap', 'ifrs-full'):
            for tag in revenue_tags:
                for item in facts.get(taxonomy, {}).get(tag, {}).get('units', {}).get(currency, []):
                    try:
                        gap = (date.fromisoformat(end) - date.fromisoformat(item['end'])).days
                        if 330 <= gap <= 380:
                            prior_ends.add(item['end'])
                    except (KeyError, ValueError):
                        pass
        prior_end = max(prior_ends) if prior_ends else None
        prior_revenue = annual_value(facts, revenue_tags, prior_end, currency) if prior_end else None
        debt_parts = [values['Long-term debt, current portion'], values['Short-term borrowings'],
                      values['Long-term debt, noncurrent']]
        debt = sum(v for v in debt_parts if v is not None) if any(v is not None for v in debt_parts) else None
        ebitda = total(values['Operating income'], values['Depreciation and amortization'])
        prior_equity = annual_value(facts, BALANCE[-2][1], prior_end, currency, True) if prior_end else None
        average_equity = (values['Stockholders’ equity'] + prior_equity) / 2 if values['Stockholders’ equity'] is not None and prior_equity is not None else None
        metrics = {
            'Revenue Growth': difference(ratio(values['Revenue'], prior_revenue, True), 1),
            'Gross Profit Margin': ratio(values['Gross profit'], values['Revenue'], True),
            'Operating Profit Margin': ratio(values['Operating income'], values['Revenue'], True),
            'Net Profit Margin': ratio(values['Net income'], values['Revenue'], True),
            'Return on Equity (ROE)': ratio(values['Net income'], average_equity, True),
            'Current Ratio': ratio(values['Current assets'], values['Current liabilities'], True),
            'Debt-to-Equity Ratio': ratio(debt, values['Stockholders’ equity'], True),
            'Total Debt / EBITDA': ratio(debt, ebitda, True),
            'Working Capital': difference(values['Current assets'], values['Current liabilities']),
            'Operating Cash Flow': values['Operating cash flow'],
            'Free Cash Flow (FCF)': difference(values['Operating cash flow'], values['Capital expenditures']),
        }
        result.append({'end': end, 'currency': currency, 'values': values, 'metrics': metrics,
                       'debt': debt, 'ebitda': ebitda})
    return result
