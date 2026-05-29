"""
TechPulse Dashboard — Streamlit real-time analytics interface.

Run with:
    streamlit run techpulse/dashboard/app.py

Features:
  - Live signal feed (auto-refresh every 60s)
  - Momentum heatmap: company × category
  - Category trend sparklines (30-day)
  - Anomaly alert feed
  - Company deep-dive tab
  - Investment signals table
"""

from __future__ import annotations
import asyncio
import json
import os
from datetime import datetime
import sys
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
sys.path.append(str(Path(__file__).resolve().parent.parent))
from config.settings import (
    DEFAULT_CONFIG, TECH_GIANTS, CATEGORY_LABELS, STRATEGIC_CATEGORIES
)
from storage.store import TimeSeriesStore

# ─────────────────────────────────────────────────────────────────────────────
# PAGE CONFIG
# ─────────────────────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="TechPulse Intelligence",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown("""
<style>
    .main { background: #0a0e1a; }
    .metric-card {
        background: #111827;
        border: 1px solid #1f2937;
        border-radius: 12px;
        padding: 16px;
        text-align: center;
    }
    .anomaly-badge {
        background: #7f1d1d;
        color: #fca5a5;
        padding: 2px 8px;
        border-radius: 4px;
        font-size: 12px;
        font-weight: 600;
    }
    .momentum-surging  { color: #34d399; }
    .momentum-growing  { color: #6ee7b7; }
    .momentum-stable   { color: #9ca3af; }
    .momentum-declining{ color: #f87171; }
    .momentum-collapsing{color: #ef4444; }
</style>
""", unsafe_allow_html=True)


# ─────────────────────────────────────────────────────────────────────────────
# HELPERS
# ─────────────────────────────────────────────────────────────────────────────
def run_async(coro):
    """Run an async coroutine safely inside Streamlit (or normal script)."""
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None

    if loop and loop.is_running():
        # Already inside an event loop (Streamlit/Jupyter)
        return asyncio.run_coroutine_threadsafe(coro, loop).result()
    else:
        return asyncio.run(coro)
    
@st.cache_resource
def get_store() -> TimeSeriesStore:
    db_path = os.environ.get("SQLITE_DB_PATH", "/home/bandyopadhyaya/agentic_workflow/techpulse2/techpulse.db")
    store = TimeSeriesStore(db_path=db_path)
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    loop.run_until_complete(store.connect())
    return store


def run_query(coro):
    # return asyncio.get_event_loop().run_until_complete(coro)
    return run_async(coro)


def momentum_color(score: float) -> str:
    if score >= 0.5:   return "#34d399"
    if score >= 0.2:   return "#6ee7b7"
    if score >= -0.2:  return "#9ca3af"
    if score >= -0.5:  return "#f87171"
    return "#ef4444"


# ─────────────────────────────────────────────────────────────────────────────
# SIDEBAR
# ─────────────────────────────────────────────────────────────────────────────

with st.sidebar:
    st.title("⚡ TechPulse")
    st.caption("Real-time tech intelligence")
    st.divider()

    days = st.slider("Analysis window (days)", 7, 90, 30)
    selected_companies = st.multiselect(
        "Filter companies",
        options=[c["ticker"] for c in TECH_GIANTS],
        default=[],
        placeholder="All companies",
    )
    selected_categories = st.multiselect(
        "Filter categories",
        options=list(CATEGORY_LABELS.keys()),
        format_func=lambda x: CATEGORY_LABELS[x],
        default=[],
        placeholder="All categories",
    )
    st.divider()
    auto_refresh = st.toggle("Auto-refresh (60s)", value=True)
    if auto_refresh:
        st.info("Dashboard refreshes every 60 seconds")
    if st.button("🔄 Refresh now"):
        st.cache_data.clear()
        st.rerun()

    st.divider()
    st.caption(f"Last updated: {datetime.utcnow().strftime('%H:%M:%S UTC')}")


# ─────────────────────────────────────────────────────────────────────────────
# AUTO REFRESH
# ─────────────────────────────────────────────────────────────────────────────

if auto_refresh:
    import time
    if "last_refresh" not in st.session_state:
        st.session_state.last_refresh = time.time()
    if time.time() - st.session_state.last_refresh > 60:
        st.session_state.last_refresh = time.time()
        st.cache_data.clear()
        st.rerun()


# ─────────────────────────────────────────────────────────────────────────────
# DATA LOADING
# ─────────────────────────────────────────────────────────────────────────────

@st.cache_data(ttl=60)
def load_category_trend(days: int):
    store = get_store()
    return run_query(store.get_category_trend(days=days))


@st.cache_data(ttl=60)
def load_anomalies():
    store = get_store()
    return run_query(store.get_anomalies(limit=20))


@st.cache_data(ttl=60)
def load_top_categories(days: int):
    store = get_store()
    return run_query(store.get_top_categories(days=days))


@st.cache_data(ttl=60)
def load_heatmap(days: int):
    store = get_store()
    return run_query(store.get_momentum_heatmap(days=days))


@st.cache_data(ttl=60)
def load_investments():
    store = get_store()
    return run_query(store.get_investment_signals(min_amount_usd=5e7))


# ─────────────────────────────────────────────────────────────────────────────
# MAIN TABS
# ─────────────────────────────────────────────────────────────────────────────

tab_overview, tab_heatmap, tab_trends, tab_anomalies, tab_investments, tab_company = st.tabs([
    "🌐 Overview",
    "🔥 Momentum Heatmap",
    "📈 Category Trends",
    "🚨 Anomalies",
    "💰 Investments",
    "🔍 Company Deep Dive",
])


# ── TAB 1: OVERVIEW ──────────────────────────────────────────────────────────
with tab_overview:
    st.subheader(f"Strategic signal overview — last {days} days")

    top_cats = load_top_categories(days)

    if top_cats:
        df_cats = pd.DataFrame(top_cats)
        df_cats["label"] = df_cats["primary_category"].map(CATEGORY_LABELS).fillna("Unknown")

        col1, col2, col3, col4 = st.columns(4)
        with col1:
            st.metric("Total signals", df_cats["count"].sum())
        with col2:
            top_cat = df_cats.iloc[0]["label"] if not df_cats.empty else "—"
            st.metric("Top category", top_cat)
        with col3:
            avg_mom = df_cats["avg_momentum"].mean()
            st.metric("Avg momentum", f"{avg_mom:.2f}", delta_color="normal")
        with col4:
            anomalies = load_anomalies()
            st.metric("Anomalies detected", len(anomalies))

        st.divider()

        # Category bar chart
        fig = px.bar(
            df_cats.head(15),
            x="label",
            y="count",
            color="avg_momentum",
            color_continuous_scale=["#ef4444", "#9ca3af", "#34d399"],
            color_continuous_midpoint=0,
            range_color=[-1, 1],
            labels={"label": "Category", "count": "Signal Count", "avg_momentum": "Avg Momentum"},
            title="Signal volume by strategic category (colored by momentum)",
        )
        fig.update_layout(
            plot_bgcolor="#0a0e1a",
            paper_bgcolor="#0a0e1a",
            font_color="#e5e7eb",
            xaxis_tickangle=-35,
        )
        st.plotly_chart(fig, use_container_width=True)
    else:
        st.info("No data yet — start the pipeline to populate signals.")


# ── TAB 2: MOMENTUM HEATMAP ──────────────────────────────────────────────────
with tab_heatmap:
    st.subheader("Momentum heatmap — company × category")
    st.caption("Color = average momentum score (green = positive, red = negative)")

    heatmap_data = load_heatmap(days)

    if heatmap_data:
        df_heat = pd.DataFrame(heatmap_data)
        df_heat["category_label"] = df_heat["category_id"].map(CATEGORY_LABELS).fillna(df_heat["category_id"])

        # Filter if user selected companies/categories
        if selected_companies:
            df_heat = df_heat[df_heat["company_ticker"].isin(selected_companies)]
        if selected_categories:
            df_heat = df_heat[df_heat["category_id"].isin(selected_categories)]

        if not df_heat.empty:
            pivot = df_heat.pivot_table(
                index="company_ticker",
                columns="category_label",
                values="avg_momentum",
                aggfunc="mean",
            ).fillna(0)

            fig = go.Figure(data=go.Heatmap(
                z=pivot.values,
                x=pivot.columns.tolist(),
                y=pivot.index.tolist(),
                colorscale=[
                    [0.0, "#7f1d1d"],
                    [0.25, "#ef4444"],
                    [0.5, "#1f2937"],
                    [0.75, "#34d399"],
                    [1.0, "#065f46"],
                ],
                zmid=0,
                zmin=-1,
                zmax=1,
                colorbar=dict(title="Momentum"),
                hoverongaps=False,
                hovertemplate="Company: %{y}<br>Category: %{x}<br>Momentum: %{z:.2f}<extra></extra>",
            ))
            fig.update_layout(
                height=max(400, len(pivot.index) * 22),
                plot_bgcolor="#0a0e1a",
                paper_bgcolor="#0a0e1a",
                font_color="#e5e7eb",
                xaxis=dict(tickangle=-40, tickfont=dict(size=11)),
            )
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("No data matches the current filters.")
    else:
        st.info("No heatmap data yet.")


# ── TAB 3: CATEGORY TRENDS ───────────────────────────────────────────────────
with tab_trends:
    st.subheader("Category signal trends over time")

    trend_data = load_category_trend(days)

    if trend_data:
        df_trend = pd.DataFrame(trend_data)
        df_trend["day"] = pd.to_datetime(df_trend["day"])
        df_trend["category_label"] = df_trend["category_id"].map(CATEGORY_LABELS).fillna(df_trend["category_id"])

        if selected_categories:
            df_trend = df_trend[df_trend["category_id"].isin(selected_categories)]
        if selected_companies:
            df_trend = df_trend[df_trend["company_ticker"].isin(selected_companies)]

        # Daily category aggregation
        df_agg = df_trend.groupby(["day", "category_label"]).agg(
            signal_count=("signal_count", "sum"),
            avg_momentum=("avg_momentum", "mean"),
        ).reset_index()

        fig = px.line(
            df_agg,
            x="day",
            y="signal_count",
            color="category_label",
            title="Daily signal volume per category",
            labels={"signal_count": "Signals/day", "day": "Date", "category_label": "Category"},
        )
        fig.update_layout(
            plot_bgcolor="#0a0e1a",
            paper_bgcolor="#0a0e1a",
            font_color="#e5e7eb",
            legend=dict(orientation="h", y=-0.3),
        )
        st.plotly_chart(fig, use_container_width=True)

        # Momentum over time
        fig2 = px.area(
            df_agg,
            x="day",
            y="avg_momentum",
            color="category_label",
            title="Average momentum per category",
            labels={"avg_momentum": "Avg Momentum", "day": "Date"},
        )
        fig2.update_layout(
            plot_bgcolor="#0a0e1a",
            paper_bgcolor="#0a0e1a",
            font_color="#e5e7eb",
        )
        st.plotly_chart(fig2, use_container_width=True)
    else:
        st.info("No trend data yet.")


# ── TAB 4: ANOMALIES ─────────────────────────────────────────────────────────
with tab_anomalies:
    st.subheader("🚨 Anomaly alert feed")
    st.caption("Signals flagged as strategically significant by the LLM classifier")

    anomalies = load_anomalies()
    if anomalies:
        for a in anomalies:
            ts = a.get("classified_at", "")
            if isinstance(ts, datetime):
                ts = ts.strftime("%Y-%m-%d %H:%M")

            mom = a.get("momentum_score", 0)
            with st.expander(
                f"🔴 {a.get('company_name')} ({a.get('company_ticker')}) — {a.get('title', '')[:80]}...",
                expanded=False,
            ):
                col1, col2 = st.columns([3, 1])
                with col1:
                    st.markdown(f"**Key insight:** {a.get('key_insight', '—')}")
                    st.markdown(f"**Anomaly reason:** {a.get('anomaly_reason', '—')}")
                with col2:
                    st.metric("Momentum", f"{mom:.2f}")
                    st.caption(ts)
    else:
        st.success("No anomalies detected in the current window.")


# ── TAB 5: INVESTMENTS ───────────────────────────────────────────────────────
with tab_investments:
    st.subheader("💰 Investment & M&A signals (≥ $50M)")

    investments = load_investments()
    if investments:
        df_inv = pd.DataFrame(investments)
        df_inv["amount_bn"] = df_inv["investment_amount_usd"] / 1e9
        df_inv["classified_at"] = pd.to_datetime(df_inv["classified_at"])

        # Bar chart of investment amounts
        fig = px.bar(
            df_inv.head(20),
            x="company_name",
            y="amount_bn",
            color="amount_bn",
            color_continuous_scale="Viridis",
            title="Top investment signals by amount (USD billions)",
            labels={"amount_bn": "Amount ($B)", "company_name": "Company"},
            hover_data=["title"],
        )
        fig.update_layout(
            plot_bgcolor="#0a0e1a",
            paper_bgcolor="#0a0e1a",
            font_color="#e5e7eb",
            xaxis_tickangle=-35,
        )
        st.plotly_chart(fig, use_container_width=True)

        # Table
        st.dataframe(
            df_inv[["company_name", "title", "amount_bn", "key_insight", "classified_at"]]
            .rename(columns={"amount_bn": "Amount ($B)", "classified_at": "Date"}),
            use_container_width=True,
            height=350,
        )
    else:
        st.info("No significant investment signals detected yet.")


# ── TAB 6: COMPANY DEEP DIVE ─────────────────────────────────────────────────
with tab_company:
    st.subheader("Company intelligence deep dive")

    ticker = st.selectbox(
        "Select company",
        options=[c["ticker"] for c in TECH_GIANTS],
        format_func=lambda t: next(
            (c["name"] for c in TECH_GIANTS if c["ticker"] == t), t
        ),
    )

    if ticker:
        store = get_store()
        summary = run_query(store.get_company_summary(ticker, days=days))
        company_trend = load_category_trend(days)

        col1, col2, col3, col4 = st.columns(4)
        with col1:
            st.metric("Total signals", summary.get("total_signals", 0))
        with col2:
            mom = summary.get("avg_momentum", 0) or 0
            st.metric("Avg momentum", f"{mom:.2f}")
        with col3:
            sent = summary.get("avg_sentiment", 0) or 0
            st.metric("Avg sentiment", f"{sent:.2f}")
        with col4:
            st.metric("Anomalies", summary.get("anomaly_count", 0))

        # Company category breakdown
        if company_trend:
            df_co = pd.DataFrame([r for r in company_trend if r.get("company_ticker") == ticker])
            if not df_co.empty:
                df_co["category_label"] = df_co["category_id"].map(CATEGORY_LABELS).fillna(df_co["category_id"])
                df_agg = df_co.groupby("category_label").agg(
                    signal_count=("signal_count", "sum"),
                    avg_momentum=("avg_momentum", "mean"),
                ).reset_index().sort_values("signal_count", ascending=False)

                fig = px.pie(
                    df_agg,
                    names="category_label",
                    values="signal_count",
                    title=f"{ticker} — signal distribution by category",
                    hole=0.4,
                )
                fig.update_layout(
                    plot_bgcolor="#0a0e1a",
                    paper_bgcolor="#0a0e1a",
                    font_color="#e5e7eb",
                )
                st.plotly_chart(fig, use_container_width=True)
            else:
                st.info(f"No trend data for {ticker} in the last {days} days.")
