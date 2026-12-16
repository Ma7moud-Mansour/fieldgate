"""Rebuild the published figures from the original cloud run."""

from pathlib import Path
import json, csv
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from backend.metrics import summarize

plt.rcParams.update(
    {
        "font.family": "DejaVu Sans",
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.spines.left": False,
        "axes.edgecolor": "#a5b5c7",
        "axes.titleweight": "bold",
        "text.color": "#122c49",
        "axes.labelcolor": "#122c49",
        "xtick.color": "#36526c",
        "ytick.color": "#36526c",
        "pdf.fonttype": 42,
        "svg.fonttype": "none",
    }
)
receipt = json.loads(Path("evidence/receipt.json").read_bytes())
cloud = Path("experiments/results/c62bc4d7cf26")
out = Path("experiments/charts")
out.mkdir(parents=True, exist_ok=True)
rows = list(map(json.loads, (cloud / "rows.jsonl").read_bytes().splitlines()))
s = summarize(rows)
assert s == json.loads((cloud / "run.json").read_bytes())["metrics"]
local = [
    json.loads(p.read_bytes()) for p in Path("experiments/results").glob("*/run.json")
]
local = sorted(
    [r for r in local if r["id"] in ("d4e85a6c9559", "263487f7ed1c", "ec9c35162ee7")],
    key=lambda r: r["seed"],
)
names = ["A  Static", "B  One-shot", "C  Context", "D  Gate"]
colors = ["#405675", "#895da9", "#3179c6", "#008774"]


def save(fig, name):
    for ext in ["png", "pdf"]:
        fig.savefig(
            out / (name + "." + ext), dpi=310, bbox_inches="tight", pad_inches=0.12
        )
    plt.close(fig)


def bar(key, title, labels, values, palette=colors, percent=True):
    fig, ax = plt.subplots(figsize=(6.6, 3.25), layout="constrained")
    for i, v in enumerate(values):
        h = (v or 0) * (100 if percent else 1)
        ax.bar(i, h, width=0.58, color=palette[i % len(palette)])
        ax.annotate(
            "N/A"
            if v is None
            else (
                f"{h:.1f}%"
                if percent
                else f"{h:.0f}"
                if float(h).is_integer()
                else f"{h:.3f}"
            ),
            (i, h),
            xytext=(0, 6),
            textcoords="offset points",
            ha="center",
            weight="bold",
            fontsize=11,
        )
    ax.set_xticks(range(len(labels)), labels)
    ax.set_ylim(0, 118 if percent else max(values) * 1.25)
    ax.set_title(title, loc="left", pad=12, fontsize=13)
    ax.grid(axis="y", alpha=0.24)
    ax.set_axisbelow(True)
    if percent:
        ax.set_yticks(range(0, 101, 25), ["0%", "25%", "50%", "75%", "100%"])
    save(fig, key)


fig, ax = plt.subplots(figsize=(8, 4), layout="constrained")
for j, (k, l) in enumerate(zip(s, names)):
    ax.bar(
        np.arange(4) + (j - 1.5) * 0.19,
        [100 * s[k][m] for m in ("accuracy", "precision", "recall", "f1")],
        0.18,
        color=colors[j],
        label=l,
    )
ax.set_ylim(0, 124)
ax.set_yticks(range(0, 101, 20))
ax.set_ylabel("Score (%)")
ax.set_xticks(range(4), ["Accuracy", "Precision", "Recall", "F1"])
ax.legend(ncol=4, loc="upper center", frameon=False)
ax.set_title("AWS detection on 100 resource and policy pairs", loc="left")
save(fig, "detection")
for key, title in [
    ("acceptance", "Verified repairs per eligible case (59 per method)"),
    ("preservation", "Functional preservation among valid proposals"),
    ("regression", "New policy failures among valid proposals"),
]:
    bar(
        key,
        "AWS  /  " + title,
        names[1:]
        if key == "acceptance"
        else [f"{k} (n={s[k]['valid']})" for k in "BCD"],
        [s[m][key] for m in "BCD"],
        colors[1:],
    )
bar(
    "timing",
    "AWS time per 100 cases (seconds, live inference)",
    names,
    [s[m]["seconds"] for m in s],
    percent=False,
)
bar(
    "ablation",
    "AWS proposals released despite failed checks",
    names[1:],
    [s[m]["unsafe_released"] for m in "BCD"],
    colors[1:],
    False,
)
primary = json.loads(Path("experiments/results/afc6ebf866b9/run.json").read_bytes())[
    "metrics"
]
fig, ax = plt.subplots(figsize=(7, 3.2), layout="constrained")
for i, (label, metrics) in enumerate(
    [("AWS 0.6B / v2", s), ("Local 4B / v3", primary)]
):
    bars = ax.bar(
        np.arange(2) + (i - 0.5) * 0.34,
        [metrics[k]["verified"] for k in "BD"],
        0.34,
        label=label,
        color=colors[i + 2],
    )
    ax.bar_label(bars, padding=3)
ax.set_xticks([0, 1], [names[1], names[3]])
ax.set_ylim(0, 78)
ax.set_title("Verified repairs among 59 eligible cases", loc="left")
ax.legend(ncol=2, frameon=False, loc="upper left")
save(fig, "comparison")
bar(
    "f1",
    "AWS live inference on 100 cases • Detection F1",
    names,
    [s[m]["f1"] for m in s],
)
cats = sorted({x["category"] for x in rows})
bar(
    "category",
    "AWS contextual detection F1 by family (20 cases each)",
    [x.replace(" ", "\n") for x in cats],
    [summarize([r for r in rows if r["category"] == x])["D"]["f1"] for x in cats],
    ["#008774"],
)
fig, axs = plt.subplots(1, 4, figsize=(10, 3), layout="constrained")
for ax, l, v in zip(axs, names, s.values()):
    a = np.array([[v["tn"], v["fp"]], [v["fn"], v["tp"]]])
    ax.imshow(a, cmap="Blues", vmin=0, vmax=65)
    for i, j in np.ndindex(2, 2):
        ax.text(
            j,
            i,
            str(a[i, j]),
            ha="center",
            va="center",
            color="white" if a[i, j] >= 35 else "#153450",
            fontsize=16,
        )
    ax.set_xticks([0, 1], ["Clear", "Flag"])
    ax.set_yticks([0, 1], ["Clear", "Flag"])
    ax.set_title(l)
    ax.set_xlabel("Prediction")
axs[0].set_ylabel("Expected label")
save(fig, "confusion")
# Explicit scenario assumptions. Separate shared AWS charges from method timings.
costs = [10 * 0.005 / 1000, 10 * 0.0004 / 1000, 1295067 / 1e9 * 0.023 * 3 / 730]
fig, ax = plt.subplots(figsize=(7, 2.8), layout="constrained")
ax.barh(["10 PUTs", "10 GETs", "Storage, 3 h"], np.array(costs) * 1e6, color=colors[:3])
for i, v in enumerate(costs):
    ax.text(v * 1e6 + 0.6, i, f"{v * 1e6:.3f}", va="center")
ax.set_xlim(0, 60)
ax.set_xlabel("Estimated microdollars (USD × 10⁻⁶)")
ax.set_title("Shared S3 workload at illustrative rates", loc="left")
save(fig, "cost_scenario")
fig, ax = plt.subplots(figsize=(7, 3.4), layout="constrained")
a = np.array([[r["metrics"][m]["seconds"] for m in "ABCD"] for r in local])
ax.bar(names, a.mean(0), color=colors, yerr=a.std(0, ddof=1), capsize=5)
ax.set_ylabel("Seconds per 100 cases")
ax.set_title("Local 4B live inference, mean ± SD (3 runs)", loc="left")
save(fig, "live_time")
with (out / "variability.csv").open("w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["method", "mean_seconds", "sample_sd_seconds", "seeds"])
    for m, x, y in zip("ABCD", a.mean(0), a.std(0, ddof=1)):
        w.writerow([m, x, y, "489 490 491"])
print("Cost scenario USD", sum(costs))
more = json.loads(Path("experiments/context/followup.json").read_bytes())
fresh = [r for r in more if r["split"] == "fresh24"]
fig, ax = plt.subplots(figsize=(6.6, 3.0), layout="constrained")
y = np.arange(3)
for offset, key, color, label in [
    (-0.18, "correct", "#007768", "Correct decisions"),
    (0.18, "wrong_proposals", "#B14C35", "Incorrect edits"),
]:
    bars = ax.barh(
        y + offset, [r[key] for r in fresh], height=0.32, color=color, label=label
    )
    ax.bar_label(bars, padding=4, weight="bold")
ax.set_yticks(y, ["Phrase rules", "Model only", "Hybrid"])
ax.invert_yaxis()
ax.set_xlim(0, 24)
ax.set_xticks(range(0, 25, 4))
ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.10), frameon=False, ncol=2)
ax.set_title("Local approval decisions on 24 new notes", loc="left")
save(fig, "notes")

# Data flow diagram, with the two execution boundaries explicitly labeled.
fig, ax = plt.subplots(figsize=(8.8, 5.65))
ax.set_xlim(0, 10)
ax.set_ylim(0, 7)
ax.axis("off")
from matplotlib.patches import FancyBboxPatch


def box(x, y, w, h, title, sub, bg="#eaf3fb", fg="#112e4f"):
    ax.add_patch(
        FancyBboxPatch(
            (x, y),
            w,
            h,
            boxstyle="round,pad=0.03,rounding_size=0.09",
            edgecolor="none",
            facecolor=bg,
        )
    )
    ax.text(
        x + w / 2,
        y + h * 0.65,
        title,
        fontsize=13,
        ha="center",
        weight="bold",
        color=fg,
    )
    ax.text(x + w / 2, y + h * 0.26, sub, fontsize=12.5, ha="center", color=fg)


def arrow(a, b):
    ax.annotate(
        "",
        xy=b,
        xytext=a,
        arrowprops={
            "arrowstyle": "-|>",
            "lw": 2,
            "color": "#435d76",
            "mutation_scale": 17,
        },
    )


for y, label, steps in [
    (
        5.12,
        "Local review   /   Windows",
        [
            ("FastAPI", "HCL + context"),
            ("Ollama", "Qwen3 4B / v3"),
            ("Gate + UI", "Diff and export"),
        ],
    ),
    (
        2.72,
        "AWS Academy   /   CloudShell live inference   /   us-east-1",
        [
            ("FastAPI", "100 cases"),
            ("Ollama CPU", "Qwen3 0.6B / v2"),
            ("Gate + metrics", "Download ZIP"),
        ],
    ),
    (
        0.32,
        "AWS Academy   /   S3 replay   /   us-east-1",
        [
            ("Private S3", "HCL + v1 replies"),
            ("CloudShell", "Checkov + gate"),
            ("Private S3", "Results + hashes"),
        ],
    ),
]:
    ax.text(0.03, y + 1.5, label, fontsize=13, weight="bold", color="#09695e")
    for i, (name, desc) in enumerate(steps):
        box(
            0.04 + 3.55 * i,
            y,
            2.82,
            1.23,
            name,
            desc,
            ["#eaf3fb", "#12365b", "#d9f4ed"][i],
            "white" if i == 1 else "#112e4f",
        )
        if i != 2:
            arrow((2.88 + 3.55 * i, y + 0.6), (3.57 + 3.55 * i, y + 0.6))
Path("diagrams").mkdir(exist_ok=True)
for ext in ("png", "pdf", "svg"):
    fig.savefig(
        "diagrams/architecture." + ext, dpi=320, bbox_inches="tight", pad_inches=0.04
    )
