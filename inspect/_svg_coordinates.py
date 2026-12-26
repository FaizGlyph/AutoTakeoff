"""Report SVG canvas, transforms, and sample floor-plan coordinates."""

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
DEFAULT_SVG_PATH = DATASET_ROOT / "41" / "model.svg"
XLINK_NAMESPACE = "http://www.w3.org/1999/xlink"
MAIN_GROUP_CLASSES = {"Model", "Floor", "Floorplan"}


def local_name(tag):
    """Remove an XML namespace from a tag name for easier reading."""
    return tag.rsplit("}", 1)[-1]


def get_class(element):
    """Return the SVG element's class attribute, or an empty string."""
    return element.attrib.get("class", "")


def find_first_class(root, class_name):
    """Find the first element whose full class attribute matches class_name."""
    for element in root.iter():
        if get_class(element) == class_name:
            return element
    return None


def print_sample_geometry(root, class_name, first_polygon_only=False):
    """Print the first matching annotation and its coordinate geometry."""
    element = find_first_class(root, class_name)
    print(f"{class_name}:")
    if element is None:
        print("  Not found")
        return

    print(f"  Element: <{local_name(element.tag)}>")
    print(f"  id: {element.attrib.get('id', '(not specified)')}")
    print(f"  transform: {element.attrib.get('transform', '(not specified)')}")

    geometry_found = False
    for child in element.iter():
        if child is element:
            continue
        shape = local_name(child.tag)
        if shape == "polygon":
            print(f"  polygon points: {child.attrib.get('points', '(not specified)')}")
            geometry_found = True
            if first_polygon_only:
                break
        elif shape == "path":
            print(f"  path d: {child.attrib.get('d', '(not specified)')}")
            geometry_found = True
        elif shape in ("rect", "line", "polyline", "circle", "ellipse"):
            coordinates = {
                name: value
                for name, value in child.attrib.items()
                if name in ("x", "y", "x1", "y1", "x2", "y2", "width", "height",
                            "cx", "cy", "r", "rx", "ry", "points")
            }
            print(f"  <{shape}> coordinates: {coordinates}")
            geometry_found = True

    if not geometry_found:
        print("  No polygon/path/shape coordinates found")


def main():
    """Read an SVG and print its coordinate-related structure."""
    svg_path = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_SVG_PATH
    root = ET.parse(svg_path).getroot()

    print(f"SVG file: {svg_path}")
    print("\nROOT <svg> ATTRIBUTES")
    for name in ("width", "height", "viewBox", "preserveAspectRatio"):
        print(f"{name}: {root.attrib.get(name, '(not specified)')}")

    print("\nELEMENTS WITH A TRANSFORM ATTRIBUTE")
    transformed_elements = [element for element in root.iter() if "transform" in element.attrib]
    print(f"Count: {len(transformed_elements)}")
    for element in transformed_elements:
        print(
            f"tag=<{local_name(element.tag)}> | "
            f"id={element.attrib.get('id', '(not specified)')} | "
            f"class={get_class(element) or '(not specified)'} | "
            f"transform={element.attrib['transform']}"
        )

    print("\nMAIN FLOOR-PLAN / ANNOTATION GROUPS")
    group_count = 0
    for element in root.iter():
        if local_name(element.tag) != "g":
            continue
        class_tokens = set(get_class(element).split())
        if class_tokens.intersection(MAIN_GROUP_CLASSES):
            group_count += 1
            print(
                f"id={element.attrib.get('id', '(not specified)')} | "
                f"class={get_class(element) or '(not specified)'} | "
                f"transform={element.attrib.get('transform', '(not specified)')}"
            )
    if group_count == 0:
        print("No main groups found")

    print("\nSAMPLE ANNOTATION COORDINATES")
    print_sample_geometry(root, "Space Kitchen", first_polygon_only=True)
    print_sample_geometry(root, "Wall External", first_polygon_only=True)
    print_sample_geometry(root, "Window Regular")

    print("\nEMBEDDED <image> ELEMENTS")
    images = [element for element in root.iter() if local_name(element.tag) == "image"]
    if not images:
        print("None found")
    for image_number, image in enumerate(images, start=1):
        href = image.attrib.get("href") or image.attrib.get(f"{{{XLINK_NAMESPACE}}}href")
        print(f"Image {image_number}:")
        print(f"  href/xlink:href: {href or '(not specified)'}")
        for attribute in ("x", "y", "width", "height"):
            print(f"  {attribute}: {image.attrib.get(attribute, '(not specified)')}")


if __name__ == "__main__":
    main()
