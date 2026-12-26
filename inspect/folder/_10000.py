from pathlib import Path
import os
import re
import xml.etree.ElementTree as ET


DATASET_ROOT = Path(
    os.environ.get(
        "AUTOTAKEOFF_DATASET",
        r"D:\AUTOTAKEOFF\cubicasa5k\high_quality_architectural",
    )
)
svg_path = DATASET_ROOT / "10000" / "model.svg"

tree = ET.parse(svg_path)
root = tree.getroot()

# Count class names containing the whole word "Door", ignoring letter case.
door_class_counts = {}
door_elements = []

for element in root.iter():
    class_name = element.attrib.get("class", "")

    if re.search(r"\bdoor\b", class_name, re.IGNORECASE):
        door_class_counts[class_name] = door_class_counts.get(class_name, 0) + 1
        door_elements.append(element)

print("SVG:", svg_path)
print()
print('Unique SVG classes containing the word "Door":')
if door_class_counts:
    for class_name in sorted(door_class_counts, key=str.lower):
        print(f"  {class_name}: {door_class_counts[class_name]}")
else:
    print("  (none)")

print()
print('Elements whose class contains the word "Door":')
if door_elements:
    for element in door_elements:
        tag_name = element.tag.split("}")[-1]
        class_name = element.attrib.get("class", "")
        print(f"  tag={tag_name}, class={class_name}")
else:
    print("  (none)")
