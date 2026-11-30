"""Generate SVG banner, architecture diagram, 1280x640 social card, and OTIF chart."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from PIL import Image, ImageDraw, ImageFont  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[1]
DOCS_DIR = REPO_ROOT / "docs"
ASSETS_DIR = REPO_ROOT / "assets"
SHOTS_DIR = DOCS_DIR / "screenshots"
TMPL_DIR = REPO_ROOT / "tools" / "templates"


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _fonts() -> tuple:
    base = "/usr/share/fonts/truetype/dejavu"
    try:
        return (
            ImageFont.truetype(f"{base}/DejaVuSans-Bold.ttf", 52),
            ImageFont.truetype(f"{base}/DejaVuSans.ttf", 24),
            ImageFont.truetype(f"{base}/DejaVuSans.ttf", 20),
            ImageFont.truetype(f"{base}/DejaVuSans-Bold.ttf", 30),
            ImageFont.truetype(f"{base}/DejaVuSans-Bold.ttf", 14),
        )
    except OSError:
        d = ImageFont.load_default()
        return (d, d, d, d, d)


def write_social_preview(m: dict) -> None:
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    img = Image.new("RGB", (1280, 640), color=(11, 19, 43))
    draw = ImageDraw.Draw(img)
    draw.rectangle([0, 0, 1280, 12], fill=(52, 211, 153))
    draw.rounded_rectangle([40, 44, 1240, 596], radius=18, outline=(51, 65, 85), width=2)

    f_title, f_sub, f_body, f_stat, f_lbl = _fonts()
    draw.text(
        (84, 86),
        "jayanthkodamachili / otif-attribution-ledger",
        fill=(148, 163, 184),
        font=f_lbl,
    )
    draw.text((84, 124), "otif-attribution-ledger", fill=(52, 211, 153), font=f_title)
    draw.text(
        (84, 204),
        "A dock OTIF pass/fail flag is symmetric across upstream causes, so it",
        fill=(226, 232, 240),
        font=f_sub,
    )
    draw.text(
        (84, 238),
        "cannot separate supplier lateness from carrier dwell or DC backlogs.",
        fill=(226, 232, 240),
        font=f_sub,
    )

    cards = [
        ("WRONGFUL BLAME", f"{m['wrongful_misattribution_pct']}% of misses", (248, 113, 113)),
        ("WRONGFUL PENALTIES", f"${m['wrongful_chargeback_usd']:,.0f}", (248, 113, 113)),
        (
            "COMPOUND (AMBIG.)",
            f"{m['compound_miss_share_pct']}% ({m['compound_multi_cause_misses']:,})",
            (251, 191, 36),
        ),
        (
            "RANK REVERSALS",
            f"{m['suppliers_rank_changed']}/{m['total_suppliers']} (max {m['max_rank_jump']})",
            (52, 211, 153),
        ),
    ]
    card_w, gap, start_x, y0 = 262, 20, 84, 330
    for idx, (lbl, val, accent) in enumerate(cards):
        x0 = start_x + idx * (card_w + gap)
        draw.rounded_rectangle(
            [x0, y0, x0 + card_w, y0 + 148],
            radius=12,
            fill=(28, 37, 65),
            outline=accent,
            width=2,
        )
        draw.text((x0 + 16, y0 + 22), lbl, fill=(148, 163, 184), font=f_lbl)
        draw.text((x0 + 16, y0 + 70), val, fill=accent, font=f_stat)

    draw.text(
        (84, 526),
        (
            f"50,000 POs | ANSI SQL DENSE_RANK scorecards | "
            f"{m['tests_total']} tests ({m['coverage_line_pct']}% cov)"
        ),
        fill=(148, 163, 184),
        font=f_body,
    )
    img.save(ASSETS_DIR / "social-preview.png")


def write_chart(m: dict, e2: dict) -> None:
    SHOTS_DIR.mkdir(parents=True, exist_ok=True)
    fig, axes = plt.subplots(1, 2, figsize=(12.5, 4.8), dpi=140)
    fig.patch.set_facecolor("#ffffff")

    ax1 = axes[0]
    cats = [
        "Supplier\nOnly",
        "Carrier Only\n(Wrongful)",
        "DC Backlog\n(Wrongful)",
        "Compound\n(Ambiguous)",
    ]
    vals = [
        m["supplier_only_misses"],
        m["carrier_only_misses"],
        m["dock_backlog_only_misses"],
        m["compound_multi_cause_misses"],
    ]
    bars = ax1.bar(cats, vals, color=["#059669", "#dc2626", "#f97316", "#d97706"], width=0.55)
    ax1.set_title("Root-Cause Partition of 11,131 Dock OTIF Misses", fontsize=10.5)
    ax1.set_ylabel("Purchase Order Count", fontsize=10)
    ax1.grid(True, axis="y", linestyle=":", alpha=0.5)
    for b, v in zip(bars, vals):
        ax1.text(
            b.get_x() + b.get_width() / 2.0, v + 80, f"{v:,}", ha="center", va="bottom", fontsize=9
        )

    ax2 = axes[1]
    profs = [r["profile"].replace("_", "\n") for r in e2["by_profile"]]
    raw_o = [r["avg_raw_otif_pct"] for r in e2["by_profile"]]
    cau_o = [r["avg_causal_otif_pct"] for r in e2["by_profile"]]
    x = list(range(len(profs)))
    w = 0.36
    ax2.bar([i - w / 2 for i in x], raw_o, width=w, label="Raw Dock OTIF %", color="#94a3b8")
    ax2.bar([i + w / 2 for i in x], cau_o, width=w, label="Causal Supplier OTIF %", color="#0284c7")
    ax2.set_xticks(x)
    ax2.set_xticklabels(profs, fontsize=8)
    ax2.set_ylim(50, 105)
    ax2.set_title("Raw Dock OTIF vs. Causal Supplier OTIF by Profile", fontsize=10.5)
    ax2.set_ylabel("OTIF (%)", fontsize=10)
    ax2.legend(fontsize=8.5)
    ax2.grid(True, axis="y", linestyle=":", alpha=0.5)

    fig.suptitle(
        f"otif-attribution-ledger: {m['wrongful_misattribution_pct']}% wrongful supplier blame "
        f"(${m['wrongful_chargeback_usd']:,.2f}) across {m['total_pos']:,} POs",
        fontsize=11.5,
        fontweight="bold",
        y=0.98,
    )
    plt.tight_layout(rect=[0, 0, 1, 0.93])
    fig.savefig(SHOTS_DIR / "otif_overview.png")
    plt.close(fig)

    manifest = {
        "screenshots": [
            {
                "file": "docs/screenshots/otif_overview.png",
                "source_data": [
                    "docs/metrics.json",
                    "docs/experiments/exp2_scorecard_rank_reversals.json",
                ],
                "legible_light_background": True,
            }
        ]
    }
    (SHOTS_DIR / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")


def main() -> int:
    shutil.copyfile(TMPL_DIR / "banner.svg", DOCS_DIR / "banner.svg")
    shutil.copyfile(TMPL_DIR / "architecture.svg", DOCS_DIR / "architecture.svg")
    m = _load(DOCS_DIR / "metrics.json")["metrics"]
    e2 = _load(DOCS_DIR / "experiments" / "exp2_scorecard_rank_reversals.json")
    write_social_preview(m)
    write_chart(m, e2)
    print("[render_diagrams] Generated banner, architecture, social-preview, and OTIF chart")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
