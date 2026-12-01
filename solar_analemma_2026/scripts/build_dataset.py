#!/usr/bin/env python3
"""Build the three deliverable CSV files and all five figures.

Input : data/raw/raw_sun_positions_2026.csv  (Stellarium 26.3 export, 246 rows)
Output: data/sun_positions_12pm_2026.csv
        data/sun_positions_2pm_2026.csv
        data/combined_sun_positions_2026.csv
        graphs/analemma_12pm_2026.png
        graphs/analemma_2pm_2026.png
        graphs/analemma_comparison_2026.png
        graphs/sun_altitude_vs_date_2026.png
        graphs/sun_azimuth_vs_date_2026.png

The analemma plots use the local horizontal coordinates requested:
azimuth on the horizontal axis and altitude on the vertical axis.
"""

from __future__ import annotations

import csv
import hashlib
from datetime import date, datetime
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.lines import Line2D

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw" / "raw_sun_positions_2026.csv"
DATA = ROOT / "data"
GRAPHS = ROOT / "graphs"
GRAPHS.mkdir(parents=True, exist_ok=True)

TIMES = (("12:00:00", "12pm"), ("14:00:00", "2pm"))
FINAL_HEADER = [
    "Date", "Time", "Altitude_deg", "Azimuth_deg", "RA",
    "Declination_deg", "Ecliptic_Lon_deg", "Above_Horizon",
]
COLORS = {"12pm": "#1f4e9c", "2pm": "#d1495b"}
LABELS = {"12pm": "12:00 PM IST", "2pm": "2:00 PM IST"}

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 10,
    "axes.titlesize": 14,
    "axes.titleweight": "bold",
    "axes.labelsize": 11,
    "figure.facecolor": "white",
    "savefig.facecolor": "white",
})


def read_raw() -> list[dict[str, str]]:
    with RAW.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    if len(rows) != 246:
        raise ValueError(f"expected 246 raw rows, found {len(rows)}")
    return rows


def normalise(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    out = []
    for row in rows:
        clean = dict(row)
        clean["RA"] = f"{float(row['RA']) % 360.0:.6f}"
        out.append(clean)
    return out


def write_csv(path: Path, rows: list[dict[str, str]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(FINAL_HEADER)
        for row in rows:
            writer.writerow([row[key] for key in FINAL_HEADER])
    print(f"wrote {path.relative_to(ROOT)} ({len(rows)} rows)")


def nearest_month_points(rows: list[dict[str, str]], months=(1, 3, 5, 7, 9, 11)):
    """Return the first observation on or after the 1st of selected months."""
    chosen = []
    for month in months:
        target = date(2026, month, 1).toordinal()
        candidates = [r for r in rows
                      if date.fromisoformat(r["Date"]).toordinal() >= target]
        chosen.append(min(candidates,
                          key=lambda r: date.fromisoformat(r["Date"]).toordinal()))
    return chosen


def cardinal_points(rows: list[dict[str, str]]):
    targets = {
        "Mar equinox": date(2026, 3, 20),
        "Jun solstice": date(2026, 6, 21),
        "Sep equinox": date(2026, 9, 23),
        "Dec solstice": date(2026, 12, 21),
    }
    out = {}
    for name, target in targets.items():
        out[name] = min(rows, key=lambda r: abs(
            date.fromisoformat(r["Date"]).toordinal() - target.toordinal()))
    return out


def add_month_labels(ax, rows, color="0.25", key="12pm"):
    offsets = {
        "12pm": {1: (9, 8), 3: (10, -16), 5: (10, 7),
                 7: (9, 6), 9: (10, -18), 11: (9, 7)},
        "2pm": {1: (9, 8), 3: (10, -16), 5: (10, 7),
                7: (9, 6), 9: (-10, 9), 11: (9, 7)},
    }[key]
    for row in nearest_month_points(rows):
        d = datetime.fromisoformat(row["Date"])
        dx, dy = offsets[d.month]
        ax.annotate(
            d.strftime("%d %b"), (float(row["Azimuth_deg"]), float(row["Altitude_deg"])),
            textcoords="offset points", xytext=(dx, dy), fontsize=7.2,
            color=color, ha="left" if dx >= 0 else "right", va="bottom",
            bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.72),
        )


def add_cardinals(ax, rows, key):
    card = cardinal_points(rows)
    # Offsets are chosen per curve so labels avoid the tight equinox/solstice
    # clusters where the ascending and descending branches nearly touch.
    offsets = {
        "12pm": {
            "Mar equinox": (-12, 4, "right", "center"),
            "Jun solstice": (-9, -12, "right", "top"),
            "Sep equinox": (12, 2, "left", "center"),
            "Dec solstice": (2, -18, "center", "top"),
        },
        "2pm": {
            "Mar equinox": (-12, 5, "right", "bottom"),
            "Jun solstice": (8, -14, "left", "top"),
            "Sep equinox": (12, -6, "left", "top"),
            "Dec solstice": (-9, -10, "right", "top"),
        },
    }[key]
    xs = [float(r["Azimuth_deg"]) for r in card.values()]
    ys = [float(r["Altitude_deg"]) for r in card.values()]
    ax.scatter(xs, ys, marker="D", s=46, facecolors="none",
               edgecolors="#222222", linewidths=1.0, zorder=6,
               label="Nearest observation to equinox/solstice")
    for name, row in card.items():
        dx, dy, ha, va = offsets[name]
        ax.annotate(
            name, (float(row["Azimuth_deg"]), float(row["Altitude_deg"])),
            textcoords="offset points", xytext=(dx, dy), fontsize=7.0,
            color="#222222", ha=ha, va=va, style="italic",
            bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.72),
        )


def style_horizontal_axes(ax):
    ax.set_xlim(125, 270)
    ax.set_ylim(28, 88)
    ax.set_aspect("equal", adjustable="box")
    ax.set_xticks(np.arange(130, 271, 20))
    ax.set_yticks(np.arange(30, 91, 10))
    ax.grid(True, which="major", color="0.82", linewidth=0.7, linestyle="-", alpha=0.9)
    ax.axvline(180, color="0.55", linewidth=1.0, linestyle="--", zorder=1)
    ax.text(180.6, 29.0, "south (180°)", fontsize=7.5, color="0.45",
            rotation=90, va="bottom")
    ax.set_xlabel("Solar azimuth (°)   —   N = 0°, E = 90°, S = 180°, W = 270°")
    ax.set_ylabel("Solar altitude above horizon (°)")


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def plot_analemma(rows, key, filename, title, data_sha):
    az = np.array([float(r["Azimuth_deg"]) for r in rows])
    alt = np.array([float(r["Altitude_deg"]) for r in rows])
    days = np.array([datetime.fromisoformat(r["Date"]).timetuple().tm_yday
                     for r in rows], dtype=float)

    fig, ax = plt.subplots(figsize=(12.5, 7.4))
    ax.plot(az, alt, color=COLORS[key], linewidth=1.5, alpha=0.85, zorder=2)
    sc = ax.scatter(az, alt, c=days, cmap="viridis", s=26, zorder=4,
                    edgecolors="white", linewidths=0.35)
    add_cardinals(ax, rows, key)
    add_month_labels(ax, rows, key=key)
    style_horizontal_axes(ax)

    cbar = fig.colorbar(sc, ax=ax, pad=0.02, fraction=0.035)
    cbar.set_label("Day of year (2026)")

    handles = [
        Line2D([0], [0], color=COLORS[key], lw=1.8,
               label="Annual apparent path (chronological)"),
        Line2D([0], [0], marker="o", color="none", markerfacecolor="#440154",
               markeredgecolor="white", markersize=6,
               label="3-day observations (colour = date)"),
        Line2D([0], [0], marker="D", color="none", markerfacecolor="none",
               markeredgecolor="#222222", markersize=7,
               label="Nearest observation to equinox/solstice"),
    ]
    ax.legend(handles=handles, loc="lower left", fontsize=8.5, framealpha=0.93)

    ax.set_title(title, pad=14)
    fig.text(0.5, 0.925,
             "Local-horizon analemma · Delhi, India (28.652° N, 77.2315° E, 216 m) · "
             f"{len(rows)} observations · apparent (refracted) coordinates",
             ha="center", fontsize=9, color="0.35")
    fig.tight_layout(rect=(0, 0, 1, 0.90))
    out = GRAPHS / filename
    fig.savefig(out, dpi=300, bbox_inches="tight",
                metadata={"Software": "Stellarium 26.3 + Matplotlib",
                          "Data-SHA256": data_sha})
    plt.close(fig)
    print(f"wrote {out.relative_to(ROOT)}")


def plot_comparison(data, data_sha):
    fig, ax = plt.subplots(figsize=(12.5, 7.4))
    for key in ("12pm", "2pm"):
        rows = data[key]
        az = np.array([float(r["Azimuth_deg"]) for r in rows])
        alt = np.array([float(r["Altitude_deg"]) for r in rows])
        ax.plot(az, alt, color=COLORS[key], linewidth=1.8, alpha=0.9,
                label=f"{LABELS[key]} — annual path", zorder=2)
        ax.scatter(az, alt, color=COLORS[key], s=18, zorder=3,
                   edgecolors="white", linewidths=0.3)

    style_horizontal_axes(ax)
    ax.set_title("Solar Analemma Comparison — Delhi, India, 2026", pad=14)
    fig.text(0.5, 0.925,
             "Sun's apparent position at 12:00 PM and 2:00 PM IST, "
             "azimuth vs altitude · 123 dates per curve",
             ha="center", fontsize=9.5, color="0.35")
    handles = [
        Line2D([0], [0], color=COLORS["12pm"], lw=2.2, marker="o", markersize=5,
               label="12:00 PM IST"),
        Line2D([0], [0], color=COLORS["2pm"], lw=2.2, marker="o", markersize=5,
               label="2:00 PM IST"),
    ]
    ax.legend(handles=handles, loc="upper left", fontsize=10, framealpha=0.93)
    fig.tight_layout(rect=(0, 0, 1, 0.90))
    out = GRAPHS / "analemma_comparison_2026.png"
    fig.savefig(out, dpi=300, bbox_inches="tight",
                metadata={"Software": "Stellarium 26.3 + Matplotlib",
                          "Data-SHA256": data_sha})
    plt.close(fig)
    print(f"wrote {out.relative_to(ROOT)}")


def plot_time_series(data, quantity, ylabel, filename, title, data_sha, note=None):
    fig, ax = plt.subplots(figsize=(12.5, 6.6))
    for key in ("12pm", "2pm"):
        rows = data[key]
        dates = [datetime.fromisoformat(r["Date"]) for r in rows]
        values = np.array([float(r[quantity]) for r in rows])
        if quantity == "Azimuth_deg":
            values = np.degrees(np.unwrap(np.radians(values)))
        ax.plot(dates, values, color=COLORS[key], linewidth=1.8,
                marker="o", markersize=3.1, markevery=3,
                label=f"{LABELS[key]}", zorder=3)

    ax.set_title(title, pad=14)
    ax.set_xlabel("Date (2026)")
    ax.set_ylabel(ylabel)
    ax.grid(True, color="0.85", linewidth=0.7)
    ax.xaxis.set_major_locator(mdates.MonthLocator())
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b"))
    ax.xaxis.set_minor_locator(mdates.DayLocator(interval=7))
    ax.set_xlim(datetime(2026, 1, 1), datetime(2026, 12, 31))
    ax.legend(loc="best", fontsize=10, framealpha=0.93)
    if note:
        fig.text(0.5, 0.925, note, ha="center", fontsize=9, color="0.35")
        fig.tight_layout(rect=(0, 0, 1, 0.91))
    else:
        fig.tight_layout()
    out = GRAPHS / filename
    fig.savefig(out, dpi=300, bbox_inches="tight",
                metadata={"Software": "Stellarium 26.3 + Matplotlib",
                          "Data-SHA256": data_sha})
    plt.close(fig)
    print(f"wrote {out.relative_to(ROOT)}")


def main() -> None:
    raw = normalise(read_raw())
    data = {}
    for time_value, key in TIMES:
        subset = [r for r in raw if r["Time"] == time_value]
        if len(subset) != 123:
            raise ValueError(f"{time_value}: expected 123 rows, found {len(subset)}")
        data[key] = subset
        write_csv(DATA / f"sun_positions_{key}_2026.csv", subset)

    combined = sorted(raw, key=lambda r: (r["Date"], r["Time"]))
    write_csv(DATA / "combined_sun_positions_2026.csv", combined)

    hash_12pm = sha256_file(DATA / "sun_positions_12pm_2026.csv")
    hash_2pm = sha256_file(DATA / "sun_positions_2pm_2026.csv")
    hash_combined = sha256_file(DATA / "combined_sun_positions_2026.csv")

    plot_analemma(data["12pm"], "12pm", "analemma_12pm_2026.png",
                  "Solar Analemma at 12:00 PM IST — Delhi, India, 2026", hash_12pm)
    plot_analemma(data["2pm"], "2pm", "analemma_2pm_2026.png",
                  "Solar Analemma at 2:00 PM IST — Delhi, India, 2026", hash_2pm)
    plot_comparison(data, hash_combined)
    plot_time_series(
        data, "Altitude_deg", "Solar altitude above horizon (°)",
        "sun_altitude_vs_date_2026.png",
        "Solar Altitude vs Date — Delhi, India, 2026", hash_combined,
        "Apparent (refracted) solar altitude at fixed local clock times",
    )
    plot_time_series(
        data, "Azimuth_deg", "Solar azimuth (°, unwrapped)",
        "sun_azimuth_vs_date_2026.png",
        "Solar Azimuth vs Date — Delhi, India, 2026", hash_combined,
        "Azimuth unwrapped to avoid artificial 0°/360° discontinuities",
    )

    print("\nCSV SHA-256:")
    for path in sorted(DATA.glob("*.csv")):
        digest = sha256_file(path)
        print(f"  {path.name}  {digest}")


if __name__ == "__main__":
    main()
