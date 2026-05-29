"""
TechPulse Dashboard — Streamlit real-time analytics interface.

Run with:
    streamlit run techpulse/dashboard/app.py
"""

from __future__ import annotations

import os
import sqlite3
from datetime import datetime
from pathlib import Path
import sys

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

# -----------------------------------------------------------------------------
# IMPORTS
# -----------------------------------------------------------------------------

sys.path.append(str(Path(__file__).resolve().parent.parent))

from config.settings import (
    TECH_GIANTS,
    CATEGORY_LABELS,
)

# -----------------------------------------------------------------------------
# PAGE CONFIG
# -----------------------------------------------------------------------------

st.set_page_config(
    page_title="TechPulse Intelligence",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="expanded",
)

# -----------------------------------------------------------------------------
# STYLING
# -----------------------------------------------------------------------------

st.markdown("""
<style>
    .main {
        background: #0a0e1a;
    }

    .metric-card {
        background: #111827;
        border: 1px solid #1f2937;
        border-radius: 12px;
        padding: 16px;
        text-align: center;
    }

    .stApp {
        background-color: #0a0e1a;
        color: #e5e7eb;
    }
</style>
""", unsafe_allow_html=True)

# -----------------------------------------------------------------------------
# DATABASE
# -----------------------------------------------------------------------------

DB_PATH = os.environ.get(
    "SQLITE_DB_PATH",
    "/home/bandyopadhyaya/agentic_workflow/techpulse2/techpulse.db"
)

@st.cache_resource
def get_conn():
    return sqlite3.connect(
        DB_PATH,
        check_same_thread=False
    )

# -----------------------------------------------------------------------------
# HELPERS
# -----------------------------------------------------------------------------

def run_query(query: str) -> pd.DataFrame:
    conn = get_conn()
    return pd.read_sql_query(query, conn)

# -----------------------------------------------------------------------------
# SIDEBAR
# -----------------------------------------------------------------------------

with st.sidebar:
    st.title("⚡ TechPulse")
    st.caption("Real-time tech intelligence")

    st.divider()

    days = st.slider(
        "Analysis window (days)",
        min_value=7,
        max_value=90,
        value=30
    )

    selected_companies = st.multiselect(
        "Filter companies",
        options=[c["ticker"] for c in TECH_GIANTS],
        default=[],
        placeholder="All companies"
    )

    selected_categories = st.multiselect(
        "Filter categories",
        options=list(CATEGORY_LABELS.keys()),
        format_func=lambda x: CATEGORY_LABELS.get(x, x),
        default=[],
        placeholder="All categories"
    )

    st.divider()

    if st.button("🔄 Refresh now"):
        st.cache_data.clear()
        st.rerun()

    st.divider()

    st.caption(
        f"Last updated: {datetime.utcnow().strftime('%H:%M:%S UTC')}"
    )

# -----------------------------------------------------------------------------
# DATA LOADERS
# -----------------------------------------------------------------------------

@st.cache_data(ttl=60)
def load_top_categories(days: int):

    query = f"""
    SELECT
        primary_category,
        COUNT(*) as count,
        AVG(momentum_score) as avg_momentum
    FROM signals
    WHERE classified_at >= datetime('now', '-{days} days')
      AND primary_category IS NOT NULL
    GROUP BY primary_category
    ORDER BY count DESC
    """

    return run_query(query)


@st.cache_data(ttl=60)
def load_heatmap(days: int):

    query = f"""
    SELECT
        company_ticker,
        primary_category as category_id,
        AVG(momentum_score) as avg_momentum
    FROM signals
    WHERE classified_at >= datetime('now', '-{days} days')
      AND primary_category IS NOT NULL
    GROUP BY company_ticker, primary_category
    """

    return run_query(query)


@st.cache_data(ttl=60)
def load_category_trend(days: int):

    query = f"""
    SELECT
        date(classified_at) as day,
        company_ticker,
        primary_category as category_id,
        COUNT(*) as signal_count,
        AVG(momentum_score) as avg_momentum
    FROM signals
    WHERE classified_at >= datetime('now', '-{days} days')
      AND primary_category IS NOT NULL
    GROUP BY day, company_ticker, primary_category
    ORDER BY day ASC
    """

    return run_query(query)


@st.cache_data(ttl=60)
def load_anomalies():

    query = """
    SELECT *
    FROM signals
    WHERE is_anomaly = 1
    ORDER BY classified_at DESC
    LIMIT 20
    """

    return run_query(query)


@st.cache_data(ttl=60)
def load_investments():

    query = """
    SELECT *
    FROM signals
    WHERE investment_amount_usd >= 50000000
    ORDER BY investment_amount_usd DESC
    """

    return run_query(query)


@st.cache_data(ttl=60)
def load_company_summary(ticker: str, days: int):

    query = f"""
    SELECT
        COUNT(*) as total_signals,
        AVG(momentum_score) as avg_momentum,
        AVG(sentiment_score) as avg_sentiment,
        SUM(is_anomaly) as anomaly_count
    FROM signals
    WHERE company_ticker = '{ticker}'
      AND classified_at >= datetime('now', '-{days} days')
    """

    df = run_query(query)

    if df.empty:
        return {}

    return df.iloc[0].to_dict()

# -----------------------------------------------------------------------------
# TABS
# -----------------------------------------------------------------------------

tab_overview, tab_heatmap, tab_trends, tab_anomalies, tab_investments, tab_company = st.tabs([
    "🌐 Overview",
    "🔥 Momentum Heatmap",
    "📈 Category Trends",
    "🚨 Anomalies",
    "💰 Investments",
    "🔍 Company Deep Dive",
])

# -----------------------------------------------------------------------------
# TAB 1 — OVERVIEW
# -----------------------------------------------------------------------------

with tab_overview:

    st.subheader(f"Strategic signal overview — last {days} days")

    df_cats = load_top_categories(days)

    if not df_cats.empty:

        df_cats["label"] = df_cats["primary_category"].map(
            CATEGORY_LABELS
        ).fillna(df_cats["primary_category"])

        col1, col2, col3, col4 = st.columns(4)

        with col1:
            st.metric("Total signals", int(df_cats["count"].sum()))

        # compute overview metrics from the category summary
        try:
            avg_momentum = float(df_cats["avg_momentum"].mean()) if "avg_momentum" in df_cats else 0
        except Exception:
            avg_momentum = 0

        # overall sentiment isn't available in `df_cats` query; default to 0
        avg_sentiment = 0

        with col2:
            st.metric(
                "Avg momentum",
                f"{avg_momentum:.2f}"
            )

        with col3:
            st.metric(
                "Avg sentiment",
                f"{avg_sentiment:.2f}"
            )

        # with col2:
        #     st.metric("Top category", df_cats.iloc[0]["label"])

        # with col3:
        #     avg_momentum = df_cats["avg_momentum"].mean()
        #     st.metric("Avg momentum", f"{avg_momentum:.2f}")

        with col4:
            anomalies = load_anomalies()
            st.metric("Anomalies", len(anomalies))

        fig = px.bar(
            df_cats.head(15),
            x="label",
            y="count",
            color="avg_momentum",
            title="Signal volume by category",
            color_continuous_scale=[
                "#ef4444",
                "#9ca3af",
                "#34d399"
            ]
        )

        fig.update_layout(
            plot_bgcolor="#0a0e1a",
            paper_bgcolor="#0a0e1a",
            font_color="#e5e7eb",
            xaxis_tickangle=-35
        )

        st.plotly_chart(fig, use_container_width=True)

    else:
        st.info("No category data available.")

# -----------------------------------------------------------------------------
# TAB 2 — HEATMAP
# -----------------------------------------------------------------------------

with tab_heatmap:

    st.subheader("Momentum heatmap")

    df_heat = load_heatmap(days)

    if not df_heat.empty:

        if selected_companies:
            df_heat = df_heat[
                df_heat["company_ticker"].isin(selected_companies)
            ]

        if selected_categories:
            df_heat = df_heat[
                df_heat["category_id"].isin(selected_categories)
            ]

        df_heat["category_label"] = df_heat["category_id"].map(
            CATEGORY_LABELS
        ).fillna(df_heat["category_id"])

        pivot = df_heat.pivot_table(
            index="company_ticker",
            columns="category_label",
            values="avg_momentum",
            aggfunc="mean"
        ).fillna(0)

        fig = go.Figure(
            data=go.Heatmap(
                z=pivot.values,
                x=pivot.columns,
                y=pivot.index,
                zmid=0,
                zmin=-1,
                zmax=1,
                colorscale="RdYlGn"
            )
        )

        fig.update_layout(
            plot_bgcolor="#0a0e1a",
            paper_bgcolor="#0a0e1a",
            font_color="#e5e7eb",
            height=600
        )

        st.plotly_chart(fig, use_container_width=True)

    else:
        st.info("No heatmap data available.")

# -----------------------------------------------------------------------------
# TAB 3 — TRENDS
# -----------------------------------------------------------------------------

with tab_trends:

    st.subheader("Category trends")

    df_trend = load_category_trend(days)

    if not df_trend.empty:

        df_trend["day"] = pd.to_datetime(df_trend["day"])

        if selected_companies:
            df_trend = df_trend[
                df_trend["company_ticker"].isin(selected_companies)
            ]

        if selected_categories:
            df_trend = df_trend[
                df_trend["category_id"].isin(selected_categories)
            ]

        df_trend["category_label"] = df_trend["category_id"].map(
            CATEGORY_LABELS
        ).fillna(df_trend["category_id"])

        grouped = df_trend.groupby(
            ["day", "category_label"]
        ).agg(
            signal_count=("signal_count", "sum"),
            avg_momentum=("avg_momentum", "mean")
        ).reset_index()

        fig = px.line(
            grouped,
            x="day",
            y="signal_count",
            color="category_label",
            title="Daily signal volume"
        )

        fig.update_layout(
            plot_bgcolor="#0a0e1a",
            paper_bgcolor="#0a0e1a",
            font_color="#e5e7eb"
        )

        st.plotly_chart(fig, use_container_width=True)

    else:
        st.info("No trend data available.")

# -----------------------------------------------------------------------------
# TAB 4 — ANOMALIES
# -----------------------------------------------------------------------------

with tab_anomalies:

    st.subheader("🚨 Anomaly feed")

    anomalies = load_anomalies()

    if not anomalies.empty:

        for _, row in anomalies.iterrows():

            title = row.get("title", "Untitled")
            company = row.get("company_name", "")
            ticker = row.get("company_ticker", "")

            with st.expander(
                f"🔴 {company} ({ticker}) — {title[:80]}"
            ):

                st.markdown(
                    f"**Key insight:** {row.get('key_insight', '—')}"
                )

                st.markdown(
                    f"**Reason:** {row.get('anomaly_reason', '—')}"
                )

                st.metric(
                    "Momentum",
                    f"{row.get('momentum_score', 0):.2f}"
                )

                st.caption(row.get("classified_at", ""))

    else:
        st.success("No anomalies detected.")

# -----------------------------------------------------------------------------
# TAB 5 — INVESTMENTS
# -----------------------------------------------------------------------------

with tab_investments:

    st.subheader("💰 Investment signals")

    df_inv = load_investments()

    if not df_inv.empty:

        df_inv["amount_bn"] = (
            df_inv["investment_amount_usd"] / 1e9
        )

        fig = px.bar(
            df_inv.head(20),
            x="company_name",
            y="amount_bn",
            color="amount_bn",
            title="Largest investments ($B)",
            hover_data=["title"]
        )

        fig.update_layout(
            plot_bgcolor="#0a0e1a",
            paper_bgcolor="#0a0e1a",
            font_color="#e5e7eb",
            xaxis_tickangle=-35
        )

        st.plotly_chart(fig, use_container_width=True)

        st.dataframe(
            df_inv[[
                "company_name",
                "title",
                "amount_bn",
                "key_insight"
            ]],
            use_container_width=True
        )

    else:
        st.info("No major investments found.")

# -----------------------------------------------------------------------------
# TAB 6 — COMPANY DEEP DIVE
# -----------------------------------------------------------------------------

with tab_company:

    st.subheader("Company deep dive")

    ticker = st.selectbox(
        "Select company",
        options=[c["ticker"] for c in TECH_GIANTS],
        format_func=lambda t: next(
            (
                c["name"]
                for c in TECH_GIANTS
                if c["ticker"] == t
            ),
            t
        )
    )

    if ticker:

        summary = load_company_summary(ticker, days)

        col1, col2, col3, col4 = st.columns(4)

        with col1:
            st.metric(
                "Signals",
                int(summary.get("total_signals", 0))
            )

        avg_momentum = summary.get("avg_momentum") or 0
        avg_sentiment = summary.get("avg_sentiment") or 0

        with col2:
            st.metric(
                "Avg momentum",
                f"{avg_momentum:.2f}"
            )

        # with col2:
        #     st.metric(
        #         "Avg momentum",
        #         f"{summary.get('avg_momentum', 0):.2f}"
            # )

        # with col3:
        #     st.metric(
        #         "Avg sentiment",
        #         f"{summary.get('avg_sentiment', 0):.2f}"
        #     )
        with col3:
            st.metric(
                "Avg sentiment",
                f"{avg_sentiment:.2f}"
            )

        with col4:
            st.metric(
                "Anomalies",
                int(summary.get("anomaly_count", 0) or 0)
            )

        df_company = load_category_trend(days)

        df_company = df_company[
            df_company["company_ticker"] == ticker
        ]

        if not df_company.empty:

            df_company["category_label"] = df_company[
                "category_id"
            ].map(
                CATEGORY_LABELS
            ).fillna(df_company["category_id"])

            grouped = df_company.groupby(
                "category_label"
            ).agg(
                signal_count=("signal_count", "sum")
            ).reset_index()

            fig = px.pie(
                grouped,
                names="category_label",
                values="signal_count",
                title=f"{ticker} signal distribution",
                hole=0.4
            )

            fig.update_layout(
                plot_bgcolor="#0a0e1a",
                paper_bgcolor="#0a0e1a",
                font_color="#e5e7eb"
            )

            st.plotly_chart(fig, use_container_width=True)

        else:
            st.info(f"No data available for {ticker}.")