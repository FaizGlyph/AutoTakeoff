"""Draw selected SVG outlines over the floor-plan PNG for visual checking."""

from pathlib import Path
import os
import xml.etree.ElementTree as ET

from PIL import Image, ImageDraw


DATASET_ROOT = Path(
    os.environ.get(
        "AUTOTAKEOFF_DATASET",
        r"D:\AUTOTAKEOFF\cubicasa5k\high_quality_architectural",
    )
)
SVG_PATH = DATASET_ROOT / "41" / "model.svg"
PNG_PATH = DATASET_ROOT / "41" / "F1_scaled.png"
OUTPUT_PATH = Path(r"D:\AUTOTAKEOFF\project\coordinate_overlay.png")

# Tentative SVG-to-PNG mapping supplied for this visual diagnostic.
X_SCALE = 1.06380291
X_OFFSET = -92.4120
Y_SCALE = 1.03329919
Y_OFFSET = -22.7408

OUTLINE_COLORS = {
    "Space Kitchen": (255, 0, 0),
    "Space LivingRoom": (0, 100, 255),
    "Wall External": (0, 180, 0),
    "Window Regular": (255, 0, 200),
}
OUTLINE_WIDTH = 3


def local_name(tag):
    """Return an XML tag without its namespace."""
    return tag.rsplit("}", 1)[-1]


def parse_polygon_points(points_text):
    """Read an SVG points attribute as a list of (x, y) coordinate pairs."""
    values = points_text.replace(",", " ").split()
    numbers = [float(value) for value in values]
    return list(zip(numbers[0::2], numbers[1::2]))


def map_points(points):
    """Apply the tentative independent X and Y mappings."""
    return [
        (round(x * X_SCALE + X_OFFSET), round(y * Y_SCALE + Y_OFFSET))
        for x, y in points
    ]


def main():
    """Draw only the requested annotation polygon outlines and save a PNG."""
    image = Image.open(PNG_PATH).convert("RGB")
    svg_root = ET.parse(SVG_PATH).getroot()
    draw = ImageDraw.Draw(image)

    polygon_counts = {class_name: 0 for class_name in OUTLINE_COLORS}
    for element in svg_root.iter():
        class_name = element.attrib.get("class", "")
        if class_name not in OUTLINE_COLORS:
            continue

        # Use polygons directly inside the selected annotation element, so
        # nested dimension markers are not mistakenly drawn as room geometry.
        for child in element:
            if local_name(child.tag) != "polygon":
                continue

            points = parse_polygon_points(child.attrib.get("points", ""))
            if len(points) < 2:
                continue

            mapped_points = map_points(points)
            draw.line(
                mapped_points + [mapped_points[0]],
                fill=OUTLINE_COLORS[class_name],
                width=OUTLINE_WIDTH,
                joint="curve",
            )
            polygon_counts[class_name] += 1

    image.save(OUTPUT_PATH)
    print(f"Output path: {OUTPUT_PATH}")
    for class_name, count in polygon_counts.items():
        print(f"{class_name} polygons drawn: {count}")


if __name__ == "__main__":
    main()
