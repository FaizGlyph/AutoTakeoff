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

# These are the annotation classes we want to count.
classes_to_count = ["Door Swing Beside", "Doors", "Window Regular"]
counts = {class_name: 0 for class_name in classes_to_count}

# Read each SVG element and count exact class matches.
tree = ET.parse(svg_path)
root = tree.getroot()

for element in root.iter():
    class_name = element.attrib.get("class", "")

    if class_name in counts:
        counts[class_name] += 1

print(f"Counts in {svg_path.name}:")
for class_name, count in counts.items():
    print(f"{class_name}: {count}")
