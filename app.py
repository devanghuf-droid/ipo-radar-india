import re
from datetime import datetime
import requests
import pandas as pd
import streamlit as st

st.set_page_config(page_title="IPO RADAR INDIA", page_icon="📡", layout="wide")
st.title("📡 IPO RADAR INDIA")
st.caption("Live IPO • Subscription • GMP tracker | Refresh every 5 minutes")

GMP_REF = "https://www.investorgain.com/report/live-ipo-gmp/331/ipo/"
SUB_REF = "https://www.investorgain.com/report/ipo-subscription-live/333/all/"

def clean(v):
    from html import unescape
    return re.sub(r"<[^>]+>", " ", unescape(str(v or ""))).replace("\xa0"," ").strip()

def num(v):
    s=clean(v).replace(",","").replace("₹","").replace("%","").strip()
    m=re.search(r"-?\d+(?:\.\d+)?",s)
    return float(m.group()) if m else None

def parse_gmp_value(value):
    # InvestorGain sends GMP as HTML, e.g. &#8377;<b>45</b> (12%).
    from html import unescape
    raw = unescape(str(value or "")).replace("\xa0", " ")
    text = clean(raw)
    if not text or text.strip() in {"-", "--", "N/A", "None"}:
        return None, None, "Not quoted"
    match = re.search(r"₹\s*<b[^>]*>(.*?)</b>\s*\(([^)]*)\)", raw, re.I)
    if match:
        value_num = num(match.group(1))
        pct_num = num(match.group(2))
        return value_num, pct_num, text
    # Fallback for plain text / changed HTML markup.
    match = re.search(r"₹\s*(-?\d+(?:\.\d+)?)\s*\(([-+]?\d+(?:\.\d+)?)\s*%\)", text, re.I)
    if match:
        return float(match.group(1)), float(match.group(2)), text
    # Some source responses provide only the premium number without percent.
    match = re.search(r"₹\s*(-?\d+(?:\.\d+)?)", text)
    if match:
        return float(match.group(1)), None, text
    return None, None, text or "Not quoted"

def get_report(report_id, referer):
    now=datetime.now()
    fy=f"{now.year}-{str(now.year+1)[-2:]}" if now.month>=4 else f"{now.year-1}-{str(now.year)[-2:]}"
    url=f"https://webnodejs.investorgain.com/cloud/v2/report/data-read/{report_id}/1/{now.month}/{now.year}/{fy}/0/all"
    headers={"User-Agent":"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131 Safari/537.36",
             "Accept":"application/json, text/plain, */*","Origin":"https://www.investorgain.com","Referer":referer}
    response=requests.get(url,headers=headers,params={"search":""},timeout=25)
    response.raise_for_status()
    data=response.json()
    return data.get("reportTableData",[]),data

@st.cache_data(ttl=300,show_spinner=False)
def load():
    output={}
    for key,rid,ref in [("GMP",331,GMP_REF),("SUBSCRIPTION",333,SUB_REF)]:
        try:
            rows,payload=get_report(rid,ref)
            output[key]=rows
            output[key+"_ERROR"]=None
            output[key+"_COUNT"]=len(rows)
        except Exception as exc:
            output[key]=[]
            output[key+"_ERROR"]=f"{type(exc).__name__}: {exc}"
            output[key+"_COUNT"]=0
    output["FETCHED"]=datetime.now().astimezone().strftime("%d %b %Y %I:%M:%S %p %Z")
    return output

with st.sidebar:
    st.subheader("Radar Controls")
    if st.button("🔄 Refresh data",use_container_width=True):
        st.cache_data.clear()
        st.rerun()
    st.caption("Automatic cache refresh: 5 minutes.")
    st.caption("GMP is unofficial grey-market information.")

with st.spinner("Fetching data from InvestorGain live data feed…"):
    data=load()

gmp_rows=data["GMP"]
sub_rows=data["SUBSCRIPTION"]
c1,c2,c3=st.columns(3)
c1.metric("GMP IPO rows",data["GMP_COUNT"])
c2.metric("Subscription rows",data["SUBSCRIPTION_COUNT"])
c3.metric("Data fetch time",data["FETCHED"])
st.divider()

def parse_gmp(rows):
    out=[]
    for r in rows:
        name=clean(r.get("Name",""))
        if not name: continue
        raw=clean(r.get("GMP",""))
        percent_match=re.search(r"\(([-+]?\d+(?:\.\d+)?)\s*%",raw)
        out.append({"IPO":name,"GMP (₹)":num(raw),"GMP Raw":raw or "Not quoted",
                    "GMP %":float(percent_match.group(1)) if percent_match else None,
                    "Status":r.get("~ipo_status1",""),"Category":r.get("~IPO_Category",""),
                    "Price":clean(r.get("Price (₹)","")),"Lot":clean(r.get("Lot","")),
                    "Open":r.get("~Srt_Open",""),"Close":r.get("~Srt_Close",""),
                    "Listing":r.get("~Str_Listing",""),"Updated":clean(r.get("Updated-On",""))})
    return pd.DataFrame(out)

def parse_sub(rows):
    out=[]
    for r in rows:
        name=clean(r.get("Name",""))
        if not name: continue
        out.append({"IPO":name,"Total (x)":num(r.get("Total","")),"QIB (x)":num(r.get("QIB","")),
                    "SHNI (x)":num(r.get("SHNI","")),"BHNI (x)":num(r.get("BHNI","")),
                    "NII (x)":num(r.get("NII","")),"Retail (x)":num(r.get("RII","")),
                    "IPO Price":clean(r.get("IPO Price","")),"Closing Date":clean(r.get("Closing Date",""))})
    return pd.DataFrame(out)

gmp=parse_gmp(gmp_rows)
subs=parse_sub(sub_rows)

# InvestorGain's live IPO feed does not reliably provide GMP.
# Fetch GMP independently from IPO Saathi's server-rendered live table.
ALT_GMP_URL = "https://iposaathi.com/live-ipo/"
ALT_GMP_STATUS = "Not checked"
ALT_GMP_COUNT = 0
ALT_GMP_TABLES = 0
ALT_GMP_HEADERS = []

def normalize_ipo_name(value):
    value = re.sub(r"\\bIPO\\b", "", clean(value), flags=re.I)
    value = re.sub(r"\\b(limited|ltd)\\b", "", value, flags=re.I)
    return re.sub(r"[^a-z0-9]", "", value.lower())

def fetch_alternate_gmp():
    global ALT_GMP_STATUS, ALT_GMP_COUNT, ALT_GMP_TABLES, ALT_GMP_HEADERS
    try:
        response = requests.get(
            ALT_GMP_URL,
            headers={"User-Agent":"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131 Safari/537.36",
                     "Accept":"text/html,application/xhtml+xml"},
            timeout=25
        )
        response.raise_for_status()
        tables = pd.read_html(response.text)
        ALT_GMP_TABLES = len(tables)
        records = []
        for table in tables:
            if isinstance(table.columns, pd.MultiIndex):
                table.columns = [" ".join(str(x) for x in col if str(x) != "nan").strip() for col in table.columns]
            ALT_GMP_HEADERS.extend([str(c) for c in table.columns])
            def col_for(predicate):
                return next((c for c in table.columns if predicate(re.sub(r"\\s+", " ", str(c)).strip().lower())), None)
            name_col = col_for(lambda x: x in {"ipo", "company", "name"} or "ipo name" in x)
            gmp_col = col_for(lambda x: "gmp" in x or "premium" in x)
            board_col = col_for(lambda x: "board" in x or "category" in x)
            if name_col is None or gmp_col is None:
                continue
            for _, row in table.iterrows():
                name = clean(row.get(name_col, ""))
                raw = clean(row.get(gmp_col, ""))
                if not name:
                    continue
                value, pct, display = parse_gmp_value(raw)
                # Preserve a genuine zero quote; never turn missing text into zero.
                if value is None and re.fullmatch(r"\\s*[+]?₹?\\s*0(?:\\.0+)?\\s*", raw):
                    value = 0.0
                records.append({
                    "key": normalize_ipo_name(name), "name": name, "value": value,
                    "percent": pct, "raw": raw or "Not quoted",
                    "board": clean(row.get(board_col, "")) if board_col is not None else "",
                    "source": "IPO Saathi", "source_updated": datetime.now().astimezone().strftime("%d %b %Y %I:%M %p %Z")
                })
        # Keep the latest row for each exact normalized IPO name.
        by_key = {}
        for item in records:
            if item["key"]:
                by_key[item["key"]] = item
        ALT_GMP_COUNT = len(records)
        quoted = sum(x["value"] is not None for x in by_key.values())
        ALT_GMP_STATUS = f"OK — {ALT_GMP_TABLES} HTML tables; {len(by_key)} IPO rows; {quoted} quoted GMP values"
        return list(by_key.values())
    except Exception as exc:
        ALT_GMP_STATUS = f"FAILED — {type(exc).__name__}: {exc}"
        ALT_GMP_COUNT = 0
        ALT_GMP_TABLES = 0
        return []

alternate_gmp = fetch_alternate_gmp()
alt_lookup = {x["key"]: x for x in alternate_gmp if x["key"]}
if not gmp.empty:
    gmp["GMP Source"] = "Not quoted"
    for idx, row in gmp.iterrows():
        key = normalize_ipo_name(row["IPO"])
        match = alt_lookup.get(key)
        if match and pd.isna(row["GMP (₹)"]) and match["value"] is not None:
            gmp.at[idx,"GMP (₹)"] = match["value"]
            gmp.at[idx,"GMP %"] = match["percent"]
            gmp.at[idx,"GMP Raw"] = match["raw"]
            gmp.at[idx,"GMP Source"] = match["source"]
        elif pd.notna(row["GMP (₹)"]):
            gmp.at[idx,"GMP Source"] = "InvestorGain"
        elif match:
            gmp.at[idx,"GMP Raw"] = match["raw"]
            gmp.at[idx,"GMP Source"] = "IPO Saathi — no quote"
        else:
            gmp.at[idx,"GMP Source"] = "No exact source match"

# Keep only currently open IPOs and near-term upcoming issues.
# InvestorGain status codes: O=open, U=upcoming, C=closed.
TODAY = pd.Timestamp.now().normalize()
UPCOMING_DAYS = 45

def as_date(value):
    if value is None or str(value).strip() == "":
        return pd.NaT
    return pd.to_datetime(value, errors="coerce", dayfirst=True)

if not gmp.empty:
    gmp["_open_date"] = gmp["Open"].apply(as_date)
    gmp["_close_date"] = gmp["Close"].apply(as_date)
    gmp["_listing_date"] = gmp["Listing"].apply(as_date)
    gmp["_status_code"] = gmp["Status"].astype(str).str.strip().str.upper()
    date_open = gmp["_open_date"]
    date_close = gmp["_close_date"]
    is_open_by_date = date_open.notna() & (date_open <= TODAY) & (date_close.isna() | (date_close >= TODAY))
    is_upcoming_by_date = date_open.notna() & (date_open > TODAY) & (date_open <= TODAY + pd.Timedelta(days=UPCOMING_DAYS))
    is_open = gmp["_status_code"].eq("O") | is_open_by_date
    is_upcoming = is_upcoming_by_date | (gmp["_status_code"].eq("U") & date_open.isna())
    # Never show closed/listed history; retain only open or near-term upcoming.
    gmp = gmp[(is_open | is_upcoming) & ~gmp["_status_code"].eq("C")].copy()
    gmp["IPO Stage"] = is_open.loc[gmp.index].map({True:"Open"}).fillna("Upcoming")
    gmp["Board"] = gmp["Category"].astype(str).str.upper().apply(
        lambda x: "SME" if "SME" in x else "Mainboard"
    )
    gmp.drop(columns=["_open_date","_close_date","_listing_date","_status_code"], inplace=True, errors="ignore")

if not subs.empty and not gmp.empty:
    subs = subs[subs["IPO"].isin(gmp["IPO"])].copy()
elif not gmp.empty:
    subs = pd.DataFrame(columns=["IPO","Total (x)","QIB (x)","SHNI (x)","BHNI (x)","NII (x)","Retail (x)","IPO Price","Closing Date"])

c1.metric("Open IPOs", int((gmp["IPO Stage"]=="Open").sum()) if not gmp.empty else 0)
c2.metric("Upcoming (45 days)", int((gmp["IPO Stage"]=="Upcoming").sum()) if not gmp.empty else 0)
c3.metric("GMP quoted", int(gmp["GMP (₹)"].notna().sum()) if not gmp.empty else 0)

tabs=st.tabs(["📡 Current Mainboard","🏢 Current SME","🗓️ Upcoming","💹 GMP Radar","📊 Subscription","🩺 Data Health"])
with tabs[0]:
    view = gmp[(gmp["IPO Stage"]=="Open") & (gmp["Board"]=="Mainboard")] if not gmp.empty else gmp
    st.subheader("Currently open Mainboard IPOs")
    if view.empty: st.info("No Mainboard IPO is currently open.")
    else: st.dataframe(view.drop(columns=["Board","IPO Stage"],errors="ignore"),use_container_width=True,hide_index=True)
with tabs[1]:
    view = gmp[(gmp["IPO Stage"]=="Open") & (gmp["Board"]=="SME")] if not gmp.empty else gmp
    st.subheader("Currently open SME IPOs")
    if view.empty: st.info("No SME IPO is currently open.")
    else: st.dataframe(view.drop(columns=["Board","IPO Stage"],errors="ignore"),use_container_width=True,hide_index=True)
with tabs[2]:
    view = gmp[gmp["IPO Stage"]=="Upcoming"] if not gmp.empty else gmp
    st.subheader(f"Upcoming IPOs — next {UPCOMING_DAYS} days")
    if view.empty: st.info("No upcoming IPO found in the next 45 days.")
    else: st.dataframe(view,use_container_width=True,hide_index=True)
with tabs[3]:
    st.subheader("GMP for current and near-term IPOs only")
    if gmp.empty: st.warning("No current/upcoming GMP rows returned. This is not the same as GMP = ₹0.")
    else: st.dataframe(gmp,use_container_width=True,hide_index=True)
    st.markdown(f"[Open InvestorGain GMP source]({GMP_REF})")
with tabs[4]:
    if subs.empty: st.info("No matching current IPO subscription rows.")
    else: st.dataframe(subs,use_container_width=True,hide_index=True)
    st.markdown(f"[Open InvestorGain subscription source]({SUB_REF})")
with tabs[5]:
    for label in ["GMP","SUBSCRIPTION"]:
        err=data[label+"_ERROR"]
        if err: st.error(f"{label}: FAILED — {err}")
        else: st.success(f"{label}: API OK — {data[label+'_COUNT']} raw rows received")
    st.info(f"Filtered to open IPOs and upcoming IPOs opening within {UPCOMING_DAYS} days. Closed/listed historical IPOs are excluded.")
    st.write("Alternate GMP source:", ALT_GMP_STATUS)
    st.write("Alternate source URL:", ALT_GMP_URL)
    st.write("Alternate HTML tables detected:", ALT_GMP_TABLES)
    st.write("Alternate source rows parsed:", ALT_GMP_COUNT)
    st.write("Alternate table headers:", ALT_GMP_HEADERS[:20])
    st.write("Matched alternate GMP quotes:", int(gmp["GMP Source"].eq("IPO Saathi").sum()) if not gmp.empty else 0)
    st.caption("InvestorGain's current IPO board does not expose GMP; alternate quotes are shown with their source label where available.")
    if gmp_rows:
        st.caption("GMP API field diagnostics (first 5 rows)")
        st.write("Available fields:", list(gmp_rows[0].keys()))
        st.dataframe(pd.DataFrame([{
            "IPO raw": clean(row.get("Name","")),
            "GMP raw field": str(row.get("GMP", row.get("~GMP", row.get("GMP (₹)", "FIELD MISSING")))),
            "Parsed GMP": parse_gmp_value(row.get("GMP", row.get("~GMP", row.get("GMP (₹)", ""))))[0]
        } for row in gmp_rows[:5]]), use_container_width=True, hide_index=True)
    else:
        st.warning("The GMP API returned zero rows. Check the API error above.")
st.caption("IPO RADAR INDIA • GMP is unofficial, unregulated and not an exchange-confirmed price.")
