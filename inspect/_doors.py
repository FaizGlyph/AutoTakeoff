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


def local_tag(element):
    """Remove the optional XML namespace from a tag name."""
    return element.tag.split("}")[-1]


def show_element(element):
    """Print an element's tag, id, and class."""
    print(
        f"tag={local_tag(element)}, "
        f"id={element.attrib.get('id', '(none)')}, "
        f"class={element.attrib.get('class', '(none)')}"
    )


doors_element = None
for element in root.iter():
    if element.attrib.get("class", "") == "Doors":
        doors_element = element
        break

print("SVG:", svg_path)
print()

if doors_element is None:
    print('No element with class "Doors" was found.')
else:
    print('Element with class "Doors":')
    show_element(doors_element)

    print("Immediate children:")
    if list(doors_element):
        for child in doors_element:
            show_element(child)
    else:
        print("  (none)")

    print("All child/sub-elements:")
    sub_elements = list(doors_element.iter())[1:]
    if sub_elements:
        for child in sub_elements:
            show_element(child)
    else:
        print("  (none)")

swing_door_count = sum(
    1 for element in root.iter()
    if element.attrib.get("class", "") == "Door Swing Beside"
)
print()
print("Door Swing Beside elements in SVG:", swing_door_count)

if doors_element is not None:
    if local_tag(doors_element) == "g" and list(doors_element):
        print('Interpretation: "Doors" appears to be a container/group.')
    else:
        print('Interpretation: "Doors" appears to be an individual SVG element; inspect its geometry to confirm whether it represents a physical door.')
