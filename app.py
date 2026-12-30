import re
import time
from datetime import datetime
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
</style>""",unsafe_allow_html=True)

HEADERS={"User-Agent":"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131 Safari/537.36","Accept-Language":"en-US,en;q=0.9"}
SOURCES={"IPOWatch GMP":"https://ipowatch.in/ipo-grey-market-premium-gmp/","InvestorGain IPO":"https://www.investorgain.com/ipo/","Chittorgarh IPO":"https://www.chittorgarh.com/ipo/ipo_dashboard.asp"}

def norm(s): return re.sub(r"[^a-z0-9]+"," ",str(s).lower()).strip()
def number(v):
    if pd.isna(v): return None
    s=str(v).replace(",","").replace("₹","").replace("%","").strip()
    if s.lower() in {"","-","--","na","n/a","not available","updating"}: return None
    m=re.search(r"-?\d+(?:\.\d+)?",s)
    return float(m.group()) if m else None
def fetch_tables(url):
    try:
        r=requests.get(url,headers=HEADERS,timeout=20); r.raise_for_status()
        return pd.read_html(r.text),None
    except Exception as e: return [],f"{type(e).__name__}: {e}"
def match_col(cols,terms):
    for c in cols:
        if any(t in norm(c) for t in terms): return c
    return None
def scrape_gmp():
    tables,err=fetch_tables(SOURCES["IPOWatch GMP"])
    if err: return pd.DataFrame(),err
    rows=[]
    for df in tables:
        df.columns=[str(c) for c in df.columns]
        name=match_col(df.columns,["ipo","company","name"]); gmp=match_col(df.columns,["gmp","grey market"])
        if not name or not gmp: continue
        price=match_col(df.columns,["price","issue price"]); updated=match_col(df.columns,["updated","last update","date"])
        for _,r in df.iterrows():
            n=str(r.get(name,"")).strip()
            if not n or n.lower()=="nan": continue
            rows.append({"IPO":n,"GMP (₹)":number(r.get(gmp)),"Issue Price":str(r.get(price,"")) if price else "",
                         "Source Updated":str(r.get(updated,"")) if updated else "Not supplied",
                         "GMP Source":"IPOWatch","Source URL":SOURCES["IPOWatch GMP"]})
    if not rows: return pd.DataFrame(),"IPOWatch loaded, but its GMP table format was not recognized."
    return pd.DataFrame(rows).drop_duplicates("IPO"),None
def scrape_subscription(label,url):
    tables,err=fetch_tables(url)
    if err: return pd.DataFrame(),err
    rows=[]
    for df in tables:
        df.columns=[str(c) for c in df.columns]
        name=match_col(df.columns,["ipo name","company","ipo"])
        if not name: continue
        fields={"QIB":["qib"],"NII":["nii","hni"],"Retail":["retail"],"Total Subscription":["total","subscription"],
                "Price Band":["price band","issue price","price"],"Close Date":["close","closing"],"Listing Date":["listing date"]}
        cols={k:match_col(df.columns,v) for k,v in fields.items()}
        for _,r in df.iterrows():
            n=str(r.get(name,"")).strip()
            if not n or n.lower()=="nan": continue
            row={"IPO":n,"IPO Data Source":label,"Source URL":url}
            row.update({k:str(r.get(c,"")) if c else "" for k,c in cols.items()})
            rows.append(row)
    if not rows: return pd.DataFrame(),f"{label} loaded, but its table format was not recognized."
    return pd.DataFrame(rows).drop_duplicates("IPO"),None
@st.cache_data(ttl=600,show_spinner=False)
def load_data(bucket):
    g,ge=scrape_gmp()
    a,ae=scrape_subscription("InvestorGain",SOURCES["InvestorGain IPO"])
    b,be=scrape_subscription("Chittorgarh",SOURCES["Chittorgarh IPO"])
    return g,ge,a,ae,b,be,datetime.now().astimezone().strftime("%d %b %Y, %I:%M:%S %p %Z")

st.markdown("""<div class="hero"><h1>IPO RADAR INDIA</h1>
<div class="sub">Live IPOs • Subscription • Private GMP view • Auto-refresh every 10 min</div>
<div style="margin-top:14px;color:#20C997;font-weight:700">LIVE MONITOR　 •　 MAINBOARD + SME　 •　 GMP TRACKER</div></div>""",unsafe_allow_html=True)
with st.sidebar:
    st.header("⚙️ Radar Settings")
    auto=st.toggle("Auto-refresh every 10 minutes",value=True)
    st.caption("Public sources may delay data or restrict automated requests.")
    if st.button("🔄 Refresh now",use_container_width=True):
        st.cache_data.clear(); st.rerun()
    st.divider()
    st.write("GMP source priority: IPOWatch")
    st.caption("GMP is unofficial grey-market information, not an exchange-confirmed price.")
if auto: st.markdown('<meta http-equiv="refresh" content="600">',unsafe_allow_html=True)
with st.spinner("Fetching IPO and GMP information…"):
    gmp,gerr,ig,ierr,ch,cerr,fetched=load_data(int(time.time()//600))
subs=pd.concat([ig,ch],ignore_index=True) if not ig.empty or not ch.empty else pd.DataFrame()
if not subs.empty: subs=subs.drop_duplicates("IPO",keep="first")
merged=subs.copy()
if not gmp.empty:
    if not merged.empty:
        key=lambda s:re.sub(r"[^a-z0-9]","",str(s).lower())
        gm=gmp.copy(); gm["_key"]=gm.IPO.map(key); merged["_key"]=merged.IPO.map(key)
        merged=merged.merge(gm.drop(columns=["IPO"]),on="_key",how="outer",suffixes=("","_gmp")).drop(columns=["_key"],errors="ignore")
    else: merged=gmp.copy()
metrics=st.columns(4)
for c,v,l in zip(metrics,[len(merged),int(gmp["GMP (₹)"].notna().sum()) if not gmp.empty else 0,len(ig),len(ch)],
                 ["IPO records found","GMP values found","InvestorGain rows","Chittorgarh rows"]):
    c.markdown(f'<div class="metric"><div class="v">{v}</div><div class="l">{l}</div></div>',unsafe_allow_html=True)
st.caption(f"Last fetch attempt: {fetched} · Refresh interval: 10 minutes")
t1,t2,t3,t4=st.tabs(["📡 All IPOs","💹 GMP Radar","📊 Subscription","ℹ️ Data Health"])
with t1:
    if merged.empty: st.warning("IPO tables could not be parsed. Check Data Health.")
    else:
        q=st.text_input("Search IPO",placeholder="Enter company / IPO name")
        view=merged[merged.IPO.astype(str).str.contains(q,case=False,na=False)] if q else merged
        st.dataframe(view,use_container_width=True,hide_index=True)
with t2:
    st.subheader("Latest available Grey Market Premium")
    if gmp.empty:
        st.error("GMP data was not retrieved. No values have been fabricated.")
        if gerr: st.caption(gerr)
    else:
        st.dataframe(gmp.drop(columns=["Source URL"],errors="ignore"),use_container_width=True,hide_index=True)
        st.caption("GMP is unofficial and can change rapidly. Source: IPOWatch. Verify independently.")
with t3:
    if subs.empty: st.warning("Subscription tables were not recognized from public sources.")
    else: st.dataframe(subs,use_container_width=True,hide_index=True)
with t4:
    for label,err,df in [("IPOWatch GMP",gerr,gmp),("InvestorGain IPO",ierr,ig),("Chittorgarh IPO",cerr,ch)]:
        if err: st.error(f"{label}: {err}")
        else: st.success(f"{label}: parsed {len(df)} rows")
    st.info("This starter version parses public webpages. HTML changes and rate limits can interrupt retrieval. Missing GMP means unavailable/unparsed, never zero.")
    st.write("Next development: add additional verified GMP providers, cross-source comparison, GMP history and alerts.")
st.divider()
st.caption("IPO RADAR INDIA · Informational dashboard only · GMP is unofficial.")
