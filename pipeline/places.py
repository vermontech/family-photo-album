"""GPS points to place names, offline: nearest town from the GeoNames list (CC BY 4.0). No point ever leaves this Mac.

  python3 places.py --geonames <folder with cities500.zip, admin1CodesASCII.txt, countryInfo.txt> --work <dir>
Writes <work>/places.json for build_site.py.
"""
from __future__ import annotations

import argparse
import io
import json
import re
import zipfile
from collections import defaultdict
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from make_thumbs import read_jsonl

FAR_KM = 60  # farther than this from any town (open sea, wilderness): no place name rather than a wrong one
EARTH_KM = 6371.0


def on_sphere(lat: np.ndarray, lon: np.ndarray) -> np.ndarray:
    """Points on a unit ball, so the nearest one is right across the date line and near the poles."""
    la, lo = np.radians(lat), np.radians(lon)
    return np.column_stack([np.cos(la) * np.cos(lo), np.cos(la) * np.sin(lo), np.sin(la)])


def load_towns(folder: Path) -> tuple[list[str], np.ndarray]:
    """("Springfield, Illinois" / "Paris, France", lat-lon) per town."""
    states = {r[0]: r[1] for r in (l.split("\t") for l in (folder / "admin1CodesASCII.txt").read_text(encoding="utf-8").splitlines())}
    countries = {r[0]: r[4] for r in (l.split("\t") for l in (folder / "countryInfo.txt").read_text(encoding="utf-8").splitlines()
                                      if l and not l.startswith("#"))}
    names, points = [], []
    with zipfile.ZipFile(folder / "cities500.zip") as z, z.open("cities500.txt") as raw:
        for line in io.TextIOWrapper(raw, encoding="utf-8"):
            c = line.split("\t")
            if c[7] == "PPLX":  # a district of a city: the city is the name people use
                continue
            region = states.get(f"{c[8]}.{c[10]}") if c[8] in ("US", "CA") else countries.get(c[8])
            names.append(f"{c[1]}, {region}" if region else c[1])
            points.append((float(c[4]), float(c[5])))
    return names, np.array(points)


def name_points(points: list[list[float]], names: list[str], towns: np.ndarray) -> list[str | None]:
    if not points:
        return []
    p = np.array(points, dtype=float)
    chord, row = cKDTree(on_sphere(towns[:, 0], towns[:, 1])).query(on_sphere(p[:, 0], p[:, 1]))
    km = 2 * EARTH_KM * np.arcsin(np.clip(chord / 2, 0, 1))
    return [names[r] if d <= FAR_KM else None for r, d in zip(row, km)]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--geonames", type=Path, required=True)
    ap.add_argument("--work", type=Path, required=True)
    a = ap.parse_args()
    placed = [r for r in read_jsonl(a.work / "results.jsonl") if r.get("gps")]
    groups: dict[str, list[str]] = defaultdict(list)
    for r, name in zip(placed, name_points([r["gps"] for r in placed], *load_towns(a.geonames))):
        if name:
            groups[name].append(r["sha"])
    out = [{"id": re.sub(r"[^a-z0-9]+", "-", n.lower()).strip("-"), "name": n, "shas": s}
           for n, s in sorted(groups.items(), key=lambda g: -len(g[1]))]
    part = a.work / "places.part"
    part.write_text(json.dumps({"places": out}), encoding="utf-8")
    part.replace(a.work / "places.json")
    print(f"{len(placed)} pictures with a place, {len(out)} towns; biggest: " + "; ".join(f"{g['name']} {len(g['shas'])}" for g in out[:15]))


if __name__ == "__main__":
    main()
