import re
import time
from datetime import datetime
from urllib.parse import urljoin

import pandas as pd
import requests
import streamlit as st

st.set_page_config(page_title="IPO RADAR INDIA", page_icon="📡", layout="wide")

st.markdown("""
<style>
.stApp{background:radial-gradient(circle at 90% 0%,#102343 0,#0B1020 45%);color:#F4F7FB}
.block-container{max-width:1500px;padding-top:2rem}
.hero{background:#121A2C;border:1px solid #334158;border-radius:22px;padding:26px 30px}
.hero h1{font-size:2.5rem;margin:0;color:#F7FAFF}
.sub{color:#A7B0C3;font-size:1.05rem}
.metric{background:#151E32;border:1px solid #2B3850;border-radius:15px;padding:16px}
.metric .v{font-size:1.55rem;font-weight:800;color:#20C997}
.metric .l{color:#A7B0C3;font-size:.88rem}
</style>
""", unsafe_allow_html=True)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}
SOURCES = {
    "IPOWatch GMP": "https://ipowatch.cc/gmp",
    "InvestorGain GMP": "https://www.investorgain.com/report/ipo-gmp-live/331/",
    "InvestorGain Subscription": "https://www.investorgain.com/report/ipo-subscription-live/333/",
}

def norm(value):
    return re.sub(r"[^a-z0-9]+", " ", str(value).lower()).strip()

def find_col(columns, patterns):
    normalized = [(c, norm(c)) for c in columns]
    for pattern in patterns:
        for col, name in normalized:
            if pattern in name:
                return col
    return None

def clean_number(value):
    if pd.isna(value):
        return None
    text = str(value).strip().replace(",", "").replace("₹", "").replace("%", "")
    if text.lower() in {"", "-", "--", "na", "n/a", "not available", "updating", "none"}:
        return None
    match = re.search(r"-?\d+(?:\.\d+)?", text)
    return float(match.group()) if match else None

def fetch_tables(url):
    try:
        response = requests.get(url, headers=HEADERS, timeout=25)
        response.raise_for_status()
        tables = pd.read_html(response.text)
        return tables, None, response.status_code
    except Exception as exc:
        return [], f"{type(exc).__name__}: {exc}", None

def scrape_ipowatch_gmp():
    tables, error, status = fetch_tables(SOURCES["IPOWatch GMP"])
    if error:
        return pd.DataFrame(), error, status
    records = []
    for table in tables:
        table.columns = [str(c) for c in table.columns]
        name_col = find_col(table.columns, ["ipo"])
        gmp_col = find_col(table.columns, ["gmp", "grey market"])
        if name_col is None or gmp_col is None:
            continue
        type_col = find_col(table.columns, ["type", "board"])
        status_col = find_col(table.columns, ["status"])
        band_col = find_col(table.columns, ["band", "price"])
        gain_col = find_col(table.columns, ["gain"])
        listing_col = find_col(table.columns, ["est listing", "listing"])
        for _, row in table.iterrows():
            name = str(row.get(name_col, "")).strip()
            if not name or name.lower() == "nan" or name.lower() == "ipo":
                continue
            records.append({
                "IPO": name,
                "IPO Type": str(row.get(type_col, "")) if type_col else "",
                "IPO Status": str(row.get(status_col, "")) if status_col else "",
                "GMP IPOWatch (₹)": clean_number(row.get(gmp_col)),
                "GMP Gain %": clean_number(row.get(gain_col)) if gain_col else None,
                "Price Band": str(row.get(band_col, "")) if band_col else "",
                "Est. Listing": str(row.get(listing_col, "")) if listing_col else "",
                "GMP Source 1": "IPOWatch",
                "GMP Link 1": SOURCES["IPOWatch GMP"],
            })
    if not records:
        return pd.DataFrame(), "IPOWatch page opened, but no matching GMP table was found.", status
    return pd.DataFrame(records).drop_duplicates("IPO"), None, status

def scrape_investorgain_gmp():
    tables, error, status = fetch_tables(SOURCES["InvestorGain GMP"])
    if error:
        return pd.DataFrame(), error, status
    records = []
    for table in tables:
        table.columns = [str(c) for c in table.columns]
        name_col = find_col(table.columns, ["name", "ipo"])
        gmp_col = find_col(table.columns, ["gmp"])
        if name_col is None or gmp_col is None:
            continue
        price_col = find_col(table.columns, ["price"])
        updated_col = find_col(table.columns, ["updated"])
        close_col = find_col(table.columns, ["close"])
        for _, row in table.iterrows():
            name = str(row.get(name_col, "")).strip()
            if not name or name.lower() == "nan":
                continue
            records.append({
                "IPO": name,
                "GMP InvestorGain (₹)": clean_number(row.get(gmp_col)),
                "Issue Price InvestorGain": str(row.get(price_col, "")) if price_col else "",
                "GMP Updated InvestorGain": str(row.get(updated_col, "")) if updated_col else "",
                "Close Date InvestorGain": str(row.get(close_col, "")) if close_col else "",
                "GMP Source 2": "InvestorGain",
                "GMP Link 2": SOURCES["InvestorGain GMP"],
            })
    if not records:
        return pd.DataFrame(), "InvestorGain GMP page opened, but no matching GMP table was found.", status
    return pd.DataFrame(records).drop_duplicates("IPO"), None, status

def scrape_subscription():
    tables, error, status = fetch_tables(SOURCES["InvestorGain Subscription"])
    if error:
        return pd.DataFrame(), error, status
    records = []
    for table in tables:
        table.columns = [str(c) for c in table.columns]
        name_col = find_col(table.columns, ["name", "ipo"])
        total_col = find_col(table.columns, ["total"])
        qib_col = find_col(table.columns, ["qib"])
        nii_col = find_col(table.columns, ["nii"])
        retail_col = find_col(table.columns, ["rii", "retail"])
        shni_col = find_col(table.columns, ["shni"])
        bhni_col = find_col(table.columns, ["bhni"])
        price_col = find_col(table.columns, ["ipo price", "price"])
        close_col = find_col(table.columns, ["closing date", "close date"])
        if name_col is None or total_col is None:
            continue
        for _, row in table.iterrows():
            name = str(row.get(name_col, "")).strip()
            if not name or name.lower() == "nan":
                continue
            records.append({
                "IPO": name,
                "Total Subscription (x)": clean_number(row.get(total_col)),
                "QIB (x)": clean_number(row.get(qib_col)) if qib_col else None,
                "NII (x)": clean_number(row.get(nii_col)) if nii_col else None,
                "SHNI (x)": clean_number(row.get(shni_col)) if shni_col else None,
                "BHNI (x)": clean_number(row.get(bhni_col)) if bhni_col else None,
                "Retail / RII (x)": clean_number(row.get(retail_col)) if retail_col else None,
                "Issue Price": str(row.get(price_col, "")) if price_col else "",
                "Closing Date": str(row.get(close_col, "")) if close_col else "",
                "Subscription Source": "InvestorGain",
                "Subscription Link": SOURCES["InvestorGain Subscription"],
            })
    if not records:
        return pd.DataFrame(), "InvestorGain subscription page opened, but no matching table was found.", status
    return pd.DataFrame(records).drop_duplicates("IPO"), None, status

def normalize_key(value):
    return re.sub(r"[^a-z0-9]", "", str(value).lower())

@st.cache_data(ttl=300, show_spinner=False)
def load_data(refresh_bucket):
    g1, e1, s1 = scrape_ipowatch_gmp()
    g2, e2, s2 = scrape_investorgain_gmp()
    sub, es, ss = scrape_subscription()
    fetched = datetime.now().astimezone().strftime("%d %b %Y, %I:%M:%S %p %Z")
    return g1, e1, s1, g2, e2, s2, sub, es, ss, fetched

st.markdown("""
<div class="hero">
<h1>IPO RADAR INDIA</h1>
<div class="sub">Live IPOs • Subscription • Multi-source GMP • Auto-refresh every 5 min</div>
<div style="margin-top:14px;color:#20C997;font-weight:700">LIVE MONITOR　 •　 MAINBOARD + SME　 •　 GMP TRACKER</div>
</div>
""", unsafe_allow_html=True)

with st.sidebar:
    st.header("⚙️ Radar Settings")
    auto_refresh = st.toggle("Auto-refresh every 5 minutes", value=True)
    if st.button("🔄 Refresh now", use_container_width=True):
        st.cache_data.clear()
        st.rerun()
    st.divider()
    st.caption("GMP is unofficial grey-market information. We show source and fetch time; a missing quote is not treated as zero.")

if auto_refresh:
    st.markdown('<meta http-equiv="refresh" content="300">', unsafe_allow_html=True)

with st.spinner("Fetching IPO and GMP data from live sources…"):
    g1, e1, s1, g2, e2, s2, subscription, es, ss, fetched = load_data(int(time.time() // 300))

# Merge source records by normalized IPO name, retaining unmatched source rows.
all_gmp = pd.DataFrame()
for frame in [g1, g2]:
    if not frame.empty:
        frame = frame.copy()
        frame["_key"] = frame["IPO"].map(normalize_key)
        all_gmp = frame if all_gmp.empty else pd.merge(all_gmp, frame, on="_key", how="outer", suffixes=("", "_other"))
if not all_gmp.empty:
    if "IPO" not in all_gmp:
        all_gmp["IPO"] = all_gmp.get("IPO_other", "")
    elif "IPO_other" in all_gmp:
        all_gmp["IPO"] = all_gmp["IPO"].fillna(all_gmp["IPO_other"])
    all_gmp = all_gmp.drop(columns=["_key"], errors="ignore")

# Merge subscription data with GMP view.
dashboard = all_gmp.copy()
if not subscription.empty:
    subscription = subscription.copy()
    subscription["_key"] = subscription["IPO"].map(normalize_key)
    if not dashboard.empty:
        dashboard["_key"] = dashboard["IPO"].map(normalize_key)
        dashboard = dashboard.merge(subscription.drop(columns=["IPO"]), on="_key", how="outer", suffixes=("", "_sub"))
        dashboard.drop(columns=["_key"], inplace=True, errors="ignore")
    else:
        dashboard = subscription.drop(columns=["_key"])

gmp_count = 0
if not all_gmp.empty:
    for col in ["GMP IPOWatch (₹)", "GMP InvestorGain (₹)"]:
        if col in all_gmp:
            gmp_count += int(all_gmp[col].notna().sum())
metrics = st.columns(4)
for col, value, label in zip(metrics, [
    len(dashboard),
    gmp_count,
    len(subscription),
    sum(not e for e in [e1, e2] if e is not None)
], ["IPO records", "GMP source values", "Subscription records", "GMP feeds online"]):
    col.markdown(f'<div class="metric"><div class="v">{value}</div><div class="l">{label}</div></div>', unsafe_allow_html=True)

st.caption(f"Last fetch attempt: {fetched} · Data cache: 5 minutes")

tab_all, tab_gmp, tab_sub, tab_health = st.tabs(["📡 All IPOs", "💹 GMP Radar", "📊 Subscription", "ℹ️ Data Health"])
with tab_all:
    if dashboard.empty:
        st.warning("No IPO rows were parsed from the live sources. Open Data Health for source-level errors.")
    else:
        query = st.text_input("Search IPO", placeholder="Enter company / IPO name")
        view = dashboard[dashboard["IPO"].astype(str).str.contains(query, case=False, na=False)] if query else dashboard
        st.dataframe(view.drop(columns=["GMP Link 1", "GMP Link 2", "Subscription Link"], errors="ignore"), use_container_width=True, hide_index=True)
with tab_gmp:
    st.subheader("Latest available GMP — two sources")
    if all_gmp.empty:
        st.error("No GMP feed was parsed in this run. No sample or invented GMP is shown.")
    else:
        display_cols = [c for c in all_gmp.columns if not c.startswith("_") and "Link" not in c]
        st.dataframe(all_gmp[display_cols], use_container_width=True, hide_index=True)
        st.caption("Compare both sources. If a source shows 0 or blank, open the source page to confirm whether it means no quote or a zero premium.")
    st.markdown(f"[Open IPOWatch GMP]({SOURCES['IPOWatch GMP']}) · [Open InvestorGain GMP]({SOURCES['InvestorGain GMP']})")
with tab_sub:
    if subscription.empty:
        st.warning("No subscription rows were parsed.")
    else:
        st.dataframe(subscription.drop(columns=["Subscription Link"], errors="ignore"), use_container_width=True, hide_index=True)
    st.markdown(f"[Open InvestorGain Live Subscription]({SOURCES['InvestorGain Subscription']})")
with tab_health:
    for label, error, status, frame in [
        ("IPOWatch GMP", e1, s1, g1),
        ("InvestorGain GMP", e2, s2, g2),
        ("InvestorGain Subscription", es, ss, subscription),
    ]:
        if error:
            st.error(f"{label}: FAILED — {error}")
        else:
            st.success(f"{label}: OK · HTTP {status} · {len(frame)} rows parsed")
    st.info("If a site changes its HTML, blocks automated access, or serves data through a script, the feed may fail. The dashboard must show the failure rather than invent values.")
st.divider()
st.caption("IPO RADAR INDIA · GMP is unofficial and not exchange-confirmed. For information only.")
