from pathlib import Path
import os
import xml.etree.ElementTree as ET


dataset_folder = Path(
    os.environ.get(
        "AUTOTAKEOFF_DATASET",
        r"D:\AUTOTAKEOFF\cubicasa5k\high_quality_architectural",
    )
)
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
    """Calculate polygon area in square SVG units with the shoelace formula."""
    if len(points) < 3:
        return 0

    area = 0
    for index in range(len(points)):
        next_index = (index + 1) % len(points)
        x1, y1 = points[index]
        x2, y2 = points[next_index]
        area += x1 * y2 - x2 * y1

    return abs(area) / 2


def get_quantities(svg_path):
    """Read one SVG and return room, area, wall, door, and window quantities."""
    problems = []
    room_count = 0
    total_area_m2 = 0
    total_wall_length_m = 0
    door_count = 0
    window_count = 0

    tree = ET.parse(svg_path)
    root = tree.getroot()

    for element in root.iter():
        class_name = element.attrib.get("class", "")

        if class_name.startswith("Space "):
            room_count += 1
            try:
                points = get_polygon_points(element)
                if len(points) < 3:
                    problems.append("room class has no usable polygon")
                    continue
                area_m2 = calculate_polygon_area(points) / (SVG_UNITS_PER_METRE ** 2)
                total_area_m2 += area_m2
            except (ValueError, IndexError) as error:
                problems.append(f"could not read a room polygon ({error})")

        elif class_name in ("Wall", "Wall External"):
            try:
                points = get_polygon_points(element)
                if not points:
                    problems.append("wall class has no polygon")
                    continue
                x_values = [point[0] for point in points]
                y_values = [point[1] for point in points]
                width_m = (max(x_values) - min(x_values)) / SVG_UNITS_PER_METRE
                height_m = (max(y_values) - min(y_values)) / SVG_UNITS_PER_METRE
                total_wall_length_m += max(width_m, height_m)
            except (ValueError, IndexError) as error:
                problems.append(f"could not read a wall polygon ({error})")
        elif class_name.startswith("Door ") and class_name != "Doors":
            door_count += 1

        elif class_name == "Window Regular":
            window_count += 1

    if room_count == 0:
        problems.append('no classes beginning with "Space " were found')
    if total_wall_length_m == 0:
        problems.append('no usable "Wall" or "Wall External" polygons were found')
    if door_count == 0:
        problems.append('no physical door elements were found')
    if window_count == 0:
        problems.append('no "Window Regular" elements were found')
    return room_count, total_area_m2, total_wall_length_m, door_count, window_count, problems


# Select the first 10 folders, in name order, that contain model.svg.
svg_files = []
for folder in sorted(dataset_folder.iterdir(), key=lambda path: path.name):
    if folder.is_dir():
        svg_path = folder / "model.svg"
        if svg_path.is_file():
            svg_files.append((folder.name, svg_path))
            if len(svg_files) == 10:
                break

print("Folder | Rooms | Area (m²) | Wall Length (m) | Doors | Windows")
print("-" * 70)

problems_found = False

for folder_name, svg_path in svg_files:
    try:
        room_count, area, wall_length, doors, windows, problems = get_quantities(svg_path)
        print(
            f"{folder_name} | {room_count} | {area:.2f} | "
            f"{wall_length:.2f} | {doors} | {windows}"
        )
        if problems:
            problems_found = True
            for problem in sorted(set(problems)):
                print(f"  Problem in {folder_name}: {problem}")
    except (ET.ParseError, OSError, ValueError) as error:
        problems_found = True
        print(f"{folder_name} | ERROR | - | - | - | -")
        print(f"  Problem in {folder_name}: {error}")

if not svg_files:
    print(f"No folders containing model.svg were found in {dataset_folder}")

print()
if not problems_found:
    print("Problems: none reported for these 10 SVG files.")
