from pathlib import Path
import os
import sys
import xml.etree.ElementTree as ET


DATASET_ROOT = Path(
    os.environ.get(
        "AUTOTAKEOFF_DATASET",
        r"D:\AUTOTAKEOFF\cubicasa5k\high_quality_architectural",
    )
)
svg_path = Path(sys.argv[1]) if len(sys.argv) > 1 else DATASET_ROOT / "41" / "model.svg"
SVG_UNITS_PER_METRE = 100


def get_polygon_points(element):
    """Return the first polygon's points as (x, y) pairs."""
    polygon = None

    for child in element.iter():
        if child.tag.split("}")[-1] == "polygon":
            polygon = child
            break

    if polygon is None:
        return []

    values = polygon.attrib.get("points", "").replace(",", " ").split()
    points = []

    for index in range(0, len(values) - 1, 2):
        x = float(values[index])
        y = float(values[index + 1])
        points.append((x, y))

    return points


def calculate_polygon_area(points):
    """Calculate polygon area in square SVG units using the shoelace formula."""
    if len(points) < 3:
        return 0

    area = 0
    for index in range(len(points)):
        next_index = (index + 1) % len(points)
        x1, y1 = points[index]
        x2, y2 = points[next_index]
        area += x1 * y2 - x2 * y1

    return abs(area) / 2


tree = ET.parse(svg_path)
root = tree.getroot()

rooms = []
total_area_m2 = 0
wall_length_m = 0
door_counts = {}
window_count = 0

for element in root.iter():
    class_name = element.attrib.get("class", "")

    if class_name.startswith("Space "):
        room_name = class_name[len("Space "):]
        points = get_polygon_points(element)
        area_m2 = calculate_polygon_area(points) / (SVG_UNITS_PER_METRE ** 2)
        rooms.append((room_name, area_m2))
        total_area_m2 += area_m2

    elif class_name in ("Wall", "Wall External"):
        points = get_polygon_points(element)
        if points:
            x_values = [point[0] for point in points]
            y_values = [point[1] for point in points]
            width_m = (max(x_values) - min(x_values)) / SVG_UNITS_PER_METRE
            height_m = (max(y_values) - min(y_values)) / SVG_UNITS_PER_METRE
            wall_length_m += max(width_m, height_m)

    elif class_name.startswith("Door ") and class_name != "Doors":
        door_counts[class_name] = door_counts.get(class_name, 0) + 1
    elif class_name == "Window Regular":
        window_count += 1


total_doors = sum(door_counts.values())
total_windows = window_count

print("QUANTITY SUMMARY")
print("=" * 40)
print("Room areas:")
for room_name, area_m2 in rooms:
    print(f"  {room_name}: {area_m2:.2f} m2")
print(f"Total floor/room area: {total_area_m2:.2f} m2")
print(f"Total wall length: {wall_length_m:.2f} m")
print()
print("Doors:")
for class_name in sorted(door_counts):
    print(f"{class_name}: {door_counts[class_name]}")
print(f"Total physical doors: {total_doors}")
print()
print("Windows:")
print(f"  Window Regular: {window_count}")
print(f"  Total windows: {total_windows}")
