const $ = id => document.getElementById(id);
let searchId = 0;
let configured = false;
let pendingTicker = '';
let financialData = null;
let yahooData = null;
let yahooError = '';

async function request(url) {
  const response = await fetch(url);
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || 'Request failed.');
  return data;
}

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function dateLabel(value) {
  if (!value) return 'Unknown';
  return new Date(value + 'T12:00:00Z').toLocaleDateString(undefined, {
    month: 'short', day: 'numeric', year: 'numeric', timeZone: 'UTC'
  });
}

function card(row, cik) {
  const box = element('article', '', 'card');
  box.append(element('span', row.form, 'badge'),
    element('h3', row.reportDate.slice(0, 4) + ' report'),
    element('div', 'Period ended ' + dateLabel(row.reportDate), 'meta'),
    element('div', 'Filed ' + dateLabel(row.filingDate), 'meta'));
  if (row.url) {
    const actions = element('div', '', 'actions');
    const link = element('a', 'SEC filing ↗');
    link.href = row.url;
    link.target = '_blank';
    link.rel = 'noopener noreferrer';
    actions.append(link);
    box.append(actions);
  }
  return box;
}

async function search(ticker) {
  if (!configured) {
    pendingTicker = ticker;
    $('setup').hidden = false;
    $('contact-name').focus();
    return;
  }
  const id = ++searchId;
  $('status').className = '';
  $('status').textContent = 'Loading SEC filings for ' + ticker + '…';
  $('results').hidden = true;
  $('empty').hidden = true;
  try {
    const data = await request('/api/company?' + new URLSearchParams({ticker}));
    if (id !== searchId) return;
    $('company-name').textContent = data.name;
    $('company-ticker').textContent = data.ticker;
    $('yahoo-link').href = 'https://finance.yahoo.com/quote/' + encodeURIComponent(data.ticker) + '/financials/';
    $('facts-link').href = 'https://data.sec.gov/api/xbrl/companyfacts/CIK' + data.cik + '.json';
    const sources = $('source-filings');
    sources.replaceChildren();
    data.annual.forEach(row => {
      if (!row.url) return;
      const link = element('a', row.form + ' · Period ended ' + dateLabel(row.reportDate) + ' ↗', 'source-row');
      link.href = row.url;
      link.target = '_blank';
      link.rel = 'noopener noreferrer';
      sources.append(link);
    });
    $('annual').replaceChildren(...data.annual.map(row => card(row, data.cik)));
    $('count').textContent = data.annual.length + ' of 3 reports';
    $('quarter').replaceChildren(...(data.quarter ? [card(data.quarter, data.cik)] : []));
    $('quarter-section').hidden = !data.quarter;
    $('coverage').textContent = data.annual.length < 3
      ? 'Fewer than three annual reports were found in the available SEC history.'
      : 'Annual reports include SEC forms 10-K, 20-F and 40-F. Quarterly coverage uses 10-Q filings.';
    $('status').textContent = '';
    $('results').hidden = false;
    loadFinancials(data.ticker, id);
  } catch (error) {
    if (id !== searchId) return;
    $('status').className = 'error';
    $('status').textContent = error.message;
  }
}

const statementRows = {
  'Balance sheet': ['Cash and cash equivalents', 'Accounts receivable', 'Inventory', 'Current assets',
    'Property, plant and equipment', 'Total assets', 'Current liabilities', 'Long-term debt, current portion',
    'Short-term borrowings', 'Long-term debt, noncurrent', 'Total liabilities', 'Stockholders’ equity', 'Common shares outstanding'],
  'Income statement': ['Revenue', 'Cost of revenue', 'Gross profit', 'Research and development',
    'Selling, general and administrative', 'Operating income', 'Interest expense', 'Income tax expense',
    'Net income', 'Diluted earnings per share'],
  'Cash flows': ['Operating cash flow', 'Depreciation and amortization', 'Capital expenditures',
    'Investing cash flow', 'Financing cash flow', 'Dividends paid', 'Dividends per share']
};
const metricNames = ['Revenue Growth', 'Gross Profit Margin', 'Operating Profit Margin', 'Net Profit Margin',
  'Return on Equity (ROE)', 'Current Ratio', 'Debt-to-Equity Ratio', 'Total Debt / EBITDA',
  'Working Capital', 'Operating Cash Flow', 'Free Cash Flow (FCF)', 'Price-to-Earnings (P/E) Ratio',
  'Price-to-Sales (P/S) Ratio', 'Enterprise Value / EBITDA (EV/EBITDA)', 'Dividend Yield'];
const percentMetrics = new Set([0, 1, 2, 3, 4, 14]);
const moneyMetrics = new Set([8, 9, 10]);

function number(value, currency = '', compact = true) {
  if (value == null || !Number.isFinite(value)) return 'N/A';
  const fmt = new Intl.NumberFormat(undefined, {notation: compact ? 'compact' : 'standard', maximumFractionDigits: 2});
  return (currency ? currency + ' ' : '') + fmt.format(value);
}

function dataTable(labels, years, getValue) {
  const wrap = element('div', '', 'table-wrap');
  const table = element('table');
  const head = element('thead'), header = element('tr');
  header.append(element('th', 'Metric / line item'));
  years.forEach(y => header.append(element('th', y.end)));
  head.append(header);
  const body = element('tbody');
  labels.forEach((label, index) => {
    const tr = element('tr');
    tr.append(element('th', label));
    years.forEach(y => tr.append(element('td', getValue(y, label, index))));
    body.append(tr);
  });
  table.append(head, body);
  wrap.append(table);
  return wrap;
}

async function loadFinancials(ticker, id) {
  financialData = null;
  yahooData = null;
  yahooError = '';
  $('compare-link').disabled = true;
  $('read-metrics').disabled = true;
  $('statement-content').textContent = 'Loading financial statements from SEC…';
  try {
    const data = await request('/api/financials?' + new URLSearchParams({ticker}));
    if (id !== searchId) return;
    financialData = data;
    const container = $('statement-content');
    container.replaceChildren();
    if (!data.years.length) {
      container.textContent = 'No annual financial periods were found.';
      return;
    }
    Object.entries(statementRows).forEach(([title, rows]) => {
      const section = element('section', '', 'statement');
      section.append(element('h3', title), dataTable(rows, data.years, (y, label) => {
        const value = y.values[label];
        const perShare = label === 'Diluted earnings per share' || label === 'Dividends per share';
        return number(value, label === 'Common shares outstanding' ? '' : y.currency, !perShare);
      }));
      container.append(section);
    });
    container.append(element('p', 'Amounts use the reported currency. N/A indicates an unavailable SEC data tag. Shares are shown as counts.', 'muted'));
    $('read-metrics').disabled = false;
    $('compare-link').disabled = false;
    loadYahoo(ticker, id);
  } catch (error) {
    if (id === searchId) $('statement-content').textContent = 'Financial statements could not be loaded: ' + error.message;
  }
}

async function loadYahoo(ticker, id) {
  try {
    const data = await request('/api/yahoo-reference?' + new URLSearchParams({ticker}));
    if (id !== searchId) return;
    yahooData = data;
  } catch (error) {
    if (id === searchId) yahooError = error.message;
  }
  if (id === searchId && $('compare-dialog').open) renderComparison();
}

function renderComparison() {
  const content = $('compare-content');
  content.replaceChildren();
  if (yahooError) {
    content.append(element('p', yahooError + ' Use the Yahoo Finance link to check the figures directly.', 'muted'));
    const retry = element('button', 'Retry comparison', 'report-button');
    retry.addEventListener('click', () => {
      yahooError = '';
      renderComparison();
      loadYahoo(financialData.ticker, searchId);
    });
    content.append(retry);
    return;
  }
  if (!yahooData) {
    content.textContent = 'Loading Yahoo Finance annual statements…';
    return;
  }
  const years = financialData.years;
  const yahooDates = Object.keys(yahooData.statements);
  const matchedDates = Object.fromEntries(years.map(y => {
    const nearest = yahooDates.map(date => ({
      date, gap: Math.abs(Date.parse(date) - Date.parse(y.end)) / 86400000
    })).sort((a, b) => a.gap - b.gap)[0];
    return [y.end, nearest && nearest.gap <= 7 ? nearest.date : null];
  }));
  const labels = Object.values(statementRows).flat();
  let checked = 0, differences = 0;
  const wrap = element('div', '', 'table-wrap');
  const table = element('table');
  const head = element('thead'), header = element('tr');
  ['Line item', 'Period', 'SEC', 'Yahoo', 'Result'].forEach(label => header.append(element('th', label)));
  head.append(header);
  const body = element('tbody');
  labels.forEach(label => years.forEach(y => {
    const sec = y.values[label];
    const yahooDate = matchedDates[y.end];
    const yahoo = yahooDate ? yahooData.statements[yahooDate]?.[label] : null;
    if (sec == null && yahoo == null) return;
    let status = 'Unavailable';
    if (sec != null && yahoo != null) {
      if (!yahooData.currency || yahooData.currency !== y.currency) status = 'Currency unverified';
      else {
        checked++;
        const tolerance = Math.max(Math.abs(sec) * 0.001, label.includes('share') && label !== 'Common shares outstanding' ? 0.01 : 1);
        if (Math.abs(sec - yahoo) <= tolerance) status = 'Match';
        else { status = 'Difference'; differences++; }
      }
    }
    const tr = element('tr');
    const currency = label === 'Common shares outstanding' ? '' : y.currency;
    tr.append(element('th', label), element('td', y.end + (yahooDate && yahooDate !== y.end ? ' / Y: ' + yahooDate : '')), element('td', number(sec, currency)),
      element('td', number(yahoo, yahooData.currency || '')), element('td', status));
    body.append(tr);
  }));
  table.append(head, body);
  wrap.append(table);
  content.append(element('p', checked + ' values checked · ' + differences + ' differences. Matches use a 0.1% tolerance with a small rounding allowance. Yahoo dates within 7 days are shown as Y.', 'muted'), wrap);
}
$('compare-link').addEventListener('click', () => {
  renderComparison();
  $('compare-dialog').showModal();
});
$('close-compare').addEventListener('click', () => $('compare-dialog').close());

function showMetrics() {
  if (!financialData) return;
  const years = financialData.years;
  const container = $('metrics-content');
  container.replaceChildren();
  const inputs = element('div', '', 'price-inputs');
  inputs.append(element('h3', 'Year-end market data'));
  inputs.append(element('p', 'Enter a fiscal-year closing price and, if shares are unavailable, market capitalization in the reported currency. These values stay in this open report.', 'muted'));
  years.forEach(y => {
    const group = element('div', '', 'price-row');
    const priceLabel = element('label', y.end + ' price ');
    const price = element('input');
    price.type = 'number'; price.min = '0'; price.step = 'any'; price.placeholder = y.currency;
    price.value = y.price ?? '';
    price.addEventListener('input', () => { y.inputPrice = price.value ? Number(price.value) : null; renderMetrics(); });
    priceLabel.append(price);
    const capLabel = element('label', 'Market cap ');
    const cap = element('input');
    cap.type = 'number'; cap.min = '0'; cap.step = 'any'; cap.placeholder = 'Full amount';
    cap.value = y.inputCap ?? '';
    cap.addEventListener('input', () => { y.inputCap = cap.value ? Number(cap.value) : null; renderMetrics(); });
    capLabel.append(cap);
    group.append(priceLabel, capLabel);
    inputs.append(group);
  });
  const table = element('div');
  table.id = 'metric-table';
  container.append(table, inputs);
  renderMetrics();
  $('metrics-reader').showModal();
}

function renderMetrics() {
  const years = financialData.years;
  const view = dataTable(metricNames, years, (y, label, i) => {
    let value = y.metrics[label];
    if (i >= 11) {
      const price = y.inputPrice ?? y.price;
      const shares = y.values['Common shares outstanding'];
      const cap = y.inputCap ?? (price > 0 && shares > 0 ? price * shares : null);
      const eps = y.values['Diluted earnings per share'];
      const revenue = y.values['Revenue'];
      const cash = y.values['Cash and cash equivalents'];
      const dividend = y.values['Dividends per share'];
      if (i === 11) value = price > 0 && eps > 0 ? price / eps : null;
      if (i === 12) value = cap > 0 && revenue > 0 ? cap / revenue : null;
      if (i === 13) value = cap > 0 && y.debt != null && cash != null && y.ebitda > 0
        ? (cap + y.debt - cash) / y.ebitda : null;
      if (i === 14) value = price > 0 && dividend != null ? dividend / price : null;
    }
    if (value == null || !Number.isFinite(value)) return 'N/A';
    if (percentMetrics.has(i)) return number(value * 100, '', false) + '%';
    if (moneyMetrics.has(i)) return number(value, y.currency);
    return number(value, '', false) + '×';
  });
  $('metric-table').replaceChildren(view);
}
$('read-metrics').addEventListener('click', showMetrics);
$('close-metrics').addEventListener('click', () => $('metrics-reader').close());
$('sources-link').addEventListener('click', () => $('sources-dialog').showModal());
$('close-sources').addEventListener('click', () => $('sources-dialog').close());
$('search').addEventListener('submit', event => {
  event.preventDefault();
  const ticker = $('ticker').value.trim().toUpperCase();
  if (ticker) search(ticker);
});
document.querySelectorAll('[data-ticker]').forEach(button => {
  button.addEventListener('click', () => {
    $('ticker').value = button.dataset.ticker;
    search(button.dataset.ticker);
  });
});

request('/api/setup').then(data => {
  configured = data.configured;
  $('setup').hidden = configured;
}).catch(error => {
  $('status').textContent = error.message;
});
$('setup-form').addEventListener('submit', async event => {
  event.preventDefault();
  $('setup-error').textContent = '';
  try {
    const response = await fetch('/api/setup', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({name: $('contact-name').value, email: $('contact-email').value})
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error);
    configured = true;
    $('setup').hidden = true;
    if (pendingTicker) {
      const ticker = pendingTicker;
      pendingTicker = '';
      search(ticker);
    }
  } catch (error) {
    $('setup-error').textContent = error.message;
  }
});
