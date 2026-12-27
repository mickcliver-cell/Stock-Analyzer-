# Stock Analyzer

A local SEC EDGAR filing explorer. Search a US-listed company ticker to view its three most recent annual reports and read their extracted text or open the original SEC filing.

## Run locally

Install Python 3.10 or newer. No third-party packages are required.

Run `python app.py`, open http://localhost:8000, and enter your name and contact email in the setup form. The contact is saved locally in `.sec-agent` and is excluded from Git.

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
