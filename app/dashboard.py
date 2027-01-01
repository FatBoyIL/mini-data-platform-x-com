"""Run from the repository root with: streamlit run app/dashboard.py"""

from pathlib import Path

import duckdb
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
WAREHOUSE = ROOT / "data" / "warehouse.duckdb"

st.set_page_config(page_title="Marketing performance", layout="wide")
st.title("Marketing performance")

if not WAREHOUSE.exists():
    st.error("Warehouse not found. Run dbt deps and dbt build from dbt_project first.")
    st.stop()

with duckdb.connect(str(WAREHOUSE), read_only=True) as con:
    # The Bronze view behind the email funnel reads ../data/raw from dbt_project.
    con.execute("set file_search_path = ?", [(ROOT / "dbt_project").as_posix()])
    marketing = con.execute("""
        select
            f.activity_date as "Date",
            d.channel_name as "Channel",
            sum(f.spend_usd) as "Spend",
            sum(f.revenue_usd) as "Revenue",
            sum(f.orders)::bigint as "Orders"
        from main_gold.fct_marketing_daily_star f
        join main_gold.dim_campaign_star d using (campaign_id)
        group by f.activity_date, d.channel_name
        order by f.activity_date
    """).fetchdf()
    events = dict(con.execute("""
        select event_type, count(*)
        from main_silver.stg_email_events
        group by event_type
    """).fetchall())

channels = sorted(marketing["Channel"].unique())
channel = st.sidebar.selectbox("Channel", ["All channels", *channels])
if channel != "All channels":
    marketing = marketing[marketing["Channel"] == channel]

spend = marketing["Spend"].sum()
revenue = marketing["Revenue"].sum()
orders = marketing["Orders"].sum()
cards = st.columns(4)
cards[0].metric("Spend", f"${spend:,.2f}", border=True)
cards[1].metric("Revenue", f"${revenue:,.2f}", border=True)
cards[2].metric("Orders", f"{orders:,}", border=True)
cards[3].metric("Blended ROAS", f"{revenue / spend:.2f}x" if spend else "N/A", border=True)

st.subheader("Daily spend vs. revenue")
daily = marketing.groupby("Date")[["Spend", "Revenue"]].sum()
st.line_chart(daily, y_label="USD", color=["#4361EE", "#0D9488"])

st.subheader("Channel performance")
summary = marketing.groupby("Channel")[["Spend", "Revenue", "Orders"]].sum()
summary["ROAS"] = summary["Revenue"] / summary["Spend"].where(summary["Spend"] > 0)
st.dataframe(
    summary.sort_values("Revenue", ascending=False),
    column_config={
        "Spend": st.column_config.NumberColumn(format="dollar"),
        "Revenue": st.column_config.NumberColumn(format="dollar"),
        "Orders": st.column_config.NumberColumn(format="localized"),
        "ROAS": st.column_config.NumberColumn(format="%.2fx"),
    },
)

st.subheader("Email events funnel")
st.caption("All email campaigns, independent of the channel filter. Percentages are relative to sends.")
sends = events.get("SENT", 0)
for stage in ("SENT", "OPEN", "CLICK"):
    count = events.get(stage, 0)
    share = count / sends if sends else 0
    st.progress(min(share, 1.0), text=f"{stage} · {count:,} ({share:.1%})")
