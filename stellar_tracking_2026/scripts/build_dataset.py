#!/usr/bin/env python3
"""Build the final CSV deliverables and the four Matplotlib graphs.

Inputs : data/raw/{betelgeuse,mirach}_raw_2026.csv  (246 rows each)
Outputs: data/*.csv, graphs/*.png

The raw files contain one row per date/time/star, including extra validation
columns (JD, resolved name, J2000 coordinates, geometric alt/az).  The final
per-star/time files use the required five-column schema exactly.
"""

from __future__ import annotations

import csv
import math
from datetime import datetime, timedelta
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
DATA = ROOT / "data"
GRAPHS = ROOT / "graphs"

STARS = ("Betelgeuse", "Mirach")
RAW_NAMES = {"Betelgeuse": "betelgeuse", "Mirach": "mirach"}
TIMES = (("20:00:00", "8pm"), ("22:00:00", "10pm"))
FINAL_HEADER = ["Date", "Time", "Altitude_deg", "Azimuth_deg", "Above_Horizon"]


def read_raw(star: str) -> list[dict[str, str]]:
    path = RAW / f"{RAW_NAMES[star]}_raw_2026.csv"
    with path.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    if len(rows) != 246:
        raise ValueError(f"{path}: expected 246 rows, found {len(rows)}")
    return rows


def write_csv(path: Path, header: list[str], rows: list[list[str]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def build_final_csvs() -> dict[str, list[dict[str, str]]]:
    all_rows: dict[str, list[dict[str, str]]] = {}

    for star in STARS:
        rows = read_raw(star)
        all_rows[star] = rows
        for time_value, suffix in TIMES:
            subset = [row for row in rows if row["Time"] == time_value]
            if len(subset) != 123:
                raise ValueError(
                    f"{star} {time_value}: expected 123 rows, found {len(subset)}"
                )
            out_rows = [
                [
                    row["Date"],
                    row["Time"],
                    row["Altitude_deg"],
                    row["Azimuth_deg"],
                    row["Above_Horizon"],
                ]
                for row in subset
            ]
            out_path = DATA / f"{RAW_NAMES[star]}_{suffix}_2026.csv"
            write_csv(out_path, FINAL_HEADER, out_rows)
            print(f"wrote {out_path.relative_to(ROOT)} ({len(out_rows)} rows)")

    combined: list[list[str]] = []
    for star in STARS:
        for row in all_rows[star]:
            combined.append(
                [
                    row["Date"],
                    row["Time"],
                    star,
                    row["Altitude_deg"],
                    row["Azimuth_deg"],
                    row["Above_Horizon"],
                ]
            )
    combined.sort(key=lambda r: (r[0], r[1], r[2]))
    if len(combined) != 492:
        raise ValueError(f"combined dataset has {len(combined)} rows, expected 492")
    combined_path = DATA / "combined_stellar_positions_2026.csv"
    write_csv(
        combined_path,
        ["Date", "Time", "Star", "Altitude_deg", "Azimuth_deg", "Above_Horizon"],
        combined,
    )
    print(f"wrote {combined_path.relative_to(ROOT)} ({len(combined)} rows)")
    return all_rows


def load_final(star: str, suffix: str) -> tuple[list[datetime], np.ndarray, np.ndarray]:
    path = DATA / f"{RAW_NAMES[star]}_{suffix}_2026.csv"
    dates: list[datetime] = []
    alt: list[float] = []
    az: list[float] = []
    with path.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            dates.append(datetime.strptime(row["Date"], "%Y-%m-%d"))
            alt.append(float(row["Altitude_deg"]))
            az.append(float(row["Azimuth_deg"]))
    return dates, np.asarray(alt), np.asarray(az)


def wrap_breaks(values: np.ndarray) -> np.ndarray:
    """Insert NaN where azimuth wraps across 0/360 so no line crosses North."""
    out = values.astype(float).copy()
    for i in range(1, len(values)):
        if abs(values[i] - values[i - 1]) > 180.0:
            out[i] = np.nan
    return out


def style_date_axis(ax: plt.Axes, dates: list[datetime]) -> None:
    ax.set_xlim(dates[0] - timedelta(days=4), dates[-1] + timedelta(days=4))
    ax.xaxis.set_major_locator(mdates.MonthLocator())
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b"))
    ax.xaxis.set_minor_locator(mdates.DayLocator(interval=14))
    ax.tick_params(axis="x", which="major", labelsize=11)
    ax.tick_params(axis="x", which="minor", length=3)
    ax.set_xlabel("Observation date (2026)", fontsize=12)


def add_titles(fig: plt.Figure, title: str, subtitle: str) -> None:
    fig.suptitle(title, fontsize=16, fontweight="bold", y=0.985)
    fig.text(0.5, 0.925, subtitle, ha="center", va="top", fontsize=9, color="0.30")
    fig.subplots_adjust(top=0.86, left=0.075, right=0.985, bottom=0.10)


def plot_altitude(star: str) -> None:
    series = {suffix: load_final(star, suffix) for _, suffix in TIMES}
    fig, ax = plt.subplots(figsize=(14, 7.2))

    ax.axhspan(-90, 0, color="0.90", zorder=0)
    ax.axhline(0, color="0.25", linewidth=1.0, zorder=1)

    colors = {"8pm": "#1f77b4", "10pm": "#d62728"}
    styles = {"8pm": "-", "10pm": "--"}
    markers = {"8pm": "o", "10pm": "s"}
    labels = {"8pm": "20:00 IST", "10pm": "22:00 IST"}

    below_counts = {}
    for suffix, (dates, alt, _az) in series.items():
        below_counts[suffix] = int(np.sum(alt < 0))
        ax.plot(
            dates,
            alt,
            linestyle=styles[suffix],
            marker=markers[suffix],
            markersize=3.2,
            linewidth=1.4,
            color=colors[suffix],
            label=labels[suffix],
            zorder=3,
        )

    style_date_axis(ax, series["8pm"][0])
    ax.set_ylim(-90, 90)
    ax.set_yticks(range(-90, 91, 15))
    ax.set_ylabel("Apparent altitude (degrees)", fontsize=12)
    ax.grid(which="major", color="0.75", linewidth=0.7, alpha=0.8)
    ax.grid(which="minor", color="0.90", linewidth=0.4, alpha=0.7)

    handles = [
        Line2D([0], [0], color=colors["8pm"], linestyle="-", marker="o",
               markersize=5, label=labels["8pm"]),
        Line2D([0], [0], color=colors["10pm"], linestyle="--", marker="s",
               markersize=5, label=labels["10pm"]),
        Patch(facecolor="0.90", edgecolor="none", label="Below horizon (alt < 0°)"),
    ]
    ax.legend(handles=handles, loc="lower left", framealpha=0.95, fontsize=10)

    note = (
        f"Below-horizon observations retained: "
        f"20:00 = {below_counts['8pm']}/123, 22:00 = {below_counts['10pm']}/123"
    )
    ax.text(
        0.99, 0.02, note, transform=ax.transAxes, ha="right", va="bottom",
        fontsize=9, color="0.25",
        bbox=dict(boxstyle="round,pad=0.35", facecolor="white", edgecolor="0.7", alpha=0.9),
    )

    add_titles(
        fig,
        f"{star} — Apparent Altitude vs Date (2026)",
        "Delhi, India (28.652°N, 77.2315°E, 216 m) | Asia/Kolkata (UTC+05:30) | "
        "apparent altitude includes atmospheric refraction",
    )
    out = GRAPHS / f"{RAW_NAMES[star]}_altitude.png"
    fig.savefig(out, dpi=300)
    plt.close(fig)
    print(f"wrote {out.relative_to(ROOT)}")


def plot_azimuth(star: str) -> None:
    series = {suffix: load_final(star, suffix) for _, suffix in TIMES}
    fig, ax = plt.subplots(figsize=(14, 7.2))

    colors = {"8pm": "#1f77b4", "10pm": "#d62728"}
    styles = {"8pm": "-", "10pm": "--"}
    markers = {"8pm": "o", "10pm": "s"}
    labels = {"8pm": "20:00 IST", "10pm": "22:00 IST"}

    gap_counts = {}
    wrap_dates = []
    for suffix, (dates, _alt, az) in series.items():
        broken = wrap_breaks(az)
        gap_counts[suffix] = int(np.sum(np.isnan(broken)))
        for i in range(1, len(az)):
            if abs(az[i] - az[i - 1]) > 180.0:
                wrap_dates.append((dates[i], colors[suffix]))
        ax.plot(
            dates,
            broken,
            linestyle=styles[suffix],
            marker=markers[suffix],
            markersize=3.2,
            linewidth=1.4,
            color=colors[suffix],
            label=labels[suffix],
            zorder=3,
        )

    for wrap_date, color in wrap_dates:
        ax.axvline(wrap_date, color=color, linestyle=":", linewidth=1.0,
                   alpha=0.45, zorder=2)

    style_date_axis(ax, series["8pm"][0])
    ax.set_ylim(0, 360)
    ax.set_yticks([0, 45, 90, 135, 180, 225, 270, 315, 360])
    ax.set_yticklabels(
        ["0° N", "45°", "90° E", "135°", "180° S", "225°", "270° W", "315°", "360° N"]
    )
    ax.set_ylabel("Apparent azimuth (degrees from North, eastward)", fontsize=12)
    for value in (90, 180, 270):
        ax.axhline(value, color="0.75", linewidth=0.7, linestyle=":", zorder=1)
    ax.grid(which="major", color="0.80", linewidth=0.6, alpha=0.7)
    ax.grid(which="minor", axis="x", color="0.92", linewidth=0.4, alpha=0.7)

    handles = [
        Line2D([0], [0], color=colors["8pm"], linestyle="-", marker="o",
               markersize=5, label=labels["8pm"]),
        Line2D([0], [0], color=colors["10pm"], linestyle="--", marker="s",
               markersize=5, label=labels["10pm"]),
        Line2D([0], [0], color="0.45", linestyle=":", linewidth=1.2,
               label="0°/360° wrap (line break)"),
    ]
    ax.legend(handles=handles, loc="lower left", framealpha=0.95, fontsize=10)

    note = (
        "Azimuth is circular: 0° and 360° are the same direction (North).\n"
        "Line breaks mark 0°/360° wraps; no line is drawn across the discontinuity.\n"
        f"Breaks: 20:00 = {gap_counts['8pm']}, 22:00 = {gap_counts['10pm']}"
    )
    ax.text(
        0.99, 0.02, note, transform=ax.transAxes, ha="right", va="bottom",
        fontsize=8.5, color="0.25",
        bbox=dict(boxstyle="round,pad=0.35", facecolor="white", edgecolor="0.7", alpha=0.9),
    )

    add_titles(
        fig,
        f"{star} — Apparent Azimuth vs Date (2026)",
        "Delhi, India (28.652°N, 77.2315°E, 216 m) | Asia/Kolkata (UTC+05:30) | "
        "Stellarium azimuth convention: N=0°, E=90°, S=180°, W=270°",
    )
    out = GRAPHS / f"{RAW_NAMES[star]}_azimuth.png"
    fig.savefig(out, dpi=300)
    plt.close(fig)
    print(f"wrote {out.relative_to(ROOT)}")


def main() -> None:
    GRAPHS.mkdir(parents=True, exist_ok=True)
    build_final_csvs()
    for star in STARS:
        plot_altitude(star)
        plot_azimuth(star)


if __name__ == "__main__":
    main()
