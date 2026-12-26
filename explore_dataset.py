from pathlib import Path
import os
import xml.etree.ElementTree as ET


DATASET_ROOT = Path(
    os.environ.get(
        "AUTOTAKEOFF_DATASET",
        r"D:\AUTOTAKEOFF\cubicasa5k\high_quality_architectural",
    )
)
svg_path = DATASET_ROOT / "41" / "model.svg"

tree = ET.parse(svg_path)
root = tree.getroot()


wall_number = 0


for element in root.iter():

    class_name = element.attrib.get("class", "")

    if class_name not in ["Wall", "Wall External"]:
        continue

    # Find the wall polygon
    polygon = None

    for child in element:

        if child.tag.split("}")[-1] == "polygon":
            polygon = child
            break

    if polygon is None:
        continue

    points_text = polygon.attrib.get("points", "").strip()
    values = points_text.replace(",", " ").split()

    points = []

    for i in range(0, len(values), 2):

        x = float(values[i])
        y = float(values[i + 1])

        points.append((x, y))

    # Calculate bounding dimensions
    x_values = [point[0] for point in points]
    y_values = [point[1] for point in points]

    width_svg = max(x_values) - min(x_values)
    height_svg = max(y_values) - min(y_values)

    width_m = width_svg / 100
    height_m = height_svg / 100

    length_m = max(width_m, height_m)

    wall_number += 1

    print()
    print(f"WALL {wall_number}")
    print("-" * 40)
    print("Class:", class_name)
    print("Points:", points)
    print(f"Width:  {width_m:.2f} m")
    print(f"Height: {height_m:.2f} m")
    print(f"Length used: {length_m:.2f} m")

    if wall_number == 5:
        break