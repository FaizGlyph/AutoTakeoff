"""Validate room, wall, door, and window quantities for 30 numeric plans.

Reads dataset SVGs only. Uses complete SVG class attributes and standard library
XML parsing; it does not modify any files.
"""

from collections import Counter
import os
from pathlib import Path
import math
import xml.etree.ElementTree as ET


DATASET = Path(
    os.environ.get(
        "AUTOTAKEOFF_DATASET",
        r"D:\AUTOTAKEOFF\cubicasa5k\high_quality_architectural",
    )
)
PLAN_LIMIT = 30
SVG_UNITS_PER_METRE = 100.0
EXPECTED_DOOR_CLASSES = {
    "Door None Beside",
    "Door RollUp Beside",
    "Door Slide Beside",
    "Door Swing Beside",
    "Door Swing Opposite",
    "Door Zfold Beside",
}
EXPECTED_WINDOW_CLASSES = {"Window Regular"}


def local_name(tag):
    return tag.rsplit("}", 1)[-1]


def first_polygon_points(element):
    """Return the first descendant polygon's points, or raise on bad data."""
    polygon = next(
        (child for child in element.iter() if local_name(child.tag) == "polygon"),
        None,
    )
    if polygon is None:
        raise ValueError("no polygon found")

    values = polygon.attrib.get("points", "").replace(",", " ").split()
    if len(values) < 6 or len(values) % 2:
        raise ValueError("polygon has missing or malformed points")
    try:
        points = [(float(values[i]), float(values[i + 1])) for i in range(0, len(values), 2)]
    except ValueError as exc:
        raise ValueError("polygon contains a non-numeric coordinate") from exc
    if not all(math.isfinite(value) for point in points for value in point):
        raise ValueError("polygon contains a non-finite coordinate")
    return points


def polygon_area(points):
    return abs(
        sum(
            points[i][0] * points[(i + 1) % len(points)][1]
            - points[(i + 1) % len(points)][0] * points[i][1]
            for i in range(len(points))
        )
    ) / 2.0


def inspect_plan(plan_dir):
    svg_path = plan_dir / "model.svg"
    if not svg_path.is_file():
        return {"folder": plan_dir.name, "status": "MISSING model.svg"}

    try:
        root = ET.parse(svg_path).getroot()
    except (ET.ParseError, OSError) as exc:
        return {"folder": plan_dir.name, "status": f"MALFORMED SVG: {exc}"}

    row = {
        "folder": plan_dir.name,
        "status": "OK",
        "room_count": 0,
        "room_area_m2": 0.0,
        "wall_length_m": 0.0,
        "door_count": 0,
        "window_count": 0,
        "door_classes": Counter(),
        "window_classes": Counter(),
        "door_containers": 0,
        "unexpected": set(),
        "errors": [],
    }

    for element in root.iter():
        class_value = element.attrib.get("class", "")
        tag = local_name(element.tag)

        if class_value.startswith("Space "):
            try:
                points = first_polygon_points(element)
                row["room_area_m2"] += polygon_area(points) / (SVG_UNITS_PER_METRE ** 2)
                row["room_count"] += 1
            except ValueError as exc:
                row["errors"].append(f"room {class_value!r}: {exc}")

        if class_value in {"Wall", "Wall External"}:
            try:
                points = first_polygon_points(element)
                xs = [point[0] for point in points]
                ys = [point[1] for point in points]
                row["wall_length_m"] += max(max(xs) - min(xs), max(ys) - min(ys)) / SVG_UNITS_PER_METRE
            except ValueError as exc:
                row["errors"].append(f"wall {class_value!r}: {exc}")

        if class_value == "Doors":
            if tag == "g":
                row["door_containers"] += 1
        elif class_value.startswith("Door "):
            if tag == "g":
                row["door_count"] += 1
                row["door_classes"][class_value] += 1
                if class_value not in EXPECTED_DOOR_CLASSES:
                    row["unexpected"].add(("Door", class_value, tag))
            else:
                row["unexpected"].add(("Door annotation is not a group", class_value, tag))

        if "Window" in class_value:
            if class_value == "Window Regular" and tag == "g":
                row["window_count"] += 1
                row["window_classes"][class_value] += 1
            else:
                row["unexpected"].add(("Window", class_value, tag))

    if row["errors"]:
        row["status"] = f"EXTRACTION ISSUES ({len(row['errors'])})"
    return row


def main():
    plan_dirs = sorted(
        (path for path in DATASET.iterdir() if path.is_dir() and path.name.isdigit()),
        key=lambda path: int(path.name),
    )[:PLAN_LIMIT]
    rows = [inspect_plan(plan_dir) for plan_dir in plan_dirs]

    print(f"Dataset: {DATASET}")
    print(f"Selected {len(plan_dirs)} numeric folders: {', '.join(path.name for path in plan_dirs)}")
    print("Wall length is an estimate using the longest polygon bounding-box dimension.")
    print("\nPER-PLAN RESULTS")
    print("Folder | Rooms | Room area (m^2) | Estimated wall length (m) | Doors | Windows | Status")
    for row in rows:
        if row["status"] in {"OK"} or row["status"].startswith("EXTRACTION"):
            print(
                f"{row['folder']} | {row['room_count']} | {row['room_area_m2']:.2f} | "
                f"{row['wall_length_m']:.2f} | {row['door_count']} | {row['window_count']} | {row['status']}"
            )
        else:
            print(f"{row['folder']} | - | - | - | - | - | {row['status']}")

    door_totals = Counter()
    window_totals = Counter()
    unexpected = set()
    failures = []
    containers = 0
    aggregate = Counter()
    for row in rows:
        if row["status"] not in {"OK", "EXTRACTION ISSUES (0)"} and not row["status"].startswith("EXTRACTION ISSUES"):
            failures.append((row["folder"], row["status"]))
        if row.get("errors"):
            failures.append((row["folder"], "; ".join(row["errors"])))
        aggregate["rooms"] += row.get("room_count", 0)
        aggregate["doors"] += row.get("door_count", 0)
        aggregate["windows"] += row.get("window_count", 0)
        aggregate["containers"] += row.get("door_containers", 0)
        aggregate["room_area_m2"] += row.get("room_area_m2", 0.0)
        aggregate["wall_length_m"] += row.get("wall_length_m", 0.0)
        door_totals.update(row.get("door_classes", {}))
        window_totals.update(row.get("window_classes", {}))
        unexpected.update(row.get("unexpected", set()))
        containers += row.get("door_containers", 0)

    print("\nDOOR CLASS BREAKDOWN (physical groups)")
    for class_value, count in sorted(door_totals.items()):
        print(f"{class_value}: {count}")
    print(f"Doors containers excluded: {containers}")

    print("\nWINDOW CLASS BREAKDOWN (counted groups)")
    for class_value, count in sorted(window_totals.items()):
        print(f"{class_value}: {count}")

    print("\nUNEXPECTED DOOR/WINDOW CLASSES OR TAGS")
    if unexpected:
        for category, class_value, tag in sorted(unexpected):
            print(f"{category}: class={class_value!r}, tag={tag}")
    else:
        print("None")

    print("\nMISSING, MALFORMED, OR EXTRACTION ISSUES")
    if failures:
        for folder, detail in failures:
            print(f"{folder}: {detail}")
    else:
        print("None")

    print("\nAGGREGATE TOTALS")
    print(f"Plans selected: {len(plan_dirs)}")
    print(f"Plans processed without errors: {len(plan_dirs) - len(failures)}")
    print(f"Room count: {aggregate['rooms']}")
    print(f"Total room area: {aggregate['room_area_m2']:.2f} m^2")
    print(f"Estimated wall length: {aggregate['wall_length_m']:.2f} m")
    print(f"Physical doors: {aggregate['doors']}")
    print(f"Windows: {aggregate['windows']}")
    print(f"Doors containers excluded: {aggregate['containers']}")
    print(f"All 30 plans processed successfully: {'YES' if len(plan_dirs) == PLAN_LIMIT and not failures else 'NO'}")


if __name__ == "__main__":
    main()
