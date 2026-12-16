"""Generate executive matplotlib visualizations for reports and README."""

from __future__ import annotations

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from src.config import FIGURES_DIR, PROCESSED_DIR


plt.rcParams.update({
    "figure.facecolor": "#FFFFFF",
    "axes.facecolor": "#F8FAFC",
    "axes.edgecolor": "#CBD5E1",
    "axes.grid": True,
    "grid.color": "#E2E8F0",
    "grid.linestyle": "--",
    "grid.alpha": 0.7,
    "font.family": "sans-serif",
})


def generate_charts(
    scored_df: pd.DataFrame | None = None,
    metrics_df: pd.DataFrame | None = None,
) -> None:
    """Create 4 high-resolution analytical charts in reports/figures/."""
    if scored_df is None:
        scored_df = pd.read_csv(PROCESSED_DIR / "fact_transactions_scored.csv")
    if metrics_df is None:
        metrics_df = pd.read_csv(PROCESSED_DIR / "rule_evaluation_metrics.csv")

    FIGURES_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Precision, Recall, F1 Comparison Across Rules
    fig, ax = plt.subplots(figsize=(11, 5.6))
    labels = [
        "R1 Velocity\n(10m >=3)",
        "R2 Amount\n(Z>=3.5)",
        "R3 Midnight\nCNP",
        "R4 Impossible\nTravel",
        "R5 Micro\nProbe",
        "Composite\nEngine",
    ]
    x = np.arange(len(labels))
    w = 0.25
    ax.bar(x - w, metrics_df["precision"] * 100, width=w, label="Precision (%)", color="#1D4ED8")
    ax.bar(x, metrics_df["recall"] * 100, width=w, label="Recall (%)", color="#0D9488")
    ax.bar(x + w, metrics_df["f1_score"] * 100, width=w, label="F1-Score (%)", color="#F59E0B")

    for i, row in metrics_df.iterrows():
        ax.text(i - w, row["precision"] * 100 + 1.5, f"{row['precision']*100:.1f}%", ha="center", fontsize=8, fontweight="bold", color="#1E3A8A")
        ax.text(i, row["recall"] * 100 + 1.5, f"{row['recall']*100:.1f}%", ha="center", fontsize=8, fontweight="bold", color="#115E59")
        ax.text(i + w, row["f1_score"] * 100 + 1.5, f"{row['f1_score']*100:.1f}%", ha="center", fontsize=8, fontweight="bold", color="#92400E")

    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontsize=9)
    ax.set_ylim(0, 112)
    ax.set_ylabel("Percentage (%)", fontsize=10, fontweight="bold")
    ax.set_title("Fraud Rule Performance: Precision, Recall, and F1-Score vs Labelled Fraud", fontsize=12, fontweight="bold", pad=12)
    ax.legend(frameon=True, facecolor="white")
    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "01_rule_precision_recall_f1.png", dpi=180)
    plt.close(fig)

    # 2. Hourly Transaction Volume vs Fraud Rate (Midnight Surge Highlight)
    hourly = scored_df.groupby("txn_hour", as_index=False).agg(
        total_txns=("txn_id", "count"),
        labelled_fraud=("is_fraud_label", "sum"),
        flagged_fraud=("is_flagged_fraud", "sum"),
    )
    hourly["fraud_rate_pct"] = hourly["labelled_fraud"] / hourly["total_txns"] * 100.0
    hourly["flagged_rate_pct"] = hourly["flagged_fraud"] / hourly["total_txns"] * 100.0

    fig, ax1 = plt.subplots(figsize=(11, 5.4))
    ax1.axvspan(-0.5, 4.5, color="#FEE2E2", alpha=0.55, label="Midnight Risk Window (00:00-04:59)")
    ax1.bar(hourly["txn_hour"], hourly["total_txns"], color="#94A3B8", alpha=0.55, label="Total Transactions")
    ax1.set_xlabel("Hour of Day (00 - 23)", fontsize=10, fontweight="bold")
    ax1.set_ylabel("Transaction Volume", fontsize=10, fontweight="bold", color="#334155")
    ax1.set_xticks(range(24))

    ax2 = ax1.twinx()
    ax2.grid(False)
    ax2.plot(hourly["txn_hour"], hourly["fraud_rate_pct"], marker="o", linewidth=2.4, color="#DC2626", label="Labelled Fraud Rate (%)")
    ax2.plot(hourly["txn_hour"], hourly["flagged_rate_pct"], marker="s", linestyle="--", linewidth=2.0, color="#1D4ED8", label="Flagged Alert Rate (%)")
    ax2.set_ylabel("Fraud / Flagged Rate (%)", fontsize=10, fontweight="bold", color="#B91C1C")

    lines1, labels1 = ax1.get_legend_handles_labels()
    lines2, labels2 = ax2.get_legend_handles_labels()
    ax1.legend(lines1 + lines2, labels1 + labels2, loc="upper right", frameon=True, facecolor="white", fontsize=8.5)
    plt.title("Diurnal Spend vs Midnight Fraud Rate Surge (00:00-04:59)", fontsize=12, fontweight="bold", pad=12)
    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "02_hourly_fraud_midnight_pattern.png", dpi=180)
    plt.close(fig)

    # 3. Confusion Matrix & Financial Exposure Impact
    fig, (ax_l, ax_r) = plt.subplots(1, 2, figsize=(11.5, 4.8))

    outcomes = scored_df["alert_outcome"].value_counts()
    cats = ["True Positive", "False Positive", "False Negative", "True Negative"]
    vals = [int(outcomes.get(c, 0)) for c in cats]
    colors = ["#16A34A", "#F59E0B", "#DC2626", "#64748B"]
    bars = ax_l.barh(cats[:3], vals[:3], color=colors[:3])
    ax_l.invert_yaxis()
    ax_l.set_title(f"Alert Outcomes (TN = {vals[3]:,} omitted for scale)", fontsize=10.5, fontweight="bold")
    ax_l.set_xlabel("Transaction Count")
    for bar, v in zip(bars, vals[:3]):
        ax_l.text(v + max(vals[:3]) * 0.02, bar.get_y() + bar.get_height() / 2, f"{v:,}", va="center", fontweight="bold")
    ax_l.set_xlim(0, max(vals[:3]) * 1.18)

    total_fraud_usd = float(scored_df.loc[scored_df["is_fraud_label"] == 1, "amount_usd"].sum())
    caught_usd = float(scored_df.loc[scored_df["alert_outcome"] == "True Positive", "amount_usd"].sum())
    missed_usd = total_fraud_usd - caught_usd
    fp_usd = float(scored_df.loc[scored_df["alert_outcome"] == "False Positive", "amount_usd"].sum())

    fin_labels = ["Total Fraud\nExposure", "Fraud Loss\nPrevented (TP)", "Missed Fraud\nLeakage (FN)", "False Alarm\nReview Vol (FP)"]
    fin_vals = [total_fraud_usd, caught_usd, missed_usd, fp_usd]
    fin_colors = ["#1E293B", "#16A34A", "#DC2626", "#F59E0B"]
    fbars = ax_r.bar(fin_labels, fin_vals, color=fin_colors)
    ax_r.set_title("Financial Value Exposure vs Fraud Prevented ($ USD)", fontsize=10.5, fontweight="bold")
    ax_r.set_ylabel("USD ($)")
    for bar, v in zip(fbars, fin_vals):
        ax_r.text(bar.get_x() + bar.get_width() / 2, v + max(fin_vals) * 0.02, f"${v:,.0f}", ha="center", fontsize=8.5, fontweight="bold")
    ax_r.set_ylim(0, max(fin_vals) * 1.16)

    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "03_alert_outcomes_and_financial_impact.png", dpi=180)
    plt.close(fig)

    # 4. MCC Category Fraud Rate & Channel Matrix
    pivot = scored_df.pivot_table(
        index="mcc_category",
        columns="channel",
        values="is_fraud_label",
        aggfunc="mean",
        fill_value=0.0,
    ) * 100.0
    pivot = pivot.loc[pivot.mean(axis=1).sort_values(ascending=False).index]

    fig, ax = plt.subplots(figsize=(10, 5.8))
    im = ax.imshow(pivot.values, cmap="YlOrRd", aspect="auto")
    ax.set_xticks(range(len(pivot.columns)))
    ax.set_xticklabels(pivot.columns, fontweight="bold")
    ax.set_yticks(range(len(pivot.index)))
    ax.set_yticklabels(pivot.index, fontsize=9)
    for i in range(len(pivot.index)):
        for j in range(len(pivot.columns)):
            val = pivot.values[i, j]
            txt_color = "white" if val > pivot.values.max() * 0.55 else "#0F172A"
            ax.text(j, i, f"{val:.2f}%", ha="center", va="center", color=txt_color, fontsize=8.5, fontweight="bold")
    cbar = fig.colorbar(im, ax=ax)
    cbar.set_label("Labelled Fraud Rate (%)", fontweight="bold")
    ax.set_title("Fraud Concentration Heatmap by MCC Category & Payment Channel", fontsize=11.5, fontweight="bold", pad=12)
    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "04_mcc_channel_fraud_heatmap.png", dpi=180)
    plt.close(fig)


if __name__ == "__main__":
    generate_charts()
    print("Generated charts in", FIGURES_DIR)
