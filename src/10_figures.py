"""Step 10 - Exploratory figures for the KPI report (static PNG, not the dashboard).

Output: reports/figures/*.png
Usage : python src/10_figures.py
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
T = ROOT / "reports" / "tables"
OUT = ROOT / "reports" / "figures"
BLUE, ORANGE, AQUA, GREY = "#257de0", "#f47230", "#00b894", "#b4b4b4"
INK, INK2 = "#191919", "#666666"

plt.rcParams.update({"font.size": 9, "axes.edgecolor": GREY, "axes.labelcolor": INK2,
                     "xtick.color": INK2, "ytick.color": INK2, "axes.spines.top": False,
                     "axes.spines.right": False, "axes.grid": True, "grid.color": "#ececec",
                     "grid.linewidth": 0.8, "axes.axisbelow": True})


def fig_categories():
    c = pd.read_csv(T / "category_kpis.csv")
    c = c[c.meets_min_sample & (c.spend_area != "Unclassified")].sort_values("planning_spread")
    fig, ax = plt.subplots(figsize=(7.5, 5))
    y = range(len(c))
    ax.hlines(y, c.p50, c.p90, color=BLUE, linewidth=2)
    ax.plot(c.p50, y, "o", color=BLUE, markersize=6, label="Median (P50)")
    ax.plot(c.p90, y, "|", color=BLUE, markersize=12, markeredgewidth=2, label="P90")
    for yi, r in zip(y, c.itertuples()):
        ax.text(r.p90 + 2, yi, f"{r.planning_spread:.0f} d spread  ({int(r.lt_items):,} items)",
                va="center", color=INK2, fontsize=8)
    ax.set_yticks(list(y), c.spend_area, color=INK)
    ax.set_xlabel("Order-to-first-receipt lead time (days)")
    ax.set_xlim(0, c.p90.max() + 55)
    ax.set_title("Typical wait (dot) and 90% planning horizon (bar end) by spend area",
                 loc="left", color=INK, fontsize=10)
    ax.legend(loc="lower right", frameon=False)
    fig.tight_layout()
    fig.savefig(OUT / "fig1_category_speed_vs_spread.png", dpi=150)


def fig_vendors():
    t = pd.read_csv(T / "vendor_bootstrap.csv")
    t = t[t.qualifies_primary & t.benchmark_ok]
    groups = [("No detected slowness or wider spread", ~t.flag_slow & ~t.flag_variability, GREY),
              ("Slower; no detected increase in spread", t.flag_slow & ~t.flag_variability, ORANGE),
              ("Wider spread than peers", t.flag_variability, BLUE)]
    fig, ax = plt.subplots(figsize=(7.5, 5))
    for lab, m, col in groups:
        ax.scatter(t.excess_median[m].clip(-40, 120), t.excess_variability[m].clip(-60, 80),
                   s=18, color=col, edgecolor="white", linewidth=0.5, label=f"{lab} ({m.sum()})")
    ax.axhline(0, color=INK2, linewidth=0.8)
    ax.axvline(0, color=INK2, linewidth=0.8)
    ax.set_xlabel("Excess median vs leave-one-out peers (days)  → slower")
    ax.set_ylabel("Excess planning spread vs peers (days)  → wider spread")
    ax.set_title(f"{len(t)} benchmark-adequate vendor × spend-area cells: slower flags are common, "
                 "wider-spread flags rare\n(exploratory 95% intervals; axes clipped at -40/120 and -60/80)",
                 loc="left", color=INK, fontsize=9)
    ax.legend(loc="upper left", frameon=False, fontsize=8)
    fig.tight_layout()
    fig.savefig(OUT / "fig2_vendor_speed_vs_predictability.png", dpi=150)


def fig_holdout():
    e = pd.read_csv(T / "holdout_policy_eval.csv")
    e = e[e.population == "common"]
    n_common = int(e["items"].iloc[0])
    fig, ax = plt.subplots(figsize=(7.5, 4.5))
    for pref, col, lab, off in [("category", BLUE, "Category horizon", (6, -12)),
                                ("vendor-else-category", ORANGE, "Vendor horizon (category fallback)", (-8, 6))]:
        s = e[e.policy.str.startswith(pref + " ")]
        ax.plot(s.mean_horizon_days, s.coverage_received_only * 100, "-o", color=col, linewidth=2,
                markersize=6, label=lab)
        for r in s.itertuples():
            ax.annotate(r.policy.split()[-1], (r.mean_horizon_days, r.coverage_received_only * 100),
                        textcoords="offset points", xytext=off, fontsize=8, color=INK2,
                        ha="left" if off[0] > 0 else "right")
    ax.set_xlabel("Average planning horizon assigned (days)")
    ax.set_ylabel("Received orders within horizon (%)")
    ax.set_title("Horizons frozen on 1 Jul 2018, tested on later orders "
                 f"(common population, {n_common:,} items)", loc="left", color=INK, fontsize=10)
    ax.legend(loc="lower right", frameon=False)
    fig.tight_layout()
    fig.savefig(OUT / "fig3_holdout_tradeoff.png", dpi=150)


def fig_ranks():
    c = pd.read_csv(T / "candidates_ranked.csv")
    fig, ax = plt.subplots(figsize=(6, 5.5))
    ax.scatter(c.rank_horizon_x_items, c.rank_value_days, s=18, color=BLUE, edgecolor="white", linewidth=0.5)
    n = len(c)
    ax.plot([1, n], [1, n], color=GREY, linewidth=1)
    c["gap"] = (c.rank_horizon_x_items - c.rank_value_days).abs()
    for r in c.nlargest(5, "gap").itertuples():
        ax.annotate(f"{r.spend_area[:14]} {r.vendor_id[-4:]}", (r.rank_horizon_x_items, r.rank_value_days),
                    textcoords="offset points", xytext=(5, 3), fontsize=7, color=INK2)
    ax.set_xlabel("Rank by excess horizon × items (default priority; 1 = largest)")
    ax.set_ylabel("Rank by value-days (economic alternative)")
    ax.set_title(f"{n} flagged candidates: value weighting reorders the list",
                 loc="left", color=INK, fontsize=10)
    fig.tight_layout()
    fig.savefig(OUT / "fig4_rank_comparison.png", dpi=150)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    fig_categories()
    fig_vendors()
    fig_holdout()
    fig_ranks()
    print(sorted(p.name for p in OUT.glob("*.png")))


if __name__ == "__main__":
    main()
