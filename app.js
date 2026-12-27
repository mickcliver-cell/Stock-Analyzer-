const $ = id => document.getElementById(id);
let searchId = 0;
let readerId = 0;
let configured = false;
let pendingTicker = '';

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
    const read = element('button', 'Read report');
    read.addEventListener('click', () => openReport(row, cik));
    const link = element('a', 'SEC filing ↗');
    link.href = row.url;
    link.target = '_blank';
    link.rel = 'noopener noreferrer';
    actions.append(read, link);
    box.append(actions);
  }
  return box;
}

async function openReport(row, cik) {
  const id = ++readerId;
  $('reader-title').textContent = row.form + ' · ' + dateLabel(row.reportDate);
  $('reader-body').textContent = 'Loading filing text from SEC…';
  $('reader').showModal();
  const params = new URLSearchParams({cik, accession: row.accessionNumber, document: row.primaryDocument});
  try {
    const data = await request('/api/report?' + params);
    if (id === readerId) $('reader-body').textContent = data.text || 'No readable text was found. Open the SEC filing for the original document.';
  } catch (error) {
    if (id === readerId) $('reader-body').textContent = error.message + ' Open the SEC filing for the original document.';
  }
}
$('close-reader').addEventListener('click', () => $('reader').close());
$('reader').addEventListener('close', () => { readerId++; });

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
    $('annual').replaceChildren(...data.annual.map(row => card(row, data.cik)));
    $('count').textContent = data.annual.length + ' of 3 reports';
    $('quarter').replaceChildren(...(data.quarter ? [card(data.quarter, data.cik)] : []));
    $('quarter-section').hidden = !data.quarter;
    $('coverage').textContent = data.annual.length < 3
      ? 'Fewer than three annual reports were found in the available SEC history.'
      : 'Annual reports include SEC forms 10-K, 20-F and 40-F. Quarterly coverage uses 10-Q filings.';
    $('status').textContent = '';
    $('results').hidden = false;
  } catch (error) {
    if (id !== searchId) return;
    $('status').className = 'error';
    $('status').textContent = error.message;
  }
}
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
