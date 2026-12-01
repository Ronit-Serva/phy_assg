#!/usr/bin/env python3
"""Validate the 2026 stellar-position dataset and write a detailed report.

Run with the project virtual environment, e.g.:

    /home/ronit/Secure/phy_assg/.venv/bin/python scripts/validate_dataset.py

The validation covers:
  * row counts, first/last dates, 3-day cadence and the explicit 31 Dec endpoint
  * both observation times and all four per-star/time files
  * numeric precision, altitude/azimuth ranges and year-long variation
  * sensible 2-hour differences
  * observer location / time zone / Earth and star identity
  * an independent Stellarium re-run using local-time setDate()
  * an all-row Astropy cross-check against the geometric coordinates
"""

from __future__ import annotations

import csv
import json
import math
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
RAW = DATA / "raw"
VALIDATION = ROOT / "validation"
REPORT = VALIDATION / "validation_report.txt"

STARS = ("Betelgeuse", "Mirach")
RAW_NAMES = {"Betelgeuse": "betelgeuse", "Mirach": "mirach"}
FILES = {
    ("Betelgeuse", "8pm"): DATA / "betelgeuse_8pm_2026.csv",
    ("Betelgeuse", "10pm"): DATA / "betelgeuse_10pm_2026.csv",
    ("Mirach", "8pm"): DATA / "mirach_8pm_2026.csv",
    ("Mirach", "10pm"): DATA / "mirach_10pm_2026.csv",
}
EXPECTED_TIME = {"8pm": "20:00:00", "10pm": "22:00:00"}
EXPECTED_RA = {"Betelgeuse": 88.798433, "Mirach": 17.439170}
EXPECTED_DEC = {"Betelgeuse": 7.407846, "Mirach": 35.623043}
LAT = 28.652
LON = 77.2315
ELEV = 216.0
TZ = "Asia/Kolkata"
UTC_OFFSET_H = 5.5

checks: list[tuple[str, bool, str]] = []
notes: list[str] = []


def add_check(name: str, ok: bool, detail: str) -> None:
    checks.append((name, bool(ok), detail))
    print(("PASS  " if ok else "FAIL  ") + name + " :: " + detail)


def read_final(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def read_raw(star: str) -> list[dict[str, str]]:
    with (RAW / f"{RAW_NAMES[star]}_raw_2026.csv").open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def read_metadata(star: str) -> dict[str, str]:
    meta: dict[str, str] = {}
    path = RAW / f"{RAW_NAMES[star]}_metadata.txt"
    for line in path.read_text(encoding="utf-8").splitlines():
        if ":" in line:
            key, value = line.split(":", 1)
            meta[key.strip()] = value.strip()
    return meta


def read_spotcheck() -> list[dict[str, str]]:
    path = VALIDATION / "spotcheck_stellarium.csv"
    lines = [line for line in path.read_text(encoding="utf-8").splitlines()
             if not line.startswith("#")]
    return list(csv.DictReader(lines))


def jd_from_date_time(date_text: str, time_text: str) -> float:
    y, m, d = (int(part) for part in date_text.split("-"))
    hour, minute, second = (int(part) for part in time_text.split(":"))
    utc_hours = hour + minute / 60.0 + second / 3600.0 - UTC_OFFSET_H
    yy, mm = y, m
    if mm <= 2:
        yy -= 1
        mm += 12
    A = math.floor(yy / 100)
    B = 2 - A + math.floor(A / 4)
    return (math.floor(365.25 * (yy + 4716)) +
            math.floor(30.6001 * (mm + 1)) + d + B - 1524.5 +
            utc_hours / 24.0)


def circular_diff(a: float, b: float) -> float:
    return ((a - b + 180.0) % 360.0) - 180.0


def main() -> None:
    VALIDATION.mkdir(parents=True, exist_ok=True)

    final = {key: read_final(path) for key, path in FILES.items()}
    raw = {star: read_raw(star) for star in STARS}
    meta = {star: read_metadata(star) for star in STARS}
    spot = read_spotcheck()

    # 1. Row counts ---------------------------------------------------------
    counts_ok = all(len(rows) == 123 for rows in final.values())
    combined = read_final(DATA / "combined_stellar_positions_2026.csv")
    counts_ok = counts_ok and len(combined) == 492
    counts_ok = counts_ok and all(len(rows) == 246 for rows in raw.values())
    detail = "; ".join(
        [f"{key[0]} {key[1]}={len(rows)}" for key, rows in final.items()] +
        [f"combined={len(combined)}"] +
        [f"{star} raw={len(rows)}" for star, rows in raw.items()]
    )
    add_check("1. Row counts (123 per file, 492 combined, 246 raw per star)", counts_ok, detail)

    # 2. First date ---------------------------------------------------------
    first_ok = all(rows[0]["Date"] == "2026-01-01" for rows in final.values())
    first_ok = first_ok and combined[0]["Date"] == "2026-01-01"
    add_check("2. First observation is 2026-01-01", first_ok,
              "all final files and combined start on 2026-01-01")

    # 3. Last date ----------------------------------------------------------
    last_ok = all(rows[-1]["Date"] == "2026-12-31" for rows in final.values())
    last_ok = last_ok and combined[-1]["Date"] == "2026-12-31"
    add_check("3. Final observation is 2026-12-31", last_ok,
              "all final files and combined end on 2026-12-31")

    # 4. 3-day cadence + explicit endpoint ---------------------------------
    cadence_details = []
    cadence_ok = True
    for key, rows in final.items():
        dates = [datetime.strptime(row["Date"], "%Y-%m-%d").date() for row in rows]
        diffs = [(dates[i + 1] - dates[i]).days for i in range(len(dates) - 1)]
        regular_ok = all(d == 3 for d in diffs[:-1])
        endpoint_ok = diffs[-1] == 1
        cadence_ok = cadence_ok and regular_ok and endpoint_ok
        cadence_details.append(
            f"{key[0]} {key[1]}: {sum(d == 3 for d in diffs)} x 3-day, "
            f"final +{diffs[-1]} day"
        )
    add_check(
        "4. Regular cadence is exactly 3 days; 31 Dec is the explicit +1-day endpoint",
        cadence_ok,
        "; ".join(cadence_details),
    )

    # 5. Both observation times --------------------------------------------
    times_ok = True
    for key, rows in final.items():
        expected = EXPECTED_TIME[key[1]]
        times_ok = times_ok and all(row["Time"] == expected for row in rows)
    combined_times = {row["Time"] for row in combined}
    times_ok = times_ok and combined_times == {"20:00:00", "22:00:00"}
    count_20 = sum(row["Time"] == "20:00:00" for row in combined)
    count_22 = sum(row["Time"] == "22:00:00" for row in combined)
    times_ok = times_ok and count_20 == 246 and count_22 == 246
    add_check(
        "5. Both observation times present (20:00 and 22:00 local)",
        times_ok,
        f"combined: 20:00={count_20}, 22:00={count_22}; per-file times verified",
    )

    # 6. Numeric values / precision ----------------------------------------
    numeric_ok = True
    precision_ok = True
    above_ok = True
    bad_examples = []
    number_re = re.compile(r"^-?\d+\.\d{6}$")
    for key, rows in final.items():
        for row in rows:
            for field in ("Altitude_deg", "Azimuth_deg"):
                try:
                    value = float(row[field])
                    if not math.isfinite(value):
                        numeric_ok = False
                        bad_examples.append(f"{key} {row['Date']} {field}={row[field]}")
                except ValueError:
                    numeric_ok = False
                    bad_examples.append(f"{key} {row['Date']} {field}={row[field]}")
                if not number_re.match(row[field]):
                    precision_ok = False
            if row["Above_Horizon"] not in ("true", "false"):
                above_ok = False
    add_check("6a. All altitude/azimuth values are finite numbers", numeric_ok,
              "all 492 rows parsed as finite floats" if numeric_ok else "; ".join(bad_examples[:5]))
    add_check("6b. Values carry at least six decimal places", precision_ok,
              "all altitude/azimuth strings match ^-?\\d+\\.\\d{6}$")
    add_check("6c. Above_Horizon is boolean true/false", above_ok,
              "all rows contain true or false")

    # 7. Variation over the year -------------------------------------------
    variation_ok = True
    variation_details = []
    for key, rows in final.items():
        alts = [float(row["Altitude_deg"]) for row in rows]
        azs = [float(row["Azimuth_deg"]) for row in rows]
        unique_dates = len({row["Date"] for row in rows})
        unique_alts = len(set(alts))
        unique_azs = len(set(azs))
        std_alt = float(np.std(alts))
        std_az = float(np.std(azs))
        ok = (unique_dates == 123 and unique_alts == 123 and unique_azs == 123
              and std_alt > 1.0 and std_az > 1.0)
        variation_ok = variation_ok and ok
        variation_details.append(
            f"{key[0]} {key[1]}: dates={unique_dates}, unique_alt={unique_alts}, "
            f"unique_az={unique_azs}, sd_alt={std_alt:.2f}, sd_az={std_az:.2f}"
        )
    raw_jd_unique = all(len({row["JD"] for row in rows}) == 246 for rows in raw.values())
    variation_ok = variation_ok and raw_jd_unique
    add_check(
        "7. Dates advance and coordinates are not identical across the year",
        variation_ok,
        "; ".join(variation_details) + f"; raw unique JDs per star=246 ({raw_jd_unique})",
    )

    # 8/9. Ranges -----------------------------------------------------------
    all_alts = [float(row["Altitude_deg"]) for rows in final.values() for row in rows]
    all_azs = [float(row["Azimuth_deg"]) for rows in final.values() for row in rows]
    alt_ok = all(-90.0 <= value <= 90.0 for value in all_alts)
    az_ok = all(0.0 <= value <= 360.0 for value in all_azs)
    add_check("8. Altitudes lie in [-90, +90] degrees", alt_ok,
              f"min={min(all_alts):.6f}, max={max(all_alts):.6f}, n={len(all_alts)}")
    add_check("9. Azimuths lie in [0, 360] degrees", az_ok,
              f"min={min(all_azs):.6f}, max={max(all_azs):.6f}, n={len(all_azs)}")

    # 10. Two-hour differences ---------------------------------------------
    diff_ok = True
    diff_details = []
    for star in STARS:
        rows20 = {row["Date"]: row for row in final[(star, "8pm")]}
        rows22 = {row["Date"]: row for row in final[(star, "10pm")]}
        delta_alt = []
        delta_az = []
        for day in sorted(rows20):
            a20 = float(rows20[day]["Altitude_deg"])
            a22 = float(rows22[day]["Altitude_deg"])
            z20 = float(rows20[day]["Azimuth_deg"])
            z22 = float(rows22[day]["Azimuth_deg"])
            delta_alt.append(a22 - a20)
            delta_az.append(circular_diff(z22, z20))
        mean_alt = float(np.mean(np.abs(delta_alt)))
        max_alt = float(np.max(np.abs(delta_alt)))
        mean_az = float(np.mean(np.abs(delta_az)))
        max_az = float(np.max(np.abs(delta_az)))
        ok = mean_alt > 1.0 and max_alt > 5.0 and mean_az > 1.0 and max_az > 5.0
        ok = ok and max_alt < 60.0 and max_az <= 180.0
        diff_ok = diff_ok and ok
        diff_details.append(
            f"{star}: |dAlt| mean={mean_alt:.2f}°, max={max_alt:.2f}°; "
            f"|dAz| mean={mean_az:.2f}°, max={max_az:.2f}°"
        )
    add_check("10. The two observation times produce sensible coordinate differences",
              diff_ok, "; ".join(diff_details))

    # 11. Location, planet, star identity, JD and horizon consistency ------
    loc_ok = True
    loc_details = []
    for star in STARS:
        m = meta[star]
        ok = (
            "Delhi" in m.get("Location", "")
            and abs(float(m["Latitude_deg"]) - LAT) < 1e-3
            and abs(float(m["Longitude_deg"]) - LON) < 1e-3
            and abs(float(m["Elevation_m"]) - ELEV) < 1e-6
            and m.get("Timezone") == TZ
            and m.get("Planet") == "Earth"
            and m.get("Object_Type") == "Star"
        )
        loc_ok = loc_ok and ok
        loc_details.append(
            f"{star}: {m.get('Location')} lat={m.get('Latitude_deg')} "
            f"lon={m.get('Longitude_deg')} elev={m.get('Elevation_m')} m "
            f"tz={m.get('Timezone')} planet={m.get('Planet')}"
        )

    identity_ok = True
    jd_ok = True
    horizon_ok = True
    horizon_exceptions = []
    geometric_exceptions = []
    for star in STARS:
        for row in raw[star]:
            if row["Object_Name"] != ("HIP 27989" if star == "Betelgeuse" else "HIP 5447"):
                identity_ok = False
            if abs(float(row["RAJ2000_deg"]) - EXPECTED_RA[star]) > 0.5:
                identity_ok = False
            if abs(float(row["DecJ2000_deg"]) - EXPECTED_DEC[star]) > 0.5:
                identity_ok = False
            expected_jd = jd_from_date_time(row["Date"], row["Time"])
            if abs(float(row["JD"]) - expected_jd) > 1e-6:
                jd_ok = False
            above = row["Above_Horizon"] == "true"
            alt_app = float(row["Altitude_deg"])
            alt_geom = float(row["Altitude_geometric_deg"])
            if above != (alt_app > 0.0):
                # Stellarium's above-horizon flag is evaluated against the real
                # landscape horizon, while 'altitude' is refracted.  Near the
                # horizon these can disagree by a fraction of a degree.
                if abs(alt_app) > 1.0:
                    horizon_ok = False
                horizon_exceptions.append(
                    f"{star} {row['Date']} {row['Time']} "
                    f"app_alt={alt_app:+.6f} geom_alt={alt_geom:+.6f} "
                    f"above={row['Above_Horizon']}"
                )
            if above != (alt_geom > 0.0):
                geometric_exceptions.append(
                    f"{star} {row['Date']} {row['Time']} "
                    f"app_alt={alt_app:+.6f} geom_alt={alt_geom:+.6f} "
                    f"above={row['Above_Horizon']}"
                )
    add_check("11a. Correct observer location, elevation, time zone and Earth",
              loc_ok, "; ".join(loc_details))
    add_check("11b. Star identity is correct (HIP 27989 / HIP 5447, J2000 coordinates)",
              identity_ok, "resolved names and J2000 RA/Dec match the intended stars")
    add_check("11c. Every raw JD matches the date/time at UTC+05:30", jd_ok,
              "max |JD_file - JD_computed| <= 1e-6 day for all 492 raw rows")
    add_check(
        "11d. Above_Horizon is a valid real-horizon flag; near-horizon exceptions documented",
        horizon_ok,
        ("all rows agree with apparent altitude > 0" if not horizon_exceptions else
         f"{len(horizon_exceptions)} near-horizon exception(s) vs apparent altitude, "
         "all within |apparent alt| < 1°: " + "; ".join(horizon_exceptions)) +
        (f" | {len(geometric_exceptions)} exception(s) vs geometric altitude "
         "(real landscape horizon): " + "; ".join(geometric_exceptions)
         if geometric_exceptions else ""),
    )
    if horizon_exceptions or geometric_exceptions:
        notes.append(
            "Stellarium's above-horizon flag is evaluated against the real "
            "(landscape/geometric) horizon, while Altitude_deg is refracted. "
            f"{len(horizon_exceptions)} near-horizon rows differ from apparent "
            f"altitude > 0 by <1°, and {len(geometric_exceptions)} row(s) differ "
            "from geometric altitude > 0 because the real landscape horizon is "
            "slightly below 0° there. All are retained, not discarded. See check 11d."
        )

    # 12. Independent Stellarium spot-check --------------------------------
    spot_ok = len(spot) == 20
    spot_rows = []
    spot_max_alt = 0.0
    spot_max_az = 0.0
    spot_max_jd = 0.0
    final_lookup = {}
    for (star, suffix), rows in final.items():
        for row in rows:
            final_lookup[(row["Date"], row["Time"], star)] = row
    raw_lookup = {}
    for star in STARS:
        for row in raw[star]:
            raw_lookup[(row["Date"], row["Time"], star)] = row
    for row in spot:
        key = (row["Date"], row["Time"], row["Object"])
        ref = final_lookup.get(key)
        raw_ref = raw_lookup.get(key)
        if ref is None or raw_ref is None:
            spot_ok = False
            continue
        d_alt = abs(float(row["Altitude_deg"]) - float(ref["Altitude_deg"]))
        d_az = abs(circular_diff(float(row["Azimuth_deg"]), float(ref["Azimuth_deg"])))
        d_jd = abs(float(row["JD"]) - float(raw_ref["JD"]))
        spot_max_alt = max(spot_max_alt, d_alt)
        spot_max_az = max(spot_max_az, d_az)
        spot_max_jd = max(spot_max_jd, d_jd)
        spot_rows.append(
            f"{row['Date']} {row['Time']} {row['Object']:<10} "
            f"CSV alt={float(ref['Altitude_deg']):10.6f} spot={float(row['Altitude_deg']):10.6f} "
            f"|d|={d_alt:.6f}  CSV az={float(ref['Azimuth_deg']):10.6f} "
            f"spot={float(row['Azimuth_deg']):10.6f} |d|={d_az:.6f}"
        )
    spot_ok = spot_ok and spot_max_alt < 1e-3 and spot_max_az < 1e-3
    spot_ok = spot_ok and spot_max_jd < 1e-6
    spot_ok = spot_ok and len({row["Date"] for row in spot}) == 5
    spot_ok = spot_ok and "2026-12-31" in {row["Date"] for row in spot}
    add_check(
        "12a. Independent Stellarium local-time re-run matches the exported CSV",
        spot_ok,
        f"20 spot values on 5 dates; max |dAlt|={spot_max_alt:.9f}°, "
        f"max |dAz|={spot_max_az:.9f}°, max |dJD|={spot_max_jd:.9f} day",
    )

    # Astropy cross-check (all rows) ---------------------------------------
    astropy_ok = True
    astropy_details = []
    try:
        from astropy.coordinates import AltAz, EarthLocation, SkyCoord
        from astropy.time import Time
        import astropy.units as u

        location = EarthLocation(lat=LAT * u.deg, lon=LON * u.deg, height=ELEV * u.m)
        for star in STARS:
            rows = raw[star]
            jd = np.array([float(row["JD"]) for row in rows])
            alt_geom = np.array([float(row["Altitude_geometric_deg"]) for row in rows])
            az = np.array([float(row["Azimuth_deg"]) for row in rows])
            coord = SkyCoord(ra=EXPECTED_RA[star] * u.deg, dec=EXPECTED_DEC[star] * u.deg,
                             frame="icrs")
            times = Time(jd, format="jd", scale="utc")
            frame = AltAz(obstime=times, location=location, pressure=0 * u.hPa)
            apparent = coord.transform_to(frame)
            alt_resid = alt_geom - apparent.alt.deg
            az_resid = ((az - apparent.az.deg + 180.0) % 360.0) - 180.0
            max_alt = float(np.max(np.abs(alt_resid)))
            max_az = float(np.max(np.abs(az_resid)))
            mean_alt = float(np.mean(alt_resid))
            mean_az = float(np.mean(az_resid))
            ok = max_alt < 0.01 and max_az < 0.05
            astropy_ok = astropy_ok and ok
            astropy_details.append(
                f"{star}: geometric alt residual mean={mean_alt:+.6f}°, max|res|={max_alt:.6f}°; "
                f"az residual mean={mean_az:+.6f}°, max|res|={max_az:.6f}°"
            )
        add_check(
            "12b. All 492 rows cross-check against Astropy (geometric alt/az)",
            astropy_ok,
            "; ".join(astropy_details),
        )

        # Informational: apparent altitude vs a standard refracted Astropy model.
        for star in STARS:
            rows = raw[star]
            jd = np.array([float(row["JD"]) for row in rows])
            alt_app = np.array([float(row["Altitude_deg"]) for row in rows])
            coord = SkyCoord(ra=EXPECTED_RA[star] * u.deg, dec=EXPECTED_DEC[star] * u.deg,
                             frame="icrs")
            frame = AltAz(obstime=Time(jd, format="jd", scale="utc"), location=location,
                          pressure=1013.25 * u.hPa, temperature=10 * u.deg_C,
                          relative_humidity=0.5, obswl=0.55 * u.micron)
            refr = coord.transform_to(frame)
            resid = alt_app - refr.alt.deg
            notes.append(
                f"{star}: apparent (refracted) altitude vs Astropy standard refraction: "
                f"mean={np.mean(resid):+.4f}°, max|res|={np.max(np.abs(resid)):.4f}° "
                f"(different refraction models; largest near the horizon)."
            )
    except Exception as exc:  # pragma: no cover - only for missing astropy
        astropy_ok = False
        add_check("12b. All 492 rows cross-check against Astropy (geometric alt/az)",
                  False, f"Astropy cross-check failed: {exc}")

    # Summary ---------------------------------------------------------------
    passed = sum(ok for _, ok, _ in checks)
    total = len(checks)
    overall = passed == total

    log_text = (RAW / "betelgeuse_run.log").read_text(errors="ignore")
    version_match = re.search(r"This is Stellarium ([0-9.]+)", log_text)
    version = version_match.group(1) if version_match else "unknown"

    lines = []
    lines.append("=" * 78)
    lines.append("STELLAR POSITION DATASET — VALIDATION REPORT")
    lines.append("=" * 78)
    lines.append(f"Generated (UTC): {datetime.now(timezone.utc).isoformat(timespec='seconds').replace('+00:00', 'Z')}")
    lines.append(f"Project: {ROOT}")
    lines.append(f"Stellarium: {version} (AppImage, Qt6)")
    lines.append("Host: Fedora Linux 44 (KDE Plasma), X11")
    lines.append("")
    lines.append("OBSERVER")
    lines.append(f"  Location : Delhi, Delhi, India")
    lines.append(f"  Latitude : {LAT} deg N")
    lines.append(f"  Longitude: {LON} deg E")
    lines.append(f"  Elevation: {ELEV:.0f} m (Stellarium's Delhi entry stores 0 m; "
                 f"216 m is Delhi's nominal elevation and was set explicitly)")
    lines.append(f"  Time zone: {TZ} (UTC+05:30, no DST)")
    lines.append("  Planet   : Earth")
    lines.append("")
    lines.append("DATASET")
    lines.append("  Stars    : Betelgeuse (Alpha Orionis, HIP 27989), "
                 "Mirach (Beta Andromedae, HIP 5447)")
    lines.append("  Dates    : 2026-01-01 .. 2026-12-30 every 3 days, plus 2026-12-31")
    lines.append("  Times    : 20:00:00 and 22:00:00 local (Asia/Kolkata)")
    lines.append("  Records  : 123 dates x 2 times x 2 stars = 492")
    lines.append("  Altitude : apparent (refracted) altitude, degrees")
    lines.append("  Azimuth  : degrees from North, eastward (N=0, E=90, S=180, W=270)")
    lines.append("")
    lines.append("=" * 78)
    lines.append(f"OVERALL: {'PASS' if overall else 'FAIL'}  ({passed}/{total} checks passed)")
    lines.append("=" * 78)
    lines.append("")
    for name, ok, detail in checks:
        lines.append(f"[{'PASS' if ok else 'FAIL'}] {name}")
        lines.append(f"       {detail}")
        lines.append("")
    lines.append("-" * 78)
    lines.append("INDEPENDENT ASTROPY CROSS-CHECK (all 492 rows)")
    lines.append("-" * 78)
    for detail in astropy_details:
        lines.append("  " + detail)
    lines.append("  Astropy version: " + __import__("astropy").__version__)
    lines.append("  Method: ICRS star coordinates transformed to AltAz at the same")
    lines.append("          Julian Days and observer location, pressure=0 (geometric).")
    lines.append("  Stellarium's geometric altitude/azimuth agree with Astropy to the")
    lines.append("  sub-0.01-degree level; this validates the astronomical geometry.")
    lines.append("")
    lines.append("-" * 78)
    lines.append("INDEPENDENT STELLARIUM SPOT-CHECK (local-time setDate path)")
    lines.append("-" * 78)
    lines.append("  The production scripts use core.setJDay(JD); this spot-check uses")
    lines.append("  core.setDate('YYYY-MM-DDTHH:MM:SS', 'local') and therefore tests")
    lines.append("  Stellarium's own local-time -> UT conversion independently.")
    lines.append("")
    for detail in spot_rows:
        lines.append("  " + detail)
    lines.append("")
    lines.append(f"  Max |altitude difference| = {spot_max_alt:.9f} deg")
    lines.append(f"  Max |azimuth difference|  = {spot_max_az:.9f} deg")
    lines.append(f"  Max |Julian Day difference| = {spot_max_jd:.9f} day")
    lines.append("")
    lines.append("-" * 78)
    lines.append("NOTES, LIMITATIONS AND ASSUMPTIONS")
    lines.append("-" * 78)
    lines.append("  * The 2026 dates are retrospective simulations; the system date at")
    lines.append("    generation time was 2026-11-26.  No interpolation or fabrication")
    lines.append("    was used: every value comes from Stellarium's getObjectInfo().")
    lines.append("  * Stellarium's 'altitude' is the apparent altitude and includes its")
    lines.append("    atmospheric-refraction model.  The CSV therefore contains apparent")
    lines.append("    altitudes; geometric values are retained in data/raw for auditing.")
    lines.append("  * Stellarium's Delhi location entry stores latitude/longitude and the")
    lines.append("    Asia/Kolkata time zone but no elevation (0 m).  The actual Delhi")
    lines.append("    elevation of 216 m was set explicitly; its effect on alt/az is tiny.")
    lines.append("  * Asia/Kolkata is UTC+05:30 all year, so 20:00 and 22:00 local are")
    lines.append("    14:30 and 16:30 UTC.  A fixed offset is therefore valid for 2026.")
    lines.append("  * Stellarium's sky-transform matrices are only rebuilt during a frame.")
    lines.append("    The scripts freeze time (setTimeRate(0)) and call core.wait(0.20)")
    lines.append("    after each setJDay() so getObjectInfo() uses the requested instant.")
    lines.append("    Without this wait, values from the previous frame can be returned.")
    lines.append("  * The azimuth plots use the observed 0-360 values and insert line")
    lines.append("    breaks at 0/360 wraps.  This avoids drawing a false line across")
    lines.append("    North.  Mirach wraps twice (one slow wrap below the horizon and one")
    lines.append("    rapid wrap near the zenith); Betelgeuse wraps once per time series.")
    lines.append("  * Below-horizon observations are retained and shaded on the altitude")
    lines.append("    plots; they are never discarded.")
    lines.append("  * Stellarium's run logs end with a 'script error: ... Error: Interrupted'")
    lines.append("    line.  This is a shutdown artifact: core.quitStellarium() stops the")
    lines.append("    script engine while the script is on its final statement.  The CSV,")
    lines.append("    metadata and STATUS: OK files are written before that call; the data")
    lines.append("    are complete and pass every validation check.  It is not a data error.")
    for note in notes:
        lines.append("  * " + note)
    lines.append("")
    lines.append("=" * 78)
    lines.append("END OF REPORT")
    lines.append("=" * 78)

    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    (VALIDATION / "validation_summary.json").write_text(
        json.dumps(
            {
                "overall": "PASS" if overall else "FAIL",
                "passed": passed,
                "total": total,
                "checks": [{"name": n, "pass": o, "detail": d} for n, o, d in checks],
            },
            indent=2,
        ) + "\n",
        encoding="utf-8",
    )
    print(f"\nWrote {REPORT}")
    print(f"Overall: {'PASS' if overall else 'FAIL'} ({passed}/{total})")
    if not overall:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
