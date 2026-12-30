import re
from datetime import datetime
import requests
import pandas as pd
import streamlit as st

st.set_page_config(page_title="IPO RADAR INDIA", page_icon="📡", layout="wide")
st.title("📡 IPO RADAR INDIA")
st.caption("Live IPO • Subscription • GMP tracker | Refresh every 5 minutes")

def clean(v):
    from html import unescape
    return re.sub(r"<[^>]+>", " ", unescape(str(v or ""))).replace("\\xa0"," ").strip()

def num(v):
    s=clean(v).replace(",","").replace("₹","").replace("%","").strip()
    m=re.search(r"-?\d+(?:\.\d+)?",s)
    return float(m.group()) if m else None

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
    gmp_ref="https://www.investorgain.com/report/live-ipo-gmp/331/ipo/"
    sub_ref="https://www.investorgain.com/report/ipo-subscription-live/333/all/"
    for key,rid,ref in [("GMP",331,gmp_ref),("SUBSCRIPTION",333,sub_ref)]:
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
tabs=st.tabs(["📡 All IPOs","💹 GMP Radar","📊 Subscription","🩺 Data Health"])
with tabs[0]:
    if gmp.empty and subs.empty:
        st.warning("No rows returned by the data provider. See Data Health for the exact error.")
    else:
        frames=[]
        if not gmp.empty: frames.append(gmp)
        if not subs.empty: frames.append(subs)
        merged=frames[0]
        for frame in frames[1:]:
            merged=merged.merge(frame,on="IPO",how="outer",suffixes=("","_subscription"))
        st.dataframe(merged,use_container_width=True,hide_index=True)
with tabs[1]:
    st.subheader("Live Grey Market Premium")
    if gmp.empty: st.warning("No GMP rows returned. This is not the same as GMP = ₹0.")
    else: st.dataframe(gmp,use_container_width=True,hide_index=True)
    st.markdown(f"[Open InvestorGain GMP source]({gmp_ref})")
with tabs[2]:
    if subs.empty: st.warning("No subscription rows returned.")
    else: st.dataframe(subs,use_container_width=True,hide_index=True)
    st.markdown(f"[Open InvestorGain subscription source]({sub_ref})")
with tabs[3]:
    for label in ["GMP","SUBSCRIPTION"]:
        err=data[label+"_ERROR"]
        if err: st.error(f"{label}: FAILED — {err}")
        else: st.success(f"{label}: API OK — {data[label+'_COUNT']} raw rows received")
    st.info("The app now calls the JSON feed used by InvestorGain's own frontend, rather than trying to read JavaScript-rendered HTML tables.")
st.caption("IPO RADAR INDIA • GMP is unofficial, unregulated and not an exchange-confirmed price.")
