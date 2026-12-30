# /// script
# requires-python = ">=3.10"
# dependencies = ["pyshp>=2.3", "shapely>=2.1", "tomli>=2.0"]
# ///
"""Take the outlines of countries and their parts for a map out of the file of Natural Earth.

The result, ``places/outlines/outlines.geojson``, is in degrees and holds three kinds of areas:
the parts of a country with elections of their own, whole countries, and the land around them.
Borders are simplified together, so that two neighbours keep one common border. Islands under
``SMALLEST_ISLAND`` are left out, and the maker says how many.

    uv run --script makers/outlines.py
"""

from __future__ import annotations

import hashlib
import json
import math
from collections import defaultdict
from pathlib import Path
from typing import Any

import shapefile
import shapely
import tomli
from shapely.affinity import scale
from shapely.geometry import MultiPolygon, Polygon, box, mapping, shape
from shapely.geometry.base import BaseGeometry

FOLDER = Path(__file__).parents[1] / "places" / "outlines"
NAME = "ne_10m_admin_1_states_provinces.zip"
# west, south, east, north of what a map of the two countries can show, in degrees
WINDOW = (-18.0, 44.5, 21.0, 63.0)
# km per degree of longitude and of latitude, at the middle of the window
KM_LONGITUDE, KM_LATITUDE = 111.32 * math.cos(math.radians(53)), 111.2
TOLERANCE = 2.0  # km, about a pixel of the map
SMALLEST_ISLAND = 25.0  # km^2
# the countries whose parts are areas of their own, and those shown as one
DIVIDED = {"DEU": "de"}
WHOLE = {"DEU": "de.bund", "GBR": "uk.union"}


def read_areas(path: Path) -> dict[str, dict[str, Any]]:
    """Every area in the window, in km: Länder by id, other countries by their code."""
    pieces: dict[str, list[BaseGeometry]] = defaultdict(list)
    names: dict[str, dict[str, str]] = {}
    with shapefile.Reader(str(path), encoding="utf-8") as reader:
        for item in reader.iterShapeRecords():
            fields = item.record.as_dict()
            west, south, east, north = item.shape.bbox
            if west > WINDOW[2] or east < WINDOW[0] or south > WINDOW[3] or north < WINDOW[1]:
                continue
            country = fields["adm0_a3"]
            key = country
            if country in DIVIDED:
                key = f"{DIVIDED[country]}.{fields['iso_3166_2'].split('-')[1].lower()}"
                names[key] = {"en": fields["name_en"], "de": fields["name_de"]}
            pieces[key].append(shapely.make_valid(shape(item.shape.__geo_interface__)))
    window = box(*WINDOW)
    areas = {}
    for key, its in pieces.items():
        area = shapely.union_all(its).intersection(window)
        if not area.is_empty:
            in_km = scale(area, KM_LONGITUDE, KM_LATITUDE, origin=(0, 0))
            areas[key] = {"names": names.get(key), "area": in_km}
    return areas


def leave_out_islands(area: BaseGeometry) -> tuple[MultiPolygon, int]:
    """The area without its small islands, and how many were left out."""
    parts = [part for part in shapely.get_parts(area) if isinstance(part, Polygon)]
    kept = [part for part in parts if part.area >= SMALLEST_ISLAND]
    return MultiPolygon(kept), len(parts) - len(kept)


def describe(key: str, kind: str, area: BaseGeometry, names: dict[str, str] | None) -> dict:
    """An area as a GeoJSON feature in degrees, with the place for its name."""
    largest = max(shapely.get_parts(area), key=lambda part: part.area)
    middle = shapely.maximum_inscribed_circle(largest).coords[0]
    degrees = scale(area, 1 / KM_LONGITUDE, 1 / KM_LATITUDE, origin=(0, 0))
    label = [round(middle[0] / KM_LONGITUDE, 3), round(middle[1] / KM_LATITUDE, 3)]
    properties = {"kind": kind, "label": label, **({"names": names} if names else {})}
    geometry = mapping(shapely.set_precision(degrees, 0.001))
    return {"type": "Feature", "id": key, "properties": properties, "geometry": geometry}


def main() -> None:
    """Build the outlines and say what was left out."""
    path = FOLDER / "as_found" / NAME
    expected = tomli.loads((FOLDER / "source.toml").read_text(encoding="utf-8"))[NAME]["sha256"]
    if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        raise ValueError(f"{path} is not the file that source.toml describes")

    areas = read_areas(path)
    parts = sorted(key for key in areas if "." in key)
    if len(parts) != 16:
        raise ValueError(f"expected the 16 Länder, found {len(parts)}: {parts}")

    # simplified in one go: a common border stays common
    simple = shapely.coverage_simplify([its["area"] for its in areas.values()], TOLERANCE)
    left_out = 0
    for its, area in zip(areas.values(), simple, strict=True):
        its["area"], number = leave_out_islands(area)
        left_out += number

    features = [describe(key, "part", areas[key]["area"], areas[key]["names"]) for key in parts]
    for country, key in WHOLE.items():
        own = [areas[part]["area"] for part in parts] if country in DIVIDED else None
        area = shapely.union_all(own) if own else areas[country]["area"]
        features.append(describe(key, "whole", area, None))
    around = [
        describe(key, "around", its["area"], None)
        for key, its in sorted(areas.items())
        if "." not in key and key not in WHOLE and not its["area"].is_empty
    ]
    result = {"type": "FeatureCollection", "features": features + around}
    target = FOLDER / "outlines.geojson"
    text = json.dumps(result, ensure_ascii=False, separators=(",", ":"))
    target.write_text(
        text.replace('{"type":"Feature",', '\n{"type":"Feature",') + "\n",
        encoding="utf-8",
        newline="\n",
    )
    print(
        f"{target.name}: {len(parts)} parts, {len(WHOLE)} countries, {len(around)} around, "
        f"{left_out} islands under {SMALLEST_ISLAND:g} km^2 left out, {len(text) // 1000} kB"
    )


if __name__ == "__main__":
    main()
