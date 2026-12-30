# IPO RADAR INDIA

A separate Streamlit dashboard for Indian IPOs, subscription data and Grey Market Premium (GMP).

## Run locally

```bash
pip install -r requirements.txt
streamlit run app.py
```

## Deploy on Streamlit Community Cloud

Create a new app, select this repository, branch `main`, and entrypoint `app.py`.

## Data integrity

GMP is unofficial grey-market information, not an exchange-confirmed price. Missing or unverified values must be shown as unavailable, never fabricated. Public sources can change their page structure or restrict automated access, so source and last-fetch time must be displayed.