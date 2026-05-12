from __future__ import annotations

from pathlib import Path
from html import escape

import numpy as np
import pandas as pd
import plotly.express as px
import streamlit as st

# ============================================================
# Radar Comercial 360º — Diagnóstico de Receita e Anomalias
# MVP para análise comercial de água e esgoto.
# ============================================================

APP_TITLE = "Radar Comercial 360º"
APP_SUBTITLE = "Diagnóstico de Receita e Anomalias"
APP_SIGNATURE = "felipe. / commercial data lab"
DATA_PATH = Path("data") / "Dados - Estudo Micromedição.xlsx"
SUCCESS_RATE = 0.70

ACTION_COSTS = {
    "Análise cadastral": 40.0,
    "Vistoria simples": 80.0,
    "Regularização comercial": 120.0,
    "Inspeção/troca de hidrômetro": 180.0,
}

ANOMALY_WEIGHTS = {
    "Ligação ativa sem faturamento": 5,
    "Água consumida sem esgoto faturado": 5,
    "Faturamento incompatível com consumo": 4,
    "Consumo zero recorrente": 4,
    "Queda brusca de consumo": 3,
    "Consumo atípico baixo": 3,
    "Consumo atípico alto": 2,
}


# ---------------------------
# Funções utilitárias
# ---------------------------
def money(value: float) -> str:
    """Formata valores monetários no padrão brasileiro."""
    if pd.isna(value):
        value = 0
    return f"R$ {value:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def number(value: float) -> str:
    """Formata números com separador de milhar."""
    if pd.isna(value):
        value = 0
    return f"{value:,.0f}".replace(",", ".")


def safe_div(numerator: float, denominator: float, default: float = 0.0) -> float:
    """Evita erros de divisão por zero."""
    if denominator is None or pd.isna(denominator) or denominator == 0:
        return default
    return numerator / denominator


def numeric_series(df: pd.DataFrame, column: str) -> pd.Series:
    """Retorna uma coluna numérica; se ela não existir, retorna zeros."""
    if column not in df.columns:
        return pd.Series(0, index=df.index, dtype="float64")
    return pd.to_numeric(df[column], errors="coerce").fillna(0)


def text_series(df: pd.DataFrame, column: str) -> pd.Series:
    """Retorna uma coluna textual normalizada; se ela não existir, retorna vazio."""
    if column not in df.columns:
        return pd.Series("", index=df.index, dtype="object")
    return df[column].fillna("").astype(str)


@st.cache_data(show_spinner=False)
def load_data(path: Path) -> pd.DataFrame:
    """Carrega a planilha Excel enviada no desafio."""
    return pd.read_excel(path)


def get_monthly_columns(df: pd.DataFrame, base_name: str) -> list[str]:
    """Coleta a coluna atual e as colunas históricas sufixadas com _01 a _12."""
    columns = []
    if base_name in df.columns:
        columns.append(base_name)
    for month in range(1, 13):
        col = f"{base_name}_{month:02d}"
        if col in df.columns:
            columns.append(col)
    return columns


def build_monthly_summary(df: pd.DataFrame) -> pd.DataFrame:
    """Transforma as colunas mensais em um resumo por período."""
    periods = ["Atual"] + [f"M-{i:02d}" for i in range(1, 13)]
    rows = []

    for idx, period in enumerate(periods):
        suffix = "" if idx == 0 else f"_{idx:02d}"
        volume_col = f"VOLUME_FATURADO{suffix}"
        value_col = f"VALOR_TOTAL{suffix}"

        if volume_col in df.columns or value_col in df.columns:
            rows.append(
                {
                    "Período": period,
                    "Volume faturado": numeric_series(df, volume_col).sum(),
                    "Faturamento": numeric_series(df, value_col).sum(),
                }
            )

    return pd.DataFrame(rows)


def choose_action(anomaly_type: str) -> str:
    """Define ação recomendada conforme o tipo de anomalia."""
    if anomaly_type in {"Ligação ativa sem faturamento", "Água consumida sem esgoto faturado"}:
        return "Regularização comercial"
    if anomaly_type in {"Consumo zero recorrente", "Queda brusca de consumo", "Consumo atípico baixo"}:
        return "Inspeção/troca de hidrômetro"
    if anomaly_type == "Faturamento incompatível com consumo":
        return "Vistoria simples"
    return "Análise cadastral"


def classify_priority(loss: float, anomaly_type: str, recurrence: int, payback: float) -> str:
    """Classifica prioridade considerando valor, tipo, recorrência e payback."""
    score = 0
    score += ANOMALY_WEIGHTS.get(anomaly_type, 1)

    if loss >= 300:
        score += 4
    elif loss >= 150:
        score += 3
    elif loss >= 75:
        score += 2
    elif loss > 0:
        score += 1

    if recurrence >= 6:
        score += 3
    elif recurrence >= 3:
        score += 2
    elif recurrence >= 1:
        score += 1

    if payback > 0 and payback <= 1:
        score += 2
    elif payback > 0 and payback <= 3:
        score += 1

    if score >= 9:
        return "Alta prioridade"
    if score >= 6:
        return "Média prioridade"
    return "Baixa prioridade"


def build_opportunities(df: pd.DataFrame, tariff: float) -> pd.DataFrame:
    """Aplica regras simples de anomalia e gera a tabela operacional."""
    opportunities = []

    id_col = "MATRICULA" if "MATRICULA" in df.columns else df.columns[0]
    category = text_series(df, "CATEGORIA_PRINCIPAL")
    water_status = text_series(df, "SIT._LIG_AGUA")
    sewer_status = text_series(df, "SIT._LIG_ESGOTO")
    active_water = water_status.str.contains("ativa", case=False, na=False)
    active_sewer = sewer_status.str.contains("ativa", case=False, na=False)

    current_volume = numeric_series(df, "VOLUME_FATURADO")
    current_real_volume = numeric_series(df, "VOLUME_REAL")
    current_total = numeric_series(df, "VALOR_TOTAL")
    current_water_value = numeric_series(df, "VALOR_AGUA")
    current_sewer_value = numeric_series(df, "VALOR_ESGOTO")

    volume_cols = get_monthly_columns(df, "VOLUME_FATURADO")
    value_cols = get_monthly_columns(df, "VALOR_TOTAL")
    volume_history = df[volume_cols].apply(pd.to_numeric, errors="coerce").fillna(0) if volume_cols else pd.DataFrame(index=df.index)
    value_history = df[value_cols].apply(pd.to_numeric, errors="coerce").fillna(0) if value_cols else pd.DataFrame(index=df.index)

    if not volume_history.empty:
        zero_months = (volume_history == 0).sum(axis=1)
        avg_volume = volume_history.replace(0, np.nan).mean(axis=1).fillna(0)
        historical_avg = volume_history.iloc[:, 1:].replace(0, np.nan).mean(axis=1).fillna(0) if volume_history.shape[1] > 1 else avg_volume
        recent_avg = volume_history.iloc[:, :3].mean(axis=1) if volume_history.shape[1] >= 3 else current_volume
    else:
        zero_months = pd.Series(0, index=df.index)
        avg_volume = current_volume.copy()
        historical_avg = current_volume.copy()
        recent_avg = current_volume.copy()

    # Estatísticas por categoria para identificar consumo atípico.
    comparison = pd.DataFrame({"Categoria": category, "Volume médio": avg_volume})
    cat_mean = comparison.groupby("Categoria")["Volume médio"].transform("mean").replace(0, np.nan)
    cat_std = comparison.groupby("Categoria")["Volume médio"].transform("std").replace(0, np.nan)
    high_threshold = (cat_mean + 2 * cat_std).fillna(cat_mean * 2).fillna(avg_volume.quantile(0.95))
    low_threshold = (cat_mean - 1.5 * cat_std).clip(lower=0).fillna(cat_mean * 0.25).fillna(avg_volume.quantile(0.10))

    def add_opportunity(row_index: int, anomaly_type: str, estimated_volume_diff: float, recurrence: int) -> None:
        loss = max(float(estimated_volume_diff) * tariff, 0.0)
        action = choose_action(anomaly_type)
        cost = ACTION_COSTS.get(action, 80.0)
        annual_gain = loss * 12 * SUCCESS_RATE
        payback = safe_div(cost, loss, 0.0)
        priority = classify_priority(loss, anomaly_type, int(recurrence), payback)

        opportunities.append(
            {
                "Matrícula": df.at[row_index, id_col],
                "Categoria": category.at[row_index],
                "Situação água": water_status.at[row_index],
                "Situação esgoto": sewer_status.at[row_index],
                "Tipo de anomalia": anomaly_type,
                "Perda mensal estimada": round(loss, 2),
                "Ganho anual estimado": round(annual_gain, 2),
                "Custo estimado de ação": round(cost, 2),
                "Payback (meses)": round(payback, 2),
                "Prioridade": priority,
                "Ação recomendada": action,
                "Recorrência": int(recurrence),
                "Volume atual": round(float(current_volume.at[row_index]), 2),
                "Volume médio histórico": round(float(historical_avg.at[row_index]), 2),
            }
        )

    for i in df.index:
        # 1. Consumo zero recorrente.
        if active_water.at[i] and zero_months.at[i] >= 3:
            estimated_diff = historical_avg.at[i] if historical_avg.at[i] > 0 else max(avg_volume.mean(), 10)
            add_opportunity(i, "Consumo zero recorrente", estimated_diff, zero_months.at[i])

        # 2. Queda brusca de consumo.
        if active_water.at[i] and historical_avg.at[i] > 0 and recent_avg.at[i] < historical_avg.at[i] * 0.50:
            add_opportunity(i, "Queda brusca de consumo", historical_avg.at[i] - recent_avg.at[i], 1)

        # 3. Ligação ativa sem faturamento.
        if active_water.at[i] and current_total.at[i] <= 1 and (current_volume.at[i] > 0 or current_real_volume.at[i] > 0):
            reference_volume = max(current_volume.at[i], current_real_volume.at[i], historical_avg.at[i], 10)
            add_opportunity(i, "Ligação ativa sem faturamento", reference_volume, 1)

        # 4. Água consumida sem esgoto faturado.
        if active_water.at[i] and active_sewer.at[i] and current_water_value.at[i] > 0 and current_sewer_value.at[i] <= 1:
            reference_volume = max(current_volume.at[i], historical_avg.at[i], 1)
            add_opportunity(i, "Água consumida sem esgoto faturado", reference_volume * 0.8, 1)

        # 5. Faturamento incompatível com consumo.
        expected_value = current_volume.at[i] * tariff
        if active_water.at[i] and current_volume.at[i] > 0 and current_total.at[i] < expected_value * 0.35:
            add_opportunity(i, "Faturamento incompatível com consumo", current_volume.at[i] * 0.65, 1)

        # 6. Consumo atípico alto.
        if active_water.at[i] and avg_volume.at[i] > high_threshold.at[i] and avg_volume.at[i] > 0:
            add_opportunity(i, "Consumo atípico alto", avg_volume.at[i] - cat_mean.at[i], 1)

        # 7. Consumo atípico baixo.
        if active_water.at[i] and avg_volume.at[i] < low_threshold.at[i] and historical_avg.at[i] > 0:
            add_opportunity(i, "Consumo atípico baixo", max(cat_mean.at[i] - avg_volume.at[i], 0), 1)

    result = pd.DataFrame(opportunities)
    if result.empty:
        return result

    # Consolida matrículas que caíram em mais de uma regra, mantendo uma linha por anomalia.
    result = result.sort_values("Perda mensal estimada", ascending=False).reset_index(drop=True)
    return result


def show_metric(label: str, value: str, help_text: str | None = None) -> None:
    """Exibe um KPI legível, sem corte de texto, seguindo a identidade visual do app."""
    helper = f'<div class="metric-help">{escape(help_text)}</div>' if help_text else ""
    st.markdown(
        f"""
        <div class="metric-card">
            <div class="metric-label">{escape(label)}</div>
            <div class="metric-value">{escape(str(value))}</div>
            {helper}
        </div>
        """,
        unsafe_allow_html=True,
    )


def style_figure(fig):
    """Aplica a identidade visual escura/indie nos gráficos Plotly."""
    fig.update_layout(
        template="plotly_dark",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color="#f8fafc", family="Inter, system-ui, sans-serif"),
        title=dict(font=dict(color="#f8fafc", size=15)),
        margin=dict(l=20, r=20, t=55, b=35),
        legend=dict(bgcolor="rgba(0,0,0,0)"),
    )
    fig.update_xaxes(gridcolor="rgba(148, 163, 184, 0.12)", zerolinecolor="rgba(148, 163, 184, 0.16)")
    fig.update_yaxes(gridcolor="rgba(148, 163, 184, 0.12)", zerolinecolor="rgba(148, 163, 184, 0.16)")
    return fig


# ---------------------------
# Interface Streamlit
# ---------------------------
st.set_page_config(
    page_title=f"{APP_TITLE} | {APP_SUBTITLE}",
    page_icon="💧",
    layout="wide",
)

st.markdown(
    """
    <style>
        :root {
            --bg: #020204;
            --panel: #0a0a10;
            --panel-2: #11111b;
            --line: rgba(168, 85, 247, 0.28);
            --purple: #a855f7;
            --purple-soft: rgba(168, 85, 247, 0.15);
            --cyan: #22d3ee;
            --text: #f8fafc;
            --muted: #a1a1aa;
        }

        [data-testid="stAppViewContainer"] {
            background:
                radial-gradient(circle at 78% 12%, rgba(168, 85, 247, 0.14), transparent 28rem),
                radial-gradient(circle at 18% 35%, rgba(34, 211, 238, 0.08), transparent 24rem),
                linear-gradient(180deg, #030305 0%, #050509 55%, #020204 100%);
            color: var(--text);
        }

        .main .block-container {
            padding-top: 4.5rem;
            padding-bottom: 3rem;
            max-width: 1120px;
        }

        [data-testid="stSidebar"] {
            background: #090910;
            border-right: 1px solid rgba(255, 255, 255, 0.08);
        }

        [data-testid="stSidebar"] h2,
        [data-testid="stSidebar"] label,
        [data-testid="stSidebar"] p {
            color: #f8fafc !important;
        }

        div[data-baseweb="select"] > div {
            background: #11111b !important;
            border: 1px solid rgba(168, 85, 247, 0.22) !important;
            border-radius: 0.75rem !important;
        }

        .stMultiSelect [data-baseweb="tag"] {
            background: rgba(168, 85, 247, 0.84) !important;
            color: white !important;
            border-radius: 999px !important;
        }

        .hero {
            display: grid;
            grid-template-columns: minmax(0, 1.25fr) minmax(280px, 0.75fr);
            gap: 1.2rem;
            align-items: stretch;
            margin-bottom: 1.5rem;
        }

        .hero-left {
            padding: 0.2rem 0 0.6rem 0;
        }

        .brand-line {
            color: var(--muted);
            font-size: 0.82rem;
            letter-spacing: 0.08em;
            text-transform: lowercase;
            margin-bottom: 1rem;
        }

        .hero h1 {
            font-size: clamp(2.3rem, 6vw, 4.8rem);
            line-height: 0.92;
            letter-spacing: -0.075em;
            margin: 0;
            color: #fff;
            font-weight: 900;
        }

        .hero h1 span {
            display: block;
            background: linear-gradient(90deg, #ffffff, #d8b4fe 52%, #67e8f9);
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
        }

        .hero-subtitle {
            max-width: 720px;
            color: #d4d4d8;
            font-size: 1.02rem;
            line-height: 1.75;
            margin-top: 1.2rem;
        }

        .hero-actions {
            display: flex;
            flex-wrap: wrap;
            gap: 0.75rem;
            margin-top: 1.25rem;
        }

        .pill {
            border: 1px solid rgba(168, 85, 247, 0.48);
            background: rgba(168, 85, 247, 0.12);
            color: #f5f3ff;
            padding: 0.5rem 0.8rem;
            border-radius: 999px;
            font-size: 0.84rem;
            box-shadow: 0 0 28px rgba(168, 85, 247, 0.16);
        }

        .terminal-card {
            background: linear-gradient(180deg, rgba(168, 85, 247, 0.16), rgba(10, 10, 16, 0.92));
            border: 1px solid rgba(168, 85, 247, 0.28);
            border-radius: 1.6rem;
            padding: 1rem;
            box-shadow: 0 0 60px rgba(168, 85, 247, 0.18);
        }

        .terminal-inner {
            background: #050508;
            border: 1px solid rgba(255,255,255,0.08);
            border-radius: 1.1rem;
            padding: 1rem;
            min-height: 235px;
            font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
            color: #f8fafc;
        }

        .dots { display: flex; gap: 0.45rem; margin-bottom: 1rem; }
        .dot { width: 0.55rem; height: 0.55rem; border-radius: 999px; background: #52525b; }
        .dot:last-child { background: var(--purple); }
        .terminal-line { margin: 0.55rem 0; color: #e5e7eb; font-size: 0.85rem; }
        .terminal-line strong { color: #c084fc; }
        .terminal-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 0.65rem; margin-top: 1rem; }
        .terminal-box { border: 1px solid rgba(255,255,255,0.1); border-radius: 0.8rem; padding: 0.65rem; background: rgba(255,255,255,0.035); }
        .terminal-label { color: #a1a1aa; font-size: 0.62rem; text-transform: uppercase; letter-spacing: 0.12em; }
        .terminal-value { color: #fff; font-size: 0.82rem; margin-top: 0.2rem; }

        div[data-testid="stMetric"] {
            background: linear-gradient(180deg, rgba(17, 17, 27, 0.96), rgba(10, 10, 16, 0.96));
            border: 1px solid rgba(168, 85, 247, 0.28);
            padding: 1rem;
            border-radius: 1rem;
            box-shadow: 0 18px 50px rgba(0,0,0,0.24);
        }

        div[data-testid="stMetric"] label,
        div[data-testid="stMetric"] [data-testid="stMetricLabel"],
        div[data-testid="stMetric"] [data-testid="stMetricValue"] {
            color: #f9fafb !important;
        }

        div[data-testid="stMetric"] [data-testid="stMetricLabel"] p {
            color: #c4b5fd !important;
            font-size: 0.8rem !important;
        }

        h1, h2, h3, h4, h5, h6 {
            color: #ffffff !important;
            letter-spacing: -0.04em;
        }

        hr {
            border-color: rgba(255, 255, 255, 0.12) !important;
        }

        .section-card {
            background: linear-gradient(180deg, rgba(17, 17, 27, 0.98), rgba(8, 8, 12, 0.98));
            border: 1px solid rgba(168, 85, 247, 0.25);
            color: #f9fafb;
            padding: 1.2rem 1.35rem;
            border-radius: 1.15rem;
            line-height: 1.75;
            box-shadow: 0 0 40px rgba(168, 85, 247, 0.10);
        }

        .section-card b {
            color: #ffffff;
        }

        .stDataFrame {
            border: 1px solid rgba(255,255,255,0.10);
            border-radius: 1rem;
            overflow: hidden;
        }

        .stDownloadButton button {
            border-radius: 999px;
            border: 1px solid rgba(168, 85, 247, 0.45);
            background: rgba(168, 85, 247, 0.12);
            color: #fff;
        }

        .footer-signature {
            margin-top: 2rem;
            padding-top: 1rem;
            color: #71717a;
            font-size: 0.84rem;
            border-top: 1px solid rgba(255,255,255,0.08);
        }



        .guide-panel {
            margin: 1.5rem 0 1.8rem 0;
            padding: 1.1rem;
            border: 1px solid rgba(168, 85, 247, 0.24);
            border-radius: 1.25rem;
            background: linear-gradient(180deg, rgba(17, 17, 27, 0.92), rgba(8, 8, 12, 0.96));
            box-shadow: 0 0 46px rgba(168, 85, 247, 0.10);
        }

        .guide-title {
            color: #ffffff;
            font-size: 1.08rem;
            font-weight: 800;
            letter-spacing: -0.035em;
            margin-bottom: 0.35rem;
        }

        .guide-text {
            color: #d4d4d8;
            font-size: 0.94rem;
            line-height: 1.65;
            margin-bottom: 1rem;
        }

        .answer-grid {
            display: grid;
            grid-template-columns: repeat(3, minmax(0, 1fr));
            gap: 0.75rem;
        }

        .answer-card {
            border: 1px solid rgba(255,255,255,0.10);
            background: rgba(255,255,255,0.035);
            border-radius: 1rem;
            padding: 0.9rem;
            min-height: 104px;
        }

        .answer-card b {
            display: block;
            color: #ffffff;
            font-size: 0.9rem;
            margin-bottom: 0.35rem;
        }

        .answer-card span {
            color: #c4b5fd;
            font-size: 0.82rem;
            line-height: 1.45;
        }

        .route-list {
            display: grid;
            grid-template-columns: repeat(5, minmax(0, 1fr));
            gap: 0.65rem;
            margin-top: 0.85rem;
        }

        .route-step {
            border: 1px solid rgba(34, 211, 238, 0.22);
            background: rgba(34, 211, 238, 0.055);
            border-radius: 0.95rem;
            padding: 0.78rem;
            color: #e0f2fe;
            font-size: 0.78rem;
            line-height: 1.35;
        }

        .route-step b {
            display: block;
            color: #67e8f9;
            font-size: 0.72rem;
            margin-bottom: 0.25rem;
            text-transform: lowercase;
            letter-spacing: 0.08em;
        }

        .section-intro {
            border-left: 3px solid #a855f7;
            padding: 0.7rem 0 0.7rem 1rem;
            margin: 0.4rem 0 1.25rem 0;
            color: #d4d4d8;
            line-height: 1.65;
            background: linear-gradient(90deg, rgba(168,85,247,0.10), transparent 80%);
            border-radius: 0 0.85rem 0.85rem 0;
        }

        .section-kicker {
            color: #67e8f9;
            font-size: 0.78rem;
            text-transform: lowercase;
            letter-spacing: 0.14em;
            margin-bottom: 0.35rem;
            font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
        }

        .metric-card {
            min-height: 118px;
            background: linear-gradient(180deg, rgba(17, 17, 27, 0.96), rgba(10, 10, 16, 0.96));
            border: 1px solid rgba(168, 85, 247, 0.28);
            padding: 1rem;
            border-radius: 1rem;
            box-shadow: 0 18px 50px rgba(0,0,0,0.24);
            display: flex;
            flex-direction: column;
            justify-content: center;
        }

        .metric-label {
            color: #c4b5fd;
            font-size: 0.78rem;
            line-height: 1.25;
            margin-bottom: 0.45rem;
        }

        .metric-value {
            color: #ffffff;
            font-size: clamp(1.25rem, 2vw, 1.85rem);
            line-height: 1.1;
            font-weight: 800;
            letter-spacing: -0.045em;
            overflow-wrap: anywhere;
        }

        .metric-help {
            color: #a1a1aa;
            font-size: 0.72rem;
            line-height: 1.35;
            margin-top: 0.5rem;
        }

        @media (max-width: 900px) {
            .hero { grid-template-columns: 1fr; }
            .terminal-card { display: none; }
            .answer-grid, .route-list { grid-template-columns: 1fr; }
        }
    </style>
    """,
    unsafe_allow_html=True,
)

st.markdown(
    f"""
    <section class="hero">
        <div class="hero-left">
            <div class="brand-line">{APP_SIGNATURE}</div>
            <h1>radar comercial <span>360º</span></h1>
            <div class="hero-subtitle">
                painel web simples e guiado para analisar receita, consumo, anomalias e retorno financeiro
                em uma base comercial de água e esgoto.
            </div>
            <div class="hero-actions">
                <span class="pill">python</span>
                <span class="pill">streamlit</span>
                <span class="pill">data analysis</span>
                <span class="pill">revenue recovery</span>
            </div>
        </div>
        <div class="terminal-card">
            <div class="terminal-inner">
                <div class="dots"><span class="dot"></span><span class="dot"></span><span class="dot"></span></div>
                <div class="terminal-line"><strong>$</strong> system.audit()</div>
                <div class="terminal-line">→ anomaly rules ready</div>
                <div class="terminal-line">→ recovery ranking built</div>
                <div class="terminal-line">→ payback layer active</div>
                <div class="terminal-line">→ data layer ready</div>
                <div class="terminal-grid">
                    <div class="terminal-box"><div class="terminal-label">role</div><div class="terminal-value">data analyst</div></div>
                    <div class="terminal-box"><div class="terminal-label">focus</div><div class="terminal-value">revenue</div></div>
                    <div class="terminal-box"><div class="terminal-label">stack</div><div class="terminal-value">python</div></div>
                    <div class="terminal-box"><div class="terminal-label">mode</div><div class="terminal-value">build</div></div>
                </div>
            </div>
        </div>
    </section>
    """,
    unsafe_allow_html=True,
)

st.markdown(
    """
    solução web visual, organizada para leitura rápida pela gestão comercial. o objetivo é mostrar, de forma direta,
    onde podem existir perdas comerciais, quais casos merecem atenção primeiro e qual retorno financeiro pode ser estimado.
    """
)

st.markdown(
    """
    <div class="guide-panel">
        <div class="guide-title">o que este painel responde</div>
        <div class="guide-text">
            esta tela foi montada para o avaliador abrir o link e encontrar rapidamente cada ponto pedido no desafio.
        </div>
        <div class="answer-grid">
            <div class="answer-card"><b>recuperação de receita</b><span>mostra potencial mensal, ganho anual estimado e ranking financeiro das oportunidades.</span></div>
            <div class="answer-card"><b>anomalias e inconsistências</b><span>aponta consumo zerado, queda brusca, faturamento incompatível e outros indícios.</span></div>
            <div class="answer-card"><b>padrões atípicos</b><span>compara consumo por histórico e categoria para destacar comportamentos fora do padrão.</span></div>
            <div class="answer-card"><b>priorização de ações</b><span>classifica os casos em alta, média e baixa prioridade para orientar a atuação operacional.</span></div>
            <div class="answer-card"><b>retorno financeiro</b><span>calcula perda mensal, ganho anual, custo estimado e payback das ações recomendadas.</span></div>
            <div class="answer-card"><b>metodologia clara</b><span>documenta regras, premissas, limitações e próximos passos dentro do próprio painel.</span></div>
        </div>
    </div>

    <div class="guide-panel">
        <div class="guide-title">como navegar</div>
        <div class="guide-text">
            o painel segue uma ordem simples: primeiro o resumo, depois os gráficos, depois a lista prática de ações.
        </div>
        <div class="route-list">
            <div class="route-step"><b>01</b>veja o resumo executivo</div>
            <div class="route-step"><b>02</b>entenda a evolução mensal</div>
            <div class="route-step"><b>03</b>confira os tipos de anomalia</div>
            <div class="route-step"><b>04</b>priorize pela tabela operacional</div>
            <div class="route-step"><b>05</b>valide as premissas na metodologia</div>
        </div>
    </div>
    """,
    unsafe_allow_html=True,
)

if not DATA_PATH.exists():
    st.error(f"Arquivo não encontrado: `{DATA_PATH}`. Confira se a planilha está dentro da pasta `data/`.")
    st.stop()

raw_df = load_data(DATA_PATH)

st.sidebar.header("Filtros")
category_options = sorted(text_series(raw_df, "CATEGORIA_PRINCIPAL").replace("", "Sem categoria").unique())
selected_categories = st.sidebar.multiselect("Categoria", category_options, default=category_options)

water_options = sorted(text_series(raw_df, "SIT._LIG_AGUA").replace("", "Sem informação").unique())
selected_water = st.sidebar.multiselect("Situação da água", water_options, default=water_options)

sewer_options = sorted(text_series(raw_df, "SIT._LIG_ESGOTO").replace("", "Sem informação").unique())
selected_sewer = st.sidebar.multiselect("Situação do esgoto", sewer_options, default=sewer_options)

filtered_df = raw_df.copy()
filtered_df["_categoria_filtro"] = text_series(filtered_df, "CATEGORIA_PRINCIPAL").replace("", "Sem categoria")
filtered_df["_agua_filtro"] = text_series(filtered_df, "SIT._LIG_AGUA").replace("", "Sem informação")
filtered_df["_esgoto_filtro"] = text_series(filtered_df, "SIT._LIG_ESGOTO").replace("", "Sem informação")
filtered_df = filtered_df[
    filtered_df["_categoria_filtro"].isin(selected_categories)
    & filtered_df["_agua_filtro"].isin(selected_water)
    & filtered_df["_esgoto_filtro"].isin(selected_sewer)
].drop(columns=["_categoria_filtro", "_agua_filtro", "_esgoto_filtro"])

volume_total = numeric_series(filtered_df, "VOLUME_FATURADO").sum()
faturamento_total = numeric_series(filtered_df, "VALOR_TOTAL").sum()
tariff = safe_div(faturamento_total, volume_total, 0.0)

opportunities = build_opportunities(filtered_df, tariff)
monthly_summary = build_monthly_summary(filtered_df)

if not opportunities.empty:
    anomaly_connections = opportunities["Matrícula"].nunique()
    anomaly_rate = safe_div(anomaly_connections, len(filtered_df), 0.0) * 100
    monthly_potential = opportunities["Perda mensal estimada"].sum()
    annual_gain = opportunities["Ganho anual estimado"].sum()
    avg_payback = opportunities.loc[opportunities["Payback (meses)"] > 0, "Payback (meses)"].mean()
    high_priority = (opportunities["Prioridade"] == "Alta prioridade").sum()
else:
    anomaly_connections = 0
    anomaly_rate = 0
    monthly_potential = 0
    annual_gain = 0
    avg_payback = 0
    high_priority = 0

st.markdown('<div class="section-kicker">01 / resumo executivo</div>', unsafe_allow_html=True)
st.markdown("### indicadores executivos")
st.markdown('<div class="section-intro">os indicadores abaixo resumem o tamanho da base, o faturamento analisado, a quantidade de ligações com indícios de anomalia e o retorno financeiro estimado.</div>', unsafe_allow_html=True)
col1, col2, col3, col4 = st.columns(4)
with col1:
    show_metric("Ligações analisadas", number(len(filtered_df)))
with col2:
    show_metric("Faturamento total", money(faturamento_total))
with col3:
    show_metric("Volume faturado", f"{number(volume_total)} m³")
with col4:
    show_metric("Tarifa média estimada", f"{money(tariff)}/m³")

col5, col6, col7, col8 = st.columns(4)
with col5:
    show_metric("Ligações com anomalia", number(anomaly_connections), "Quantidade única de matrículas com ao menos uma regra acionada.")
with col6:
    show_metric("% da base com anomalia", f"{anomaly_rate:.1f}%".replace(".", ","))
with col7:
    show_metric("Potencial mensal", money(monthly_potential))
with col8:
    show_metric("Ganho anual estimado", money(annual_gain), "Considera percentual de sucesso esperado de 70%.")

col9, col10 = st.columns(2)
with col9:
    show_metric("Payback médio", f"{avg_payback:.1f} meses".replace(".", ",") if pd.notna(avg_payback) else "0,0 meses")
with col10:
    show_metric("Oportunidades de alta prioridade", number(high_priority))

st.divider()
st.markdown('<div class="section-kicker">02 / leitura visual</div>', unsafe_allow_html=True)
st.markdown("### visão analítica")
st.markdown('<div class="section-intro">os gráficos mostram a evolução mensal de faturamento e volume, os principais tipos de anomalia encontrados e as maiores oportunidades de recuperação.</div>', unsafe_allow_html=True)

chart_col1, chart_col2 = st.columns(2)
with chart_col1:
    if not monthly_summary.empty:
        fig = px.line(
            monthly_summary,
            x="Período",
            y="Faturamento",
            markers=True,
            title="Faturamento mensal",
        )
        fig.update_layout(yaxis_title="R$", xaxis_title="Período")
        st.plotly_chart(style_figure(fig), use_container_width=True)

with chart_col2:
    if not monthly_summary.empty:
        fig = px.bar(
            monthly_summary,
            x="Período",
            y="Volume faturado",
            title="Volume mensal faturado",
        )
        fig.update_layout(yaxis_title="m³", xaxis_title="Período")
        st.plotly_chart(style_figure(fig), use_container_width=True)

chart_col3, chart_col4 = st.columns(2)
with chart_col3:
    if not opportunities.empty:
        anomaly_count = opportunities["Tipo de anomalia"].value_counts().reset_index()
        anomaly_count.columns = ["Tipo de anomalia", "Quantidade"]
        fig = px.bar(
            anomaly_count,
            x="Quantidade",
            y="Tipo de anomalia",
            orientation="h",
            title="Quantidade de anomalias por tipo",
        )
        fig.update_layout(yaxis={"categoryorder": "total ascending"})
        st.plotly_chart(style_figure(fig), use_container_width=True)
    else:
        st.info("Nenhuma anomalia identificada com os filtros atuais.")

with chart_col4:
    if not opportunities.empty:
        ranking = opportunities.nlargest(10, "Ganho anual estimado").copy()
        ranking["Matrícula"] = ranking["Matrícula"].astype(str)
        fig = px.bar(
            ranking,
            x="Ganho anual estimado",
            y="Matrícula",
            color="Prioridade",
            orientation="h",
            title="Top 10 oportunidades de recuperação",
        )
        fig.update_layout(yaxis={"categoryorder": "total ascending"}, xaxis_title="R$")
        st.plotly_chart(style_figure(fig), use_container_width=True)

st.divider()
st.markdown('<div class="section-kicker">03 / fila de ação</div>', unsafe_allow_html=True)
st.markdown("### tabela operacional de oportunidades")
st.markdown('<div class="section-intro">esta tabela transforma a análise em uma lista prática: qual ligação olhar, por qual motivo, qual o valor estimado, qual ação executar e em quanto tempo a ação tende a se pagar.</div>', unsafe_allow_html=True)

if opportunities.empty:
    st.warning("Nenhuma oportunidade encontrada para os filtros selecionados.")
else:
    priority_filter = st.multiselect(
        "Filtrar prioridade",
        ["Alta prioridade", "Média prioridade", "Baixa prioridade"],
        default=["Alta prioridade", "Média prioridade", "Baixa prioridade"],
    )
    table = opportunities[opportunities["Prioridade"].isin(priority_filter)].copy()

    st.dataframe(
        table,
        use_container_width=True,
        hide_index=True,
        column_config={
            "Perda mensal estimada": st.column_config.NumberColumn("Perda mensal estimada", format="R$ %.2f"),
            "Ganho anual estimado": st.column_config.NumberColumn("Ganho anual estimado", format="R$ %.2f"),
            "Custo estimado de ação": st.column_config.NumberColumn("Custo estimado de ação", format="R$ %.2f"),
            "Payback (meses)": st.column_config.NumberColumn("Payback (meses)", format="%.2f"),
        },
    )

    csv = table.to_csv(index=False).encode("utf-8-sig")
    st.download_button(
        "Baixar tabela de oportunidades em CSV",
        data=csv,
        file_name="oportunidades_radar_comercial_360.csv",
        mime="text/csv",
    )

st.divider()
st.markdown('<div class="section-kicker">04 / como foi calculado</div>', unsafe_allow_html=True)
st.markdown("### metodologia e premissas")
st.markdown('<div class="section-intro">esta parte existe para deixar a análise auditável: regras aplicadas, premissas financeiras, cálculos, limitações e próximos passos recomendados.</div>', unsafe_allow_html=True)
st.markdown(
    f"""
    <div class="section-card">
    <b>Objetivo da análise:</b> identificar ligações com comportamento comercial atípico, estimar perdas prováveis
    e priorizar ações de recuperação de receita para a gestão comercial.
    <br><br>
    <b>Regras implementadas:</b>
    consumo zero recorrente; queda brusca de consumo; ligação ativa sem faturamento; água consumida sem esgoto faturado;
    faturamento incompatível com consumo; consumo atípico alto; consumo atípico baixo.
    <br><br>
    <b>Premissas financeiras:</b>
    percentual de sucesso esperado de {SUCCESS_RATE:.0%}; custos estimados de R$ 40 para análise cadastral,
    R$ 80 para vistoria simples, R$ 120 para regularização comercial e R$ 180 para inspeção/troca de hidrômetro.
    <br><br>
    <b>Cálculos:</b>
    tarifa média = valor total faturado / volume total faturado; perda mensal estimada = diferença de volume estimada x tarifa média;
    ganho anual estimado = perda mensal x 12 x percentual de sucesso; payback = custo da ação / perda mensal estimada.
    <br><br>
    <b>Limitações:</b>
    os resultados são indícios analíticos, não comprovação de fraude. A base não informa campo geográfico detalhado de bairro/localidade,
    por isso a priorização usa cadastro disponível, histórico mensal, situação da ligação, categoria e valores faturados.
    <br><br>
    <b>Próximos passos recomendados:</b>
    validar as oportunidades de alta prioridade em campo, cruzar com ordens de serviço, revisar cadastro de esgoto,
    auditar hidrômetros de consumo zerado/baixo e atualizar a régua de priorização com retorno real das ações.
    </div>
    """,
    unsafe_allow_html=True,
)


st.markdown('<div class="footer-signature">built by felipe virginio · python / streamlit / commercial analytics</div>', unsafe_allow_html=True)
