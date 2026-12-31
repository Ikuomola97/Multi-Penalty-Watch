# Multi-Penalty Watch

A Streamlit app that scans men's football fixtures and identifies matches with at least two in-match penalty events (scored and/or missed). Penalty shootouts are excluded.

## Run locally
```bash
pip install -r requirements.txt
streamlit run app.py
```

Set the API-Football key as an environment variable:
```bash
export API_FOOTBALL_KEY="your_key_here"
```

Or add it to Streamlit Secrets (`.streamlit/secrets.toml`):
```toml
API_FOOTBALL_KEY = "your_key_here"
```

## Deploy on Streamlit Community Cloud
1. Create a new GitHub repository, e.g. `multi-penalty-watch`.
2. Upload `app.py`, `requirements.txt`, and this README.
3. Deploy the repository from Streamlit Community Cloud.
4. In app Settings → Secrets, add `API_FOOTBALL_KEY = "your_API_Football_key"`.

## How it works
- Requests fixtures for selected competitions and dates.
- Reads each fixture's event feed.
- Counts converted penalties (normally `Goal` / `Penalty`) and missed penalties (`Missed Penalty`).
- Excludes penalty shootouts.
- Displays matches meeting the minimum threshold, with score, minute, player, team, and outcome.
- Exports results to CSV.

## Important limitations
API-Football event coverage and event labels can vary by league and season. A scan can miss an event if the provider has incomplete event data. Check important results against an official match report. Scanning many leagues over many days can consume API requests quickly; start with a small date range and selected competitions.
