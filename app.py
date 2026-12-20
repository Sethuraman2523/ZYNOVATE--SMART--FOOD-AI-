"""FreshPulse AI — Real-Time Dynamic Food Pricing & Surplus Clearance Engine.

Professional 7-page Streamlit application covering:
1. Overview
2. Dataset Preparation
3. Data Preprocessing
4. Feature Engineering
5. Model Training
6. Demand Prediction
7. Surplus Analysis & API
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict, List

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

# Ensure sibling ML modules are importable regardless of working directory
BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from feature_engineering import (  # noqa: E402
    DAY_INDEX_TO_NAME,
    ENGINEERED_COLUMNS,
    FEATURED_DATASET_PATH,
    PEAK_HOURS,
    load_featured_dataset,
    run_feature_engineering_pipeline,
)
from generate_dataset import (  # noqa: E402
    DEFAULT_DATASET_PATH,
    PRODUCT_CATALOG,
    generate_sales_dataset,
    load_raw_dataset,
)
from predict_demand import (  # noqa: E402
    CONFIG_PATH,
    MODEL_PATH,
    ModelNotReadyError,
    is_model_available,
    predict_batch,
    predict_demand,
)
from preprocessing import (  # noqa: E402
    CLEANED_DATASET_PATH,
    audit_dataset,
    load_cleaned_dataset,
    run_preprocessing_pipeline,
)
from train_model import (  # noqa: E402
    load_model_config,
    train_demand_model,
)

# ---------------------------------------------------------------------------
# Page Configuration & Styling
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="FreshPulse AI | Demand & Surplus Intelligence",
    page_icon="🌿",
    layout="wide",
    initial_sidebar_state="expanded",
)

NAVY = "#0F2442"
NAVY_SOFT = "#1E3A5F"
GREEN = "#16A34A"
GREEN_DARK = "#15803D"
GREEN_BG = "#ECFDF5"
GREEN_BORDER = "#BBF7D0"
AMBER = "#D97706"
AMBER_BG = "#FFFBEB"
AMBER_BORDER = "#FDE68A"
SLATE = "#475569"
MUTED = "#64748B"
BORDER = "#E2E8F0"
CARD_BG = "#F8FAFC"

st.markdown(
    f"""
    <style>
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');

        html, body, [class*="css"] {{
            font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
            color: {NAVY};
        }}

        .stApp {{
            background-color: #FFFFFF;
        }}

        /* Sidebar styling */
        section[data-testid="stSidebar"] {{
            background-color: {CARD_BG};
            border-right: 1px solid {BORDER};
        }}

        section[data-testid="stSidebar"] .stRadio > label {{
            font-weight: 600;
            color: {NAVY};
            font-size: 0.85rem;
            text-transform: uppercase;
            letter-spacing: 0.04em;
        }}

        section[data-testid="stSidebar"] div[role="radiogroup"] label {{
            padding: 0.45rem 0.65rem;
            border-radius: 8px;
            margin-bottom: 2px;
            transition: background-color 0.15s ease;
        }}

        section[data-testid="stSidebar"] div[role="radiogroup"] label:hover {{
            background-color: #EEF2F6;
        }}

        /* Headings */
        h1, h2, h3 {{
            color: {NAVY} !important;
            font-weight: 700 !important;
            letter-spacing: -0.02em;
        }}

        /* Top header band */
        .fp-page-header {{
            padding-bottom: 0.85rem;
            margin-bottom: 1.4rem;
            border-bottom: 1px solid {BORDER};
        }}

        .fp-page-kicker {{
            font-size: 0.78rem;
            font-weight: 700;
            text-transform: uppercase;
            letter-spacing: 0.08em;
            color: {GREEN};
            margin-bottom: 0.25rem;
        }}

        .fp-page-title {{
            font-size: 1.9rem;
            font-weight: 800;
            color: {NAVY};
            margin: 0;
            line-height: 1.2;
        }}

        .fp-page-subtitle {{
            font-size: 0.96rem;
            color: {SLATE};
            margin-top: 0.35rem;
            margin-bottom: 0;
        }}

        /* Metric cards */
        .fp-card {{
            background: #FFFFFF;
            border: 1px solid {BORDER};
            border-radius: 12px;
            padding: 1.15rem 1.25rem;
            height: 100%;
            box-shadow: 0 1px 2px rgba(15, 36, 66, 0.04);
        }}

        .fp-card-accent {{
            border-top: 3px solid {GREEN};
        }}

        .fp-card-label {{
            font-size: 0.78rem;
            font-weight: 600;
            text-transform: uppercase;
            letter-spacing: 0.05em;
            color: {MUTED};
            margin-bottom: 0.4rem;
        }}

        .fp-card-value {{
            font-size: 1.65rem;
            font-weight: 800;
            color: {NAVY};
            line-height: 1.15;
        }}

        .fp-card-value-lg {{
            font-size: 2.35rem;
            font-weight: 800;
            color: {NAVY};
            line-height: 1.1;
        }}

        .fp-card-value-green {{
            color: {GREEN_DARK};
        }}

        .fp-card-hint {{
            font-size: 0.82rem;
            color: {MUTED};
            margin-top: 0.35rem;
        }}

        /* Status pills */
        .fp-badge {{
            display: inline-block;
            padding: 0.22rem 0.65rem;
            border-radius: 999px;
            font-size: 0.78rem;
            font-weight: 600;
            letter-spacing: 0.01em;
        }}

        .fp-badge-done {{
            background: {GREEN_BG};
            color: {GREEN_DARK};
            border: 1px solid {GREEN_BORDER};
        }}

        .fp-badge-pending {{
            background: {AMBER_BG};
            color: {AMBER};
            border: 1px solid {AMBER_BORDER};
        }}

        .fp-badge-info {{
            background: #EFF6FF;
            color: {NAVY_SOFT};
            border: 1px solid #BFDBFE;
        }}

        /* Workflow diagram */
        .fp-workflow {{
            display: flex;
            flex-wrap: wrap;
            align-items: center;
            gap: 0.45rem;
            padding: 1.1rem;
            background: {CARD_BG};
            border: 1px solid {BORDER};
            border-radius: 12px;
            margin: 0.5rem 0 1.25rem 0;
        }}

        .fp-wf-step {{
            padding: 0.5rem 0.85rem;
            border-radius: 8px;
            font-size: 0.84rem;
            font-weight: 600;
            border: 1px solid {BORDER};
            background: #FFFFFF;
            color: {SLATE};
        }}

        .fp-wf-done {{
            background: {GREEN_BG};
            color: {GREEN_DARK};
            border-color: {GREEN_BORDER};
        }}

        .fp-wf-arrow {{
            color: {MUTED};
            font-weight: 700;
            font-size: 0.95rem;
        }}

        /* Prediction hero panel */
        .fp-result-hero {{
            background: linear-gradient(135deg, #F0FDF4 0%, #FFFFFF 100%);
            border: 1px solid {GREEN_BORDER};
            border-left: 4px solid {GREEN};
            border-radius: 12px;
            padding: 1.35rem 1.5rem;
            margin-top: 0.8rem;
            margin-bottom: 1.1rem;
        }}

        /* Primary button */
        div.stButton > button[kind="primary"] {{
            background-color: {GREEN};
            border-color: {GREEN};
            color: #FFFFFF;
            font-weight: 600;
            border-radius: 8px;
            padding: 0.5rem 1.25rem;
        }}

        div.stButton > button[kind="primary"]:hover {{
            background-color: {GREEN_DARK};
            border-color: {GREEN_DARK};
        }}

        /* Clean up spacing */
        .block-container {{
            padding-top: 1.8rem;
            padding-bottom: 2.5rem;
            max-width: 1280px;
        }}
    </style>
    """,
    unsafe_allow_html=True,
)


# ---------------------------------------------------------------------------
# Helpers & Real Pipeline State Detection
# ---------------------------------------------------------------------------
def _get_pipeline_status() -> Dict[str, bool]:
    """Compute real execution status strictly from actual saved artifacts."""
    dataset_ready = DEFAULT_DATASET_PATH.exists() and DEFAULT_DATASET_PATH.stat().st_size > 0
    cleaned_ready = CLEANED_DATASET_PATH.exists() and CLEANED_DATASET_PATH.stat().st_size > 0
    featured_ready = FEATURED_DATASET_PATH.exists() and FEATURED_DATASET_PATH.stat().st_size > 0
    model_ready = is_model_available(MODEL_PATH, CONFIG_PATH)
    has_prediction = st.session_state.get("last_prediction") is not None
    return {
        "dataset": dataset_ready,
        "cleaning": cleaned_ready,
        "features": featured_ready,
        "model": model_ready,
        "prediction": has_prediction,
    }


def _render_header(kicker: str, title: str, subtitle: str) -> None:
    st.markdown(
        f"""
        <div class="fp-page-header">
            <div class="fp-page-kicker">{kicker}</div>
            <h1 class="fp-page-title">{title}</h1>
            <p class="fp-page-subtitle">{subtitle}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _render_metric_card(
    label: str,
    value: str,
    hint: str = "",
    accent: bool = False,
    green_value: bool = False,
    large: bool = False,
) -> None:
    card_cls = "fp-card fp-card-accent" if accent else "fp-card"
    val_cls = "fp-card-value-lg" if large else "fp-card-value"
    if green_value:
        val_cls += " fp-card-value-green"
    hint_html = f'<div class="fp-card-hint">{hint}</div>' if hint else ""
    st.markdown(
        f"""
        <div class="{card_cls}">
            <div class="fp-card-label">{label}</div>
            <div class="{val_cls}">{value}</div>
            {hint_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


def _status_badge(is_done: bool, done_text: str = "Completed", pending_text: str = "Pending") -> str:
    if is_done:
        return f'<span class="fp-badge fp-badge-done">✓ {done_text}</span>'
    return f'<span class="fp-badge fp-badge-pending">○ {pending_text}</span>'


def _apply_clean_plotly_theme(fig: go.Figure, height: int = 380) -> go.Figure:
    fig.update_layout(
        height=height,
        template="plotly_white",
        font=dict(family="Inter, sans-serif", color=NAVY, size=12),
        title_font=dict(color=NAVY, size=15),
        margin=dict(l=24, r=24, t=48, b=28),
        plot_bgcolor="#FFFFFF",
        paper_bgcolor="#FFFFFF",
    )
    fig.update_xaxes(showgrid=True, gridcolor="#F1F5F9", zeroline=False)
    fig.update_yaxes(showgrid=True, gridcolor="#F1F5F9", zeroline=False)
    return fig


def _get_category_options() -> List[str]:
    return sorted({item[1] for item in PRODUCT_CATALOG})


# Initialize persistent session keys
for key, default in {
    "dataset_summary": None,
    "cleaning_report": None,
    "feature_meta": None,
    "model_config": None,
    "last_prediction": None,
}.items():
    if key not in st.session_state:
        st.session_state[key] = default


# ---------------------------------------------------------------------------
# Sidebar Navigation & Real Progress Tracker
# ---------------------------------------------------------------------------
PAGES = [
    "Overview",
    "Dataset Preparation",
    "Data Preprocessing",
    "Feature Engineering",
    "Model Training",
    "Demand Prediction",
    "Surplus Analysis & API",
]

status = _get_pipeline_status()
completed_core_steps = sum(
    [status["dataset"], status["cleaning"], status["features"], status["model"]]
)
total_tracked_steps = 5
completed_tracked = completed_core_steps + (1 if status["prediction"] else 0)

with st.sidebar:
    st.markdown(
        f"""
        <div style="padding: 0.35rem 0 0.85rem 0; border-bottom: 1px solid {BORDER}; margin-bottom: 0.9rem;">
            <div style="font-size: 1.25rem; font-weight: 800; color: {NAVY};">
                🌿 FreshPulse <span style="color: {GREEN};">AI</span>
            </div>
            <div style="font-size: 0.78rem; color: {SLATE}; margin-top: 0.15rem;">
                Demand Prediction &amp; Surplus Intelligence
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    selected_page = st.radio(
        "Navigation",
        PAGES,
        label_visibility="visible",
    )

    st.markdown("<div style='height: 1rem;'></div>", unsafe_allow_html=True)
    st.markdown(
        f"<div style='font-size: 0.78rem; font-weight: 700; text-transform: uppercase; "
        f"letter-spacing: 0.05em; color: {NAVY}; margin-bottom: 0.35rem;'>Pipeline Progress</div>",
        unsafe_allow_html=True,
    )
    st.progress(completed_tracked / total_tracked_steps)
    st.caption(f"{completed_tracked} of {total_tracked_steps} workflow milestones completed")

    step_rows = [
        ("Dataset Generated", status["dataset"]),
        ("Data Cleaned", status["cleaning"]),
        ("Features Engineered", status["features"]),
        ("Model Trained & Saved", status["model"]),
        ("Live Prediction Run", status["prediction"]),
    ]
    for label, done in step_rows:
        icon = "✅" if done else "⬜"
        color = NAVY if done else MUTED
        st.markdown(
            f"<div style='font-size: 0.83rem; color: {color}; padding: 0.16rem 0;'>{icon} {label}</div>",
            unsafe_allow_html=True,
        )


# ---------------------------------------------------------------------------
# PAGE 1: OVERVIEW
# ---------------------------------------------------------------------------
if selected_page == "Overview":
    _render_header(
        "FreshPulse AI",
        "AI-Powered Demand Prediction & Surplus Intelligence",
        "Real-time perishable food demand forecasting and expected surplus quantification powered by XGBoost and FastAPI.",
    )

    # Workflow Diagram (status reflects actual execution)
    st.markdown("#### End-to-End ML Workflow")
    wf_items = [
        ("Dataset", status["dataset"]),
        ("Data Cleaning", status["cleaning"]),
        ("Feature Engineering", status["features"]),
        ("XGBoost Training", status["model"]),
        ("Demand Prediction", status["prediction"]),
        ("Surplus Calculation", status["prediction"]),
        ("API Integration", status["model"]),
    ]
    wf_html_parts = []
    for i, (label, is_done) in enumerate(wf_items):
        cls = "fp-wf-step fp-wf-done" if is_done else "fp-wf-step"
        prefix = "✓ " if is_done else ""
        wf_html_parts.append(f'<span class="{cls}">{prefix}{label}</span>')
        if i < len(wf_items) - 1:
            wf_html_parts.append('<span class="fp-wf-arrow">→</span>')
    st.markdown(f'<div class="fp-workflow">{"".join(wf_html_parts)}</div>', unsafe_allow_html=True)

    # Total records metric (from real CSV if present)
    total_records_text = "0"
    dataset_hint = "No dataset generated yet"
    if status["dataset"]:
        raw_df = load_raw_dataset(DEFAULT_DATASET_PATH)
        total_records_text = f"{len(raw_df):,}"
        dataset_hint = "Simulated training records (sales_dataset.csv)"

    col1, col2, col3 = st.columns(3)
    with col1:
        _render_metric_card(
            "Total Dataset Records",
            total_records_text,
            dataset_hint,
            accent=True,
        )
    with col2:
        if status["model"]:
            cfg = load_model_config(CONFIG_PATH)
            r2_val = f"{cfg['metrics']['r2']:.4f}"
            r2_hint = f"XGBoost Test R² • MAE {cfg['metrics']['mae']:.2f}"
        else:
            r2_val = "—"
            r2_hint = "Model not trained yet"
        _render_metric_card("Model R² Score", r2_val, r2_hint, green_value=status["model"])
    with col3:
        _render_metric_card(
            "Trained Model Artifact",
            "Ready" if status["model"] else "Not Found",
            "demand_model.pkl verified on disk" if status["model"] else "Run Model Training to generate",
            green_value=status["model"],
        )

    st.markdown("<div style='height: 1rem;'></div>", unsafe_allow_html=True)
    st.markdown("#### Live Component Status")

    status_table = [
        ("Dataset Preparation", status["dataset"], "sales_dataset.csv"),
        ("Data Cleaning (Pandas)", status["cleaning"], "cleaned_sales_dataset.csv"),
        ("Feature Engineering", status["features"], "featured_sales_dataset.csv"),
        ("Model Training (XGBoost)", status["model"], "model_config.json"),
        ("Trained Model Artifact", status["model"], "demand_model.pkl"),
    ]
    cols = st.columns(len(status_table))
    for col, (name, done, artifact) in zip(cols, status_table):
        with col:
            st.markdown(
                f"""
                <div class="fp-card">
                    <div class="fp-card-label">{name}</div>
                    <div style="margin: 0.45rem 0;">{_status_badge(done, "Ready", "Pending")}</div>
                    <div class="fp-card-hint"><code>{artifact}</code></div>
                </div>
                """,
                unsafe_allow_html=True,
            )


# ---------------------------------------------------------------------------
# PAGE 2: DATASET PREPARATION
# ---------------------------------------------------------------------------
elif selected_page == "Dataset Preparation":
    _render_header(
        "Step 1 of 6",
        "Dataset Preparation",
        "Generate a reproducible simulated perishable-food retail dataset saved to sales_dataset.csv.",
    )

    st.info(
        "**Simulated Training Data Notice:** When real historical POS sales data is unavailable, "
        "this module generates realistic simulated records across 6 perishable food categories "
        "(Bakery, Dairy, Produce, Prepared Meals, Beverages, Meat & Seafood) with a controlled "
        "share of missing, duplicate, and invalid values so Data Preprocessing can perform genuine cleaning."
    )

    c_ctrl1, c_ctrl2, c_btn = st.columns([2, 1, 1.5])
    with c_ctrl1:
        n_records = st.slider(
            "Base number of simulated records",
            min_value=2500,
            max_value=6000,
            value=3000,
            step=500,
        )
    with c_ctrl2:
        seed = st.number_input("Random seed", min_value=1, max_value=9999, value=42, step=1)
    with c_btn:
        st.markdown("<div style='height: 1.65rem;'></div>", unsafe_allow_html=True)
        generate_clicked = st.button("Generate Dataset", type="primary", use_container_width=True)

    if generate_clicked:
        with st.spinner("Generating realistic simulated sales dataset..."):
            df_gen, summary = generate_sales_dataset(
                n_records=int(n_records),
                seed=int(seed),
                output_path=DEFAULT_DATASET_PATH,
                inject_quality_issues=True,
            )
            st.session_state["dataset_summary"] = summary
        st.success(
            f"Simulated dataset generated and saved to `{DEFAULT_DATASET_PATH.name}` "
            f"({summary['rows']:,} rows × {summary['columns']} columns)."
        )

    if DEFAULT_DATASET_PATH.exists():
        raw_df = load_raw_dataset(DEFAULT_DATASET_PATH)
        m1, m2, m3, m4 = st.columns(4)
        with m1:
            _render_metric_card("Total Rows", f"{len(raw_df):,}", "Includes simulated duplicates", accent=True)
        with m2:
            _render_metric_card("Total Columns", f"{raw_df.shape[1]}", "Required ML schema")
        with m3:
            _render_metric_card("Product Categories", f"{raw_df['product_category'].nunique()}", "Perishable food groups")
        with m4:
            _render_metric_card("Unique Products", f"{raw_df['product_id'].nunique()}", "Across retail catalog")

        st.markdown("#### Dataset Preview (First 15 Records)")
        st.dataframe(raw_df.head(15), use_container_width=True, hide_index=True)

        st.markdown("#### Basic Statistical Summary")
        st.dataframe(raw_df.describe().round(2), use_container_width=True)
    else:
        st.warning("No dataset found yet. Click **Generate Dataset** above to create `sales_dataset.csv`.")


# ---------------------------------------------------------------------------
# PAGE 3: DATA PREPROCESSING
# ---------------------------------------------------------------------------
elif selected_page == "Data Preprocessing":
    _render_header(
        "Step 2 of 6",
        "Data Preprocessing",
        "Audit and clean raw sales records using Pandas: handle missing values, remove duplicates, and validate numeric ranges.",
    )

    if not DEFAULT_DATASET_PATH.exists():
        st.warning("Prerequisite missing: Complete **Dataset Preparation** before running Data Preprocessing.")
        st.stop()

    raw_df_preview = load_raw_dataset(DEFAULT_DATASET_PATH)
    live_audit = audit_dataset(raw_df_preview)

    cleaned_exists = CLEANED_DATASET_PATH.exists()
    cleaned_count_str = f"{len(load_cleaned_dataset(CLEANED_DATASET_PATH)):,}" if cleaned_exists else "—"

    k1, k2, k3, k4, k5 = st.columns(5)
    with k1:
        _render_metric_card("Original Records", f"{live_audit['original_records']:,}", "Raw CSV rows")
    with k2:
        _render_metric_card("Missing Values", f"{live_audit['missing_values_count']:,}", "Across all columns")
    with k3:
        _render_metric_card("Duplicate Records", f"{live_audit['duplicate_records_count']:,}", "Exact duplicate rows")
    with k4:
        _render_metric_card("Invalid Values", f"{live_audit['invalid_values_count']:,}", "Negative / out-of-range")
    with k5:
        _render_metric_card(
            "Cleaned Records",
            cleaned_count_str,
            "Saved cleaned CSV" if cleaned_exists else "Run cleaning below",
            accent=cleaned_exists,
            green_value=cleaned_exists,
        )

    st.markdown("<div style='height: 0.5rem;'></div>", unsafe_allow_html=True)
    if st.button("Run Data Cleaning", type="primary"):
        with st.spinner("Running Pandas cleaning pipeline..."):
            _, cleaned_df, report = run_preprocessing_pipeline(
                input_path=DEFAULT_DATASET_PATH,
                output_path=CLEANED_DATASET_PATH,
            )
            st.session_state["cleaning_report"] = report
        st.success(
            f"Data cleaning complete. Saved {report['cleaned_records']:,} validated records to "
            f"`{CLEANED_DATASET_PATH.name}` with {report['remaining_missing']} remaining missing values."
        )
        st.rerun()

    report = st.session_state.get("cleaning_report")
    if report and report.get("actions_taken"):
        st.markdown("#### Cleaning Operations Executed")
        for action in report["actions_taken"]:
            st.markdown(f"- {action}")

    tab_before, tab_after = st.tabs(["Before Cleaning (Raw)", "After Cleaning (Validated)"])
    with tab_before:
        st.dataframe(raw_df_preview.head(15), use_container_width=True, hide_index=True)
    with tab_after:
        if cleaned_exists:
            cleaned_df_preview = load_cleaned_dataset(CLEANED_DATASET_PATH)
            st.dataframe(cleaned_df_preview.head(15), use_container_width=True, hide_index=True)
        else:
            st.info("Click **Run Data Cleaning** to generate `cleaned_sales_dataset.csv`.")


# ---------------------------------------------------------------------------
# PAGE 4: FEATURE ENGINEERING
# ---------------------------------------------------------------------------
elif selected_page == "Feature Engineering":
    _render_header(
        "Step 3 of 6",
        "Feature Engineering",
        "Create domain-specific demand and urgency features using the exact same module invoked during live inference.",
    )

    if not CLEANED_DATASET_PATH.exists():
        st.warning("Prerequisite missing: Complete **Data Preprocessing** before running Feature Engineering.")
        st.stop()

    cleaned_df = load_cleaned_dataset(CLEANED_DATASET_PATH)

    st.markdown("#### Engineered Features Specification")
    f_cols = st.columns(4)
    specs = [
        ("sales_velocity", "sales_last_24h / 24", "Hourly sales momentum"),
        ("stock_demand_ratio", "stock_quantity / (sales_last_24h + 1)", "Inventory coverage ratio"),
        ("peak_hour_indicator", "1 if peak hour else 0", f"Peak hours: {sorted(PEAK_HOURS)}"),
        ("expiry_urgency", "1 / (1 + hours_to_expiry / 12)", "Bounded 0–1 shelf-life urgency"),
    ]
    for col, (name, formula, desc) in zip(f_cols, specs):
        with col:
            st.markdown(
                f"""
                <div class="fp-card fp-card-accent">
                    <div class="fp-card-label"><code>{name}</code></div>
                    <div style="font-size: 0.86rem; font-weight: 600; color: {NAVY}; margin: 0.35rem 0;">{formula}</div>
                    <div class="fp-card-hint">{desc}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )

    st.markdown("<div style='height: 0.8rem;'></div>", unsafe_allow_html=True)
    if st.button("Generate Features", type="primary"):
        with st.spinner("Computing engineered features..."):
            featured_df, meta = run_feature_engineering_pipeline(
                input_path=CLEANED_DATASET_PATH,
                output_path=FEATURED_DATASET_PATH,
            )
            st.session_state["feature_meta"] = meta
        st.success(
            f"Feature engineering completed. Saved {len(featured_df):,} rows × {featured_df.shape[1]} columns "
            f"to `{FEATURED_DATASET_PATH.name}`."
        )

    if FEATURED_DATASET_PATH.exists():
        featured_df = load_featured_dataset(FEATURED_DATASET_PATH)
        original_cols = list(cleaned_df.columns)
        new_cols = [c for c in ENGINEERED_COLUMNS if c in featured_df.columns]

        c_orig, c_new = st.columns([1.4, 1])
        with c_orig:
            st.markdown("**Original Columns**")
            st.code(", ".join(original_cols), language="text")
        with c_new:
            st.markdown("**Newly Generated Columns**")
            st.code(", ".join(new_cols), language="text")

        st.markdown("#### Final Processed Dataset Preview")
        st.dataframe(featured_df.head(15), use_container_width=True, hide_index=True)
    else:
        st.info("Click **Generate Features** to create `featured_sales_dataset.csv`.")


# ---------------------------------------------------------------------------
# PAGE 5: MODEL TRAINING
# ---------------------------------------------------------------------------
elif selected_page == "Model Training":
    _render_header(
        "Step 4 of 6",
        "XGBoost Model Training",
        "Train an XGBoost Regressor to forecast next 6-hour demand, evaluate real test metrics, and save the model artifact.",
    )

    if not FEATURED_DATASET_PATH.exists():
        st.warning("Prerequisite missing: Complete **Feature Engineering** before training the model.")
        st.stop()

    featured_df = load_featured_dataset(FEATURED_DATASET_PATH)
    cfg = load_model_config(CONFIG_PATH) if is_model_available(MODEL_PATH, CONFIG_PATH) else None

    m1, m2, m3, m4 = st.columns(4)
    with m1:
        _render_metric_card("Algorithm", "XGBoost Regressor", "Gradient boosted decision trees", accent=True)
    with m2:
        _render_metric_card("Dataset Size", f"{len(featured_df):,}", "Target: demand_next_6h")
    with m3:
        _render_metric_card(
            "Training Records",
            f"{cfg['train_records']:,}" if cfg else f"{int(len(featured_df) * 0.8):,}",
            "80% training split",
        )
    with m4:
        _render_metric_card(
            "Testing Records",
            f"{cfg['test_records']:,}" if cfg else f"{len(featured_df) - int(len(featured_df) * 0.8):,}",
            "20% holdout test split",
        )

    st.markdown("<div style='height: 0.75rem;'></div>", unsafe_allow_html=True)
    if st.button("Train XGBoost Model", type="primary"):
        with st.spinner("Training XGBoost Regressor and evaluating on holdout test set..."):
            cfg = train_demand_model(
                featured_path=FEATURED_DATASET_PATH,
                model_path=MODEL_PATH,
                config_path=CONFIG_PATH,
                test_size=0.2,
                random_state=42,
            )
            st.session_state["model_config"] = cfg
        if MODEL_PATH.exists() and MODEL_PATH.stat().st_size > 0 and CONFIG_PATH.exists():
            st.success(
                f"Model Saved Successfully — `{MODEL_PATH.name}` "
                f"({cfg['model_size_bytes'] / 1024:.1f} KB) and `{CONFIG_PATH.name}` verified on disk."
            )
        else:
            st.error("Model training finished but artifact verification failed.")

    if cfg is not None:
        st.markdown("#### Actual Holdout Test Metrics")
        e1, e2, e3, e4 = st.columns(4)
        with e1:
            _render_metric_card("MAE", f"{cfg['metrics']['mae']:.4f}", "Mean Absolute Error (units)", green_value=True)
        with e2:
            _render_metric_card("RMSE", f"{cfg['metrics']['rmse']:.4f}", "Root Mean Squared Error (units)", green_value=True)
        with e3:
            _render_metric_card("R² Score", f"{cfg['metrics']['r2']:.4f}", "Variance explained on test set", accent=True, green_value=True)
        with e4:
            _render_metric_card("Model Status", "Saved", f"{MODEL_PATH.name}", green_value=True)

        chart_l, chart_r = st.columns(2)
        with chart_l:
            imp_df = pd.DataFrame(cfg["feature_importances"]).head(12).sort_values("importance", ascending=True)
            fig_imp = px.bar(
                imp_df,
                x="importance",
                y="feature",
                orientation="h",
                title="Top Feature Importances (XGBoost Gain Weight)",
                color_discrete_sequence=[GREEN],
            )
            fig_imp.update_layout(xaxis_title="Importance Score", yaxis_title="")
            st.plotly_chart(_apply_clean_plotly_theme(fig_imp), use_container_width=True)

        with chart_r:
            avp_df = pd.DataFrame(cfg["actual_vs_predicted_sample"])
            min_v = float(min(avp_df["actual"].min(), avp_df["predicted"].min()))
            max_v = float(max(avp_df["actual"].max(), avp_df["predicted"].max()))
            fig_avp = go.Figure()
            fig_avp.add_trace(
                go.Scatter(
                    x=avp_df["actual"],
                    y=avp_df["predicted"],
                    mode="markers",
                    name="Test Samples",
                    marker=dict(color=GREEN, opacity=0.65, size=7),
                )
            )
            fig_avp.add_trace(
                go.Scatter(
                    x=[min_v, max_v],
                    y=[min_v, max_v],
                    mode="lines",
                    name="Ideal Fit (y = x)",
                    line=dict(color=NAVY, dash="dash", width=2),
                )
            )
            fig_avp.update_layout(
                title="Actual vs. Predicted Demand (Test Set)",
                xaxis_title="Actual Demand (units)",
                yaxis_title="Predicted Demand (units)",
                legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
            )
            st.plotly_chart(_apply_clean_plotly_theme(fig_avp), use_container_width=True)
    else:
        st.info("Click **Train XGBoost Model** to train, evaluate, and save `demand_model.pkl`.")


# ---------------------------------------------------------------------------
# PAGE 6: DEMAND PREDICTION
# ---------------------------------------------------------------------------
elif selected_page == "Demand Prediction":
    _render_header(
        "Step 5 of 6",
        "Demand Prediction",
        "Enter live product attributes to predict customer demand over the next 6 hours using the saved XGBoost model.",
    )

    if not is_model_available(MODEL_PATH, CONFIG_PATH):
        st.error(
            "Trained model not found (`demand_model.pkl`). Please complete **Model Training** "
            "before making live demand predictions."
        )
        st.stop()

    categories = _get_category_options()

    with st.form("prediction_form"):
        c1, c2, c3 = st.columns(3)
        with c1:
            product_id = st.text_input("Product ID", value="PROD-101")
            product_category = st.selectbox("Product Category", options=categories, index=0)
            stock_quantity = st.number_input("Available Stock Quantity", min_value=0, max_value=10000, value=45, step=1)
        with c2:
            selling_price = st.number_input("Selling Price ($)", min_value=0.10, max_value=500.0, value=4.20, step=0.10)
            hour = st.slider("Current Hour (0–23)", min_value=0, max_value=23, value=18)
            day_name = st.selectbox("Day of Week", options=DAY_INDEX_TO_NAME, index=4)
        with c3:
            sales_last_1h = st.number_input("Previous 1-Hour Sales", min_value=0, max_value=1000, value=5, step=1)
            sales_last_24h = st.number_input("Previous 24-Hour Sales", min_value=0, max_value=10000, value=72, step=1)
            hours_to_expiry = st.number_input("Hours Until Expiry", min_value=0.0, max_value=720.0, value=10.0, step=0.5)

        submitted = st.form_submit_button("PREDICT PRODUCT DEMAND", type="primary", use_container_width=True)

    if submitted:
        payload = {
            "product_id": product_id,
            "product_category": product_category,
            "stock_quantity": stock_quantity,
            "selling_price": selling_price,
            "hour": hour,
            "day_of_week": day_name,
            "sales_last_1h": sales_last_1h,
            "sales_last_24h": sales_last_24h,
            "hours_to_expiry": hours_to_expiry,
        }
        try:
            result = predict_demand(payload)
            st.session_state["last_prediction"] = result
            st.session_state["last_prediction_input"] = payload
        except (ModelNotReadyError, ValueError) as exc:
            st.error(f"Prediction failed: {exc}")

    pred = st.session_state.get("last_prediction")
    if pred is not None:
        st.markdown('<div class="fp-result-hero">', unsafe_allow_html=True)
        st.markdown(
            f"<div style='font-size: 0.8rem; font-weight: 700; color: {GREEN_DARK}; "
            f"text-transform: uppercase; letter-spacing: 0.06em; margin-bottom: 0.7rem;'>"
            f"✓ Live Model Output — XGBoost Inference</div>",
            unsafe_allow_html=True,
        )
        r1, r2, r3, r4, r5 = st.columns(5)
        with r1:
            _render_metric_card("Product ID", str(pred["product_id"]), pred["product_category"])
        with r2:
            _render_metric_card("Available Stock", f"{pred['stock_quantity']}", "units on hand")
        with r3:
            _render_metric_card(
                "Predicted Demand",
                f"{pred['predicted_demand']:.2f}",
                "expected units",
                accent=True,
                green_value=True,
                large=True,
            )
        with r4:
            _render_metric_card("Prediction Horizon", pred["prediction_horizon"], "forecast window")
        with r5:
            _render_metric_card("Prediction Status", "Success", "Model artifact verified", green_value=True)
        st.markdown("</div>", unsafe_allow_html=True)

        with st.expander("View Engineered Features Sent to XGBoost"):
            st.json(pred["engineered_features"])
    else:
        st.info("Enter product details above and click **PREDICT PRODUCT DEMAND** to run live inference.")


# ---------------------------------------------------------------------------
# PAGE 7: SURPLUS ANALYSIS & API
# ---------------------------------------------------------------------------
elif selected_page == "Surplus Analysis & API":
    _render_header(
        "Step 6 of 6",
        "Surplus Analysis & API",
        "Quantify expected surplus using surplus_quantity = max(0, stock_quantity - predicted_demand) and integrate via FastAPI.",
    )

    if not is_model_available(MODEL_PATH, CONFIG_PATH):
        st.error(
            "Trained model not found (`demand_model.pkl`). Please complete **Model Training** "
            "before viewing surplus analysis."
        )
        st.stop()

    pred = st.session_state.get("last_prediction")

    if pred is not None:
        stock_q = float(pred["stock_quantity"])
        demand_q = float(pred["predicted_demand"])
        surplus_q = float(pred["surplus_quantity"])
        surplus_pct = float(pred["surplus_percentage"])
        covered_q = min(stock_q, demand_q)

        st.markdown(f"#### Latest Prediction Surplus — `{pred['product_id']}`")
        s1, s2, s3, s4 = st.columns(4)
        with s1:
            _render_metric_card("Available Stock", f"{stock_q:.0f}", "units currently stocked")
        with s2:
            _render_metric_card("Predicted Demand", f"{demand_q:.2f}", "Next 6 hours")
        with s3:
            _render_metric_card(
                "Expected Surplus",
                f"{surplus_q:.2f}",
                "max(0, stock - demand)",
                accent=True,
                green_value=surplus_q == 0,
            )
        with s4:
            _render_metric_card("Surplus Percentage", f"{surplus_pct:.1f}%", "of available stock")

        fig_dist = go.Figure(
            data=[
                go.Bar(
                    name="Expected Units Sold",
                    x=[pred["product_id"]],
                    y=[covered_q],
                    marker_color=NAVY,
                ),
                go.Bar(
                    name="Expected Surplus",
                    x=[pred["product_id"]],
                    y=[surplus_q],
                    marker_color=GREEN,
                ),
            ]
        )
        fig_dist.update_layout(
            barmode="stack",
            title=f"Stock Distribution: {pred['product_id']} (Demand Covered vs. Surplus)",
            yaxis_title="Units",
            xaxis_title="Product",
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        )
        st.plotly_chart(_apply_clean_plotly_theme(fig_dist, height=340), use_container_width=True)
    else:
        st.info("Run a prediction on the **Demand Prediction** page to inspect single-product surplus details here.")

    # Product-wise surplus snapshot using actual model predictions on representative cleaned rows
    if CLEANED_DATASET_PATH.exists():
        st.markdown("#### Product-Wise Surplus Table (Live Model Evaluation)")
        cleaned_df = load_cleaned_dataset(CLEANED_DATASET_PATH)
        sample_products = cleaned_df.drop_duplicates(subset=["product_id"]).head(10)
        batch_inputs = sample_products[
            [
                "product_id",
                "product_category",
                "stock_quantity",
                "selling_price",
                "hour",
                "day_of_week",
                "sales_last_1h",
                "sales_last_24h",
                "hours_to_expiry",
            ]
        ].to_dict(orient="records")
        batch_results = predict_batch(batch_inputs)
        surplus_df = pd.DataFrame(
            [
                {
                    "Product ID": r["product_id"],
                    "Category": r["product_category"],
                    "Available Stock": r["stock_quantity"],
                    "Predicted Demand (6h)": r["predicted_demand"],
                    "Expected Surplus": r["surplus_quantity"],
                    "Surplus %": f"{r['surplus_percentage']:.1f}%",
                    "Horizon": r["prediction_horizon"],
                }
                for r in batch_results
            ]
        )
        st.dataframe(surplus_df, use_container_width=True, hide_index=True)

        fig_batch = go.Figure()
        fig_batch.add_trace(
            go.Bar(
                name="Predicted Demand (6h)",
                x=surplus_df["Product ID"],
                y=surplus_df["Predicted Demand (6h)"],
                marker_color=NAVY,
            )
        )
        fig_batch.add_trace(
            go.Bar(
                name="Expected Surplus",
                x=surplus_df["Product ID"],
                y=surplus_df["Expected Surplus"],
                marker_color=GREEN,
            )
        )
        fig_batch.update_layout(
            barmode="group",
            title="Product-Wise Predicted Demand vs. Expected Surplus",
            yaxis_title="Units",
            xaxis_title="Product ID",
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        )
        st.plotly_chart(_apply_clean_plotly_theme(fig_batch, height=360), use_container_width=True)

    # FastAPI Integration Reference
    st.markdown("#### FastAPI Prediction Endpoint & Backend Integration")
    st.code("uvicorn ML_Model.api:app --reload --port 8000", language="bash")

    api_l, api_r = st.columns(2)
    with api_l:
        st.markdown("**Request — `POST /predict-demand`**")
        sample_req = st.session_state.get("last_prediction_input") or {
            "product_id": "PROD-101",
            "product_category": "Bakery",
            "stock_quantity": 45,
            "selling_price": 4.20,
            "hour": 18,
            "day_of_week": "Friday",
            "sales_last_1h": 5,
            "sales_last_24h": 72,
            "hours_to_expiry": 10.0,
        }
        st.json(sample_req)
    with api_r:
        st.markdown("**Response — JSON Schema**")
        if pred is not None:
            resp_preview = {
                "product_id": pred["product_id"],
                "predicted_demand": pred["predicted_demand"],
                "surplus_quantity": pred["surplus_quantity"],
                "stock_quantity": pred["stock_quantity"],
                "prediction_horizon": pred["prediction_horizon"],
            }
            st.json(resp_preview)
        else:
            st.json(
                {
                    "product_id": "PROD-101",
                    "predicted_demand": "<model output>",
                    "surplus_quantity": "<max(0, stock - demand)>",
                    "stock_quantity": 45,
                    "prediction_horizon": "Next 6 hours",
                }
            )
