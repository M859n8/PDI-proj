"""Generate report charts (.png) and Markdown summary tables from results/*.csv.

Reads:
  - results/bulk_import_summary.csv
  - results/incremental_import_summary.csv
  - results/query_latency_summary.csv
  - results/throughput_benchmark.csv
  - results/nebula_scaling.csv

Outputs into results/plots/:
  1. 01_loading_comparison.png        (Bulk vs Incremental load time + error bars)
  2. 02_query_latency_p50_p99.png     (Q1-Q7 p50 & p99 latency, log scale)
  3. 03_throughput_vs_clients.png     (Q2 throughput req/s for 1, 4, 8, 16 clients)
  4. 04_data_model_neo4j.png          (Edge Properties vs Reified: disk & latency)
  5. 05_nebula_scaling_partitions.png (p6/p12/p24/p12_r3: load time, disk, latency)
  6. 06_nebula_scaling_nodes.png      (1 vs 3 storage nodes: load time & Q1-Q7 p50)
  7. summary_tables.md                (Ready-to-paste Markdown tables for report)
"""

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

RESULTS_DIR = Path("results")
PLOTS_DIR = RESULTS_DIR / "plots"

DB_LABELS = {
    "neo4j-edge": "Neo4j (Edge)",
    "neo4j-reified": "Neo4j (Reified)",
    "nebula": "NebulaGraph",
    ("neo4j", "edge"): "Neo4j (Edge)",
    ("neo4j", "reified"): "Neo4j (Reified)",
    ("nebula", "edge"): "NebulaGraph",
}

DB_COLORS = {
    "neo4j-edge": "#2563eb",
    "neo4j-reified": "#f59e0b",
    "nebula": "#10b981",
    ("neo4j", "edge"): "#2563eb",
    ("neo4j", "reified"): "#f59e0b",
    ("nebula", "edge"): "#10b981",
}

DB_ORDER = ["neo4j-edge", "neo4j-reified", "nebula"]


def setup_style() -> None:
    plt.rcParams.update({
        "figure.dpi": 150,
        "savefig.bbox": "tight",
        "axes.grid": True,
        "grid.alpha": 0.3,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "font.size": 10,
    })


def plot_loading(bulk_df: pd.DataFrame | None, inc_df: pd.DataFrame | None) -> str:
    md_lines = ["## 1. Loading Benchmark (Bulk vs Incremental)\n"]
    frames = []
    if bulk_df is not None:
        frames.append(bulk_df)
    if inc_df is not None:
        frames.append(inc_df)
    if not frames:
        print("  [SKIP] No bulk/incremental summary CSV found.")
        return ""

    fig, axes = plt.subplots(1, len(frames), figsize=(6.2 * len(frames), 4.6))
    if len(frames) == 1:
        axes = [axes]

    titles = []
    if bulk_df is not None:
        titles.append(("Bulk Import (Full Graph)", bulk_df))
    if inc_df is not None:
        titles.append(("Incremental Inserts (5,000 CVEs)", inc_df))

    for ax, (title, df) in zip(axes, titles):
        df = df.copy()
        df["label"] = [DB_LABELS.get((r.db, r.model), f"{r.db}-{r.model}") for r in df.itertuples()]
        df["color"] = [DB_COLORS.get((r.db, r.model), "#64748b") for r in df.itertuples()]

        x = np.arange(len(df))
        bars = ax.bar(
            x,
            df["time_mean_sec"],
            yerr=df["time_stddev_sec"],
            capsize=5,
            color=df["color"],
            width=0.58,
            edgecolor="black",
            linewidth=0.5,
        )
        ax.set_xticks(x)
        ax.set_xticklabels(df["label"], rotation=10)
        ax.set_ylabel("Mean Load Time (s)")
        ax.set_title(title, fontweight="bold")
        for bar, mean_v, std_v in zip(bars, df["time_mean_sec"], df["time_stddev_sec"]):
            ax.text(
                bar.get_x() + bar.get_width() / 2,
                mean_v + std_v + max(df["time_mean_sec"]) * 0.02,
                f"{mean_v:.2f}±{std_v:.2f}s",
                ha="center", va="bottom", fontsize=8.5,
            )

        md_lines.append(f"### {title}")
        md_lines.append("| DB | Model | Method | Runs | Mean (s) | Std (s) | Min–Max (s) | Disk (MB) |")
        md_lines.append("|---|---|---|---:|---:|---:|---:|---:|")
        for r in df.itertuples():
            md_lines.append(
                f"| {r.db} | {r.model} | {r.method} | {r.measurement_count} | "
                f"{r.time_mean_sec:.3f} | {r.time_stddev_sec:.3f} | "
                f"{r.time_min_sec:.3f}–{r.time_max_sec:.3f} | {r.disk_mean_mb:.1f} |"
            )
        md_lines.append("")

    fig.suptitle("Experiment 1: Data Loading Performance", fontsize=13, fontweight="bold", y=1.02)
    out = PLOTS_DIR / "01_loading_comparison.png"
    fig.savefig(out)
    plt.close(fig)
    print(f"  [OK] {out}")
    return "\n".join(md_lines)


def plot_query_latency(lat_df: pd.DataFrame) -> str:
    qids = sorted(lat_df["qid"].unique(), key=lambda s: int(s[1:]) if s[1:].isdigit() else 999)
    x = np.arange(len(qids))
    width = 0.25

    fig, axes = plt.subplots(2, 1, figsize=(10.5, 7.6), sharex=True)

    for ax, metric, title in [
        (axes[0], "p50_ms", "Median Query Latency (p50, log scale)"),
        (axes[1], "p99_ms", "Tail Query Latency (p99, log scale)"),
    ]:
        for idx, db in enumerate(DB_ORDER):
            sub = lat_df[lat_df["db"] == db].set_index("qid")
            vals = [sub.loc[q, metric] if q in sub.index else np.nan for q in qids]
            bars = ax.bar(
                x + (idx - 1) * width,
                vals,
                width=width,
                label=DB_LABELS[db],
                color=DB_COLORS[db],
                edgecolor="black",
                linewidth=0.4,
            )
            for bar, v in zip(bars, vals):
                if np.isfinite(v):
                    ax.text(
                        bar.get_x() + bar.get_width() / 2,
                        v * 1.08,
                        f"{v:.1f}",
                        ha="center", va="bottom", fontsize=6.5, rotation=90,
                    )

        ax.set_yscale("log")
        ax.set_ylabel("Latency (ms)")
        ax.set_title(title, fontweight="bold")
        ax.legend(loc="upper right", frameon=True)

    axes[1].set_xticks(x)
    axes[1].set_xticklabels(qids, fontweight="bold")
    fig.suptitle("Experiment 2: Query Latency across Q1–Q7", fontsize=13, fontweight="bold", y=1.01)

    out = PLOTS_DIR / "02_query_latency_p50_p99.png"
    fig.savefig(out)
    plt.close(fig)
    print(f"  [OK] {out}")

    md_lines = [
        "## 2. Query Latency (p50 / p99 / mean ms)\n",
        "| Query | Name | DB | Rows | p50 (ms) | p99 (ms) | Mean ± Std (ms) |",
        "|---|---|---|---:|---:|---:|---:|",
    ]
    for q in qids:
        for db in DB_ORDER:
            sub = lat_df[(lat_df["qid"] == q) & (lat_df["db"] == db)]
            if sub.empty:
                continue
            r = sub.iloc[0]
            md_lines.append(
                f"| {r['qid']} | {r['name']} | {r['db']} | {int(r['rows'])} | "
                f"{r['p50_ms']:.2f} | {r['p99_ms']:.2f} | {r['mean_ms']:.2f} ± {r['std_ms']:.2f} |"
            )
    md_lines.append("")
    return "\n".join(md_lines)


def plot_throughput(tp_df: pd.DataFrame) -> str:
    fig, ax = plt.subplots(figsize=(8.0, 4.8))

    for db in DB_ORDER:
        sub = tp_df[tp_df["db"] == db].sort_values("clients")
        if sub.empty:
            continue
        ax.plot(
            sub["clients"],
            sub["throughput_qps"],
            marker="o",
            linewidth=2.2,
            markersize=7,
            label=DB_LABELS[db],
            color=DB_COLORS[db],
        )
        for c, qps in zip(sub["clients"], sub["throughput_qps"]):
            ax.annotate(f"{qps:.1f}", (c, qps), textcoords="offset points", xytext=(0, 8), ha="center", fontsize=8)

    clients = sorted(tp_df["clients"].unique())
    ax.set_xticks(clients)
    ax.set_xlabel("Concurrent Clients")
    ax.set_ylabel("Throughput (req/s)")
    ax.set_title("Experiment 2: Concurrent Throughput (Query Q2)", fontweight="bold")
    ax.legend(frameon=True)

    out = PLOTS_DIR / "03_throughput_vs_clients.png"
    fig.savefig(out)
    plt.close(fig)
    print(f"  [OK] {out}")

    md_lines = [
        "## 3. Throughput vs Concurrent Clients (Q2)\n",
        "| DB | Clients | Total Requests | Elapsed (s) | Throughput (req/s) |",
        "|---|---:|---:|---:|---:|",
    ]
    for db in DB_ORDER:
        sub = tp_df[tp_df["db"] == db].sort_values("clients")
        for r in sub.itertuples():
            md_lines.append(
                f"| {r.db} | {int(r.clients)} | {int(r.total_requests)} | "
                f"{r.elapsed_sec:.2f} | {r.throughput_qps:.2f} |"
            )
    md_lines.append("")
    return "\n".join(md_lines)


def plot_data_model(bulk_df: pd.DataFrame | None, lat_df: pd.DataFrame) -> str:
    qids = sorted(lat_df["qid"].unique(), key=lambda s: int(s[1:]) if s[1:].isdigit() else 999)
    edge = lat_df[lat_df["db"] == "neo4j-edge"].set_index("qid")
    reif = lat_df[lat_df["db"] == "neo4j-reified"].set_index("qid")

    fig, axes = plt.subplots(1, 2, figsize=(11.2, 4.6), gridspec_kw={"width_ratios": [1, 2.2]})

    # Left: disk size
    if bulk_df is not None:
        b_edge = bulk_df[(bulk_df["db"] == "neo4j") & (bulk_df["model"] == "edge")]
        b_reif = bulk_df[(bulk_df["db"] == "neo4j") & (bulk_df["model"] == "reified")]
        if not b_edge.empty and not b_reif.empty:
            e_disk = float(b_edge.iloc[0]["disk_mean_mb"])
            r_disk = float(b_reif.iloc[0]["disk_mean_mb"])
            bars = axes[0].bar(
                ["Edge\nProperties", "Reified\nStatements"],
                [e_disk, r_disk],
                color=[DB_COLORS["neo4j-edge"], DB_COLORS["neo4j-reified"]],
                width=0.52,
                edgecolor="black",
                linewidth=0.5,
            )
            for bar, v in zip(bars, [e_disk, r_disk]):
                axes[0].text(bar.get_x() + bar.get_width() / 2, v + max(e_disk, r_disk) * 0.02, f"{v:.1f} MB", ha="center", va="bottom", fontsize=9)
            diff_pct = (r_disk - e_disk) / e_disk * 100.0
            axes[0].set_title(f"Storage Size (+{diff_pct:.1f}%)", fontweight="bold")
            axes[0].set_ylabel("Mean Disk Size (MB)")
    else:
        axes[0].text(0.5, 0.5, "No bulk_import_summary.csv", ha="center", va="center")

    # Right: p50 latency comparison
    x = np.arange(len(qids))
    w = 0.36
    e_vals = [edge.loc[q, "p50_ms"] for q in qids]
    r_vals = [reif.loc[q, "p50_ms"] for q in qids]
    axes[1].bar(x - w / 2, e_vals, width=w, label="Edge Properties", color=DB_COLORS["neo4j-edge"], edgecolor="black", linewidth=0.4)
    axes[1].bar(x + w / 2, r_vals, width=w, label="Reified Statements", color=DB_COLORS["neo4j-reified"], edgecolor="black", linewidth=0.4)
    axes[1].set_xticks(x)
    axes[1].set_xticklabels(qids, fontweight="bold")
    axes[1].set_ylabel("p50 Latency (ms)")
    axes[1].set_title("Query Latency: Edge vs Reified (p50)", fontweight="bold")
    axes[1].legend(frameon=True)

    fig.suptitle("Experiment 3: Neo4j Provenance Data Model Comparison", fontsize=13, fontweight="bold", y=1.02)
    out = PLOTS_DIR / "04_data_model_neo4j.png"
    fig.savefig(out)
    plt.close(fig)
    print(f"  [OK] {out}")

    md_lines = [
        "## 4. Data Model Comparison (Neo4j: Edge vs Reified)\n",
        "| Query | Edge p50 (ms) | Reified p50 (ms) | Overhead (%) |",
        "|---|---:|---:|---:|",
    ]
    for q in qids:
        ep = float(edge.loc[q, "p50_ms"])
        rp = float(reif.loc[q, "p50_ms"])
        pct = (rp - ep) / ep * 100.0 if ep > 0 else 0.0
        md_lines.append(f"| {q} | {ep:.2f} | {rp:.2f} | {pct:+.1f}% |")
    md_lines.append("")
    return "\n".join(md_lines)


def plot_scaling(sc_df: pd.DataFrame) -> str:
    md_lines = ["## 5. NebulaGraph Scaling\n"]

    # Part A: 3-node partition & replication comparison
    df3 = sc_df[sc_df["storage_nodes"] == 3].copy()
    cfg_order = [c for c in ["p6_r1", "p12_r1", "p24_r1", "p12_r3"] if c in df3["config"].unique()]
    if cfg_order:
        meta = df3.drop_duplicates("config").set_index("config").loc[cfg_order]
        fig, axes = plt.subplots(1, 3, figsize=(13.5, 4.4))

        # Load time
        colors = ["#60a5fa", "#2563eb", "#1d4ed8", "#ef4444"][:len(cfg_order)]
        b1 = axes[0].bar(cfg_order, meta["load_time_sec"], color=colors, edgecolor="black", linewidth=0.5)
        axes[0].set_ylabel("Bulk Import Time (s)")
        axes[0].set_title("Load Time vs Partitions / Replicas", fontweight="bold")
        for bar, v in zip(b1, meta["load_time_sec"]):
            axes[0].text(bar.get_x() + bar.get_width() / 2, v + max(meta["load_time_sec"]) * 0.02, f"{v:.1f}s", ha="center", va="bottom", fontsize=8.5)

        # Disk size
        b2 = axes[1].bar(cfg_order, meta["disk_mb"], color=colors, edgecolor="black", linewidth=0.5)
        axes[1].set_ylabel("Disk Size (MB)")
        axes[1].set_title("Disk Usage vs Partitions / Replicas", fontweight="bold")
        for bar, v in zip(b2, meta["disk_mb"]):
            axes[1].text(bar.get_x() + bar.get_width() / 2, v + max(meta["disk_mb"]) * 0.02, f"{int(v)}", ha="center", va="bottom", fontsize=8.5)

        # Key query p50 latency (Q2, Q3, Q5, Q6)
        focus_qs = [q for q in ["Q2", "Q3", "Q5", "Q6"] if q in df3["query"].unique()]
        x = np.arange(len(focus_qs))
        w = 0.2
        for idx, cfg in enumerate(cfg_order):
            sub = df3[df3["config"] == cfg].set_index("query")
            vals = [sub.loc[q, "p50_ms"] if q in sub.index else np.nan for q in focus_qs]
            axes[2].bar(x + (idx - (len(cfg_order) - 1) / 2) * w, vals, width=w, label=cfg, color=colors[idx], edgecolor="black", linewidth=0.4)
        axes[2].set_xticks(x)
        axes[2].set_xticklabels(focus_qs, fontweight="bold")
        axes[2].set_ylabel("p50 Latency (ms)")
        axes[2].set_title("Key Queries p50 Latency", fontweight="bold")
        axes[2].legend(frameon=True, fontsize=8)

        fig.suptitle("Experiment 4a: NebulaGraph Partitions & Replication (3 Storage Nodes)", fontsize=13, fontweight="bold", y=1.02)
        out_a = PLOTS_DIR / "05_nebula_scaling_partitions.png"
        fig.savefig(out_a)
        plt.close(fig)
        print(f"  [OK] {out_a}")

    # Part B: 1 node vs 3 nodes (p12_r1)
    df1 = sc_df[(sc_df["storage_nodes"] == 1) & (sc_df["partition_num"] == 12) & (sc_df["replica_factor"] == 1)]
    df3_base = sc_df[(sc_df["storage_nodes"] == 3) & (sc_df["partition_num"] == 12) & (sc_df["replica_factor"] == 1)]
    if not df1.empty and not df3_base.empty:
        qids = sorted(df3_base["query"].unique(), key=lambda s: int(s[1:]) if s[1:].isdigit() else 999)
        s1 = df1.set_index("query")
        s3 = df3_base.set_index("query")

        fig, axes = plt.subplots(1, 2, figsize=(11.2, 4.5), gridspec_kw={"width_ratios": [1, 2.2]})
        t1 = float(df1.iloc[0]["load_time_sec"])
        t3 = float(df3_base.iloc[0]["load_time_sec"])
        bars = axes[0].bar(["1 Storage\nNode", "3 Storage\nNodes"], [t1, t3], color=["#94a3b8", "#10b981"], width=0.52, edgecolor="black", linewidth=0.5)
        for bar, v in zip(bars, [t1, t3]):
            axes[0].text(bar.get_x() + bar.get_width() / 2, v + max(t1, t3) * 0.02, f"{v:.2f}s", ha="center", va="bottom", fontsize=9)
        axes[0].set_ylabel("Bulk Import Time (s)")
        axes[0].set_title(f"Load Time ({(t3 - t1) / t1 * 100:.1f}%)", fontweight="bold")

        x = np.arange(len(qids))
        w = 0.36
        v1 = [s1.loc[q, "p50_ms"] for q in qids]
        v3 = [s3.loc[q, "p50_ms"] for q in qids]
        axes[1].bar(x - w / 2, v1, width=w, label="1 Storage Node", color="#94a3b8", edgecolor="black", linewidth=0.4)
        axes[1].bar(x + w / 2, v3, width=w, label="3 Storage Nodes", color="#10b981", edgecolor="black", linewidth=0.4)
        axes[1].set_xticks(x)
        axes[1].set_xticklabels(qids, fontweight="bold")
        axes[1].set_ylabel("p50 Latency (ms)")
        axes[1].set_title("Query Latency: 1 vs 3 Storage Nodes (p12_r1)", fontweight="bold")
        axes[1].legend(frameon=True)

        fig.suptitle("Experiment 4b: NebulaGraph Horizontal Scaling (1 vs 3 Nodes)", fontsize=13, fontweight="bold", y=1.02)
        out_b = PLOTS_DIR / "06_nebula_scaling_nodes.png"
        fig.savefig(out_b)
        plt.close(fig)
        print(f"  [OK] {out_b}")

    md_lines.append("| Config | Nodes | Partitions | Replicas | Load (s) | Disk (MB) | Q2 p50 (ms) | Q3 p50 (ms) |")
    md_lines.append("|---|---:|---:|---:|---:|---:|---:|---:|")
    for cfg in sc_df["config"].unique():
        sub = sc_df[sc_df["config"] == cfg]
        r0 = sub.iloc[0]
        qmap = sub.set_index("query")["p50_ms"].to_dict()
        md_lines.append(
            f"| {cfg} | {int(r0['storage_nodes'])} | {int(r0['partition_num'])} | "
            f"{int(r0['replica_factor'])} | {r0['load_time_sec']:.3f} | {int(r0['disk_mb'])} | "
            f"{qmap.get('Q2', 0):.2f} | {qmap.get('Q3', 0):.2f} |"
        )
    md_lines.append("")
    return "\n".join(md_lines)


def main() -> None:
    setup_style()
    PLOTS_DIR.mkdir(parents=True, exist_ok=True)
    print(f"Generating plots in {PLOTS_DIR}/ ...")

    def load_csv(name: str) -> pd.DataFrame | None:
        p = RESULTS_DIR / name
        return pd.read_csv(p) if p.exists() else None

    bulk_df = load_csv("bulk_import_summary.csv")
    inc_df = load_csv("incremental_import_summary.csv")
    lat_df = load_csv("query_latency_summary.csv")
    tp_df = load_csv("throughput_benchmark.csv")
    sc_df = load_csv("nebula_scaling.csv")

    md_sections = ["# Benchmark Summary Tables\n"]
    md_sections.append(plot_loading(bulk_df, inc_df))

    if lat_df is not None:
        md_sections.append(plot_query_latency(lat_df))
        md_sections.append(plot_data_model(bulk_df, lat_df))
    else:
        print("  [SKIP] results/query_latency_summary.csv not found.")

    if tp_df is not None:
        md_sections.append(plot_throughput(tp_df))
    else:
        print("  [SKIP] results/throughput_benchmark.csv not found.")

    if sc_df is not None:
        md_sections.append(plot_scaling(sc_df))
    else:
        print("  [SKIP] results/nebula_scaling.csv not found.")

    md_path = PLOTS_DIR / "summary_tables.md"
    md_path.write_text("\n".join(md_sections), encoding="utf-8")
    print(f"  [OK] {md_path}")
    print("\nDone! All charts and tables are ready for your report.")


if __name__ == "__main__":
    main()
