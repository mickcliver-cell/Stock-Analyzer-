# Stock Analyzer

A local SEC EDGAR filing explorer. Search a US-listed company ticker to view its three most recent annual reports and open the original SEC filings.

Search results also display three fiscal years of selected balance sheet, income statement and cash flow line items. **Read report** opens the 15-metric comparison. Data comes from the SEC company facts API and uses reported currencies. Missing or unreported tags appear as N/A.

**Compare with Yahoo** checks available Yahoo Finance annual statement values against SEC figures. Periods within seven days are matched to accommodate fiscal month-end labels. The comparison flags differences above a 0.1% tolerance with a small rounding allowance, and skips comparisons with unverified currencies. Yahoo data can differ in definition and may be unavailable. SEC figures remain primary for statements. Missing SEC line items may be filled from Yahoo when the dates and currencies match, marked ᵞ. The company header links to the ticker's Yahoo financials page.

**Read report** calculates the 15 metrics from Yahoo annual statements and historical prices, and displays year-end stock price and diluted EPS. It displays N/A when inputs are unavailable. Historical prices and dividends are used for valuation metrics when available. EPS may fall back to SEC data, marked ˢ.

## Research bot

Open **Research bot** on a company page for a transparent Buy, Sell, Hold or Insufficient data signal. The score uses annual revenue growth, operating margin changes, free cash flow growth and current trailing P/E versus historical annual P/E when available. At least three factors are required. A score of +2 or higher gives Buy, −2 or lower gives Sell, and other scores give Hold. The bot lists three hypothetical news triggers and links related Yahoo Finance headlines when available. Headlines are not automatically treated as confirmed events. The bot does not place trades or account for personal finances.

If Yahoo's news feed is unavailable, the bot attempts to retrieve headlines from Google News RSS.

## Daily refresh

SEC and Yahoo responses are cached in memory for the current UTC day. An open company page checks for a new UTC day every minute and refreshes the displayed ticker when the tab is visible and no dialog is open. Returning to the tab also checks the date. If the page is closed, the next search fetches that day's data. Restarting the server clears its cache. This refresh runs while the local app is available and does not schedule a background job when the computer or server is off.

## Valuation data and calculations

For automatic year-end closing prices, optionally set an Alpha Vantage API key before starting the server.

```powershell
$env:ALPHAVANTAGE_API_KEY = "your-api-key"
python app.py
```

Full daily price history may require a paid Alpha Vantage plan. Without a key, or if the provider cannot supply history, enter year-end prices and market capitalization directly in the open report. Prices should match the share basis of the reported EPS and dividends. Market capitalization can be calculated from reported year-end shares when available. Inputs are held in the current browser session only.

Revenue growth compares annual revenue with the prior year. Margins divide the corresponding profit by revenue. ROE uses average beginning and ending equity. Current ratio divides current assets by current liabilities. Debt-to-equity uses reported short-term borrowings and current and noncurrent long-term debt. Debt / EBITDA uses the same debt and an EBITDA estimate based on operating income plus depreciation and amortization. Working capital is current assets less current liabilities. FCF is operating cash flow less capital expenditures. P/E uses price divided by diluted EPS. P/S uses market capitalization divided by revenue. EV/EBITDA uses market capitalization plus reported debt less cash, divided by estimated EBITDA. Dividend yield uses annual dividends per share divided by price.

Debt may omit components that a company does not separately tag. Industry-specific disclosures, custom tags and missing data can limit comparability. Valuation ratios are historical estimates and do not account for all enterprise-value adjustments.

## Run locally

Install Python 3.10 or newer and the project dependencies.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

Open http://localhost:8000 and enter your name and contact email in the setup form. The contact is saved locally in `.sec-agent` and is excluded from Git. Yahoo comparisons use the unofficial yfinance library for personal research and are subject to Yahoo availability and terms.

Alternatively, in PowerShell you can set the SEC user agent before starting the server.

```powershell
$env:SEC_USER_AGENT = "Your Name your-email@example.com"
python app.py
```

Open http://localhost:8000. Set `PORT` to change the port. Replace the example contact details with your own. The SEC requests an identifying user agent for automated access.

## Filing selection

The app uses the SEC ticker directory and submissions API. It selects up to three distinct annual reporting periods from 10-K, 20-F and 40-F filings. Amendments are excluded. If no annual report has a period ending in the current UTC calendar year, it also shows the newest 10-Q with a period after the latest annual report. A 10-Q may not exist, especially for foreign issuers. The app does not infer quarterly reports from 6-K filings.

The reader extracts plain text from the primary filing. Tables and formatting may be easier to read in the linked original SEC document. SEC availability and rate limits can affect retrieval. Requests are cached in memory and paced within the local server.

## Tests

```powershell
python -m unittest discover -s tests
```

SEC documentation: https://www.sec.gov/search-filings/edgar-application-programming-interfaces
