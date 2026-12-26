"""Estimate how direct SVG floor-plan coordinates map into a PNG image."""

from pathlib import Path
import os
import xml.etree.ElementTree as ET

from PIL import Image


DATASET_ROOT = Path(
    os.environ.get(
        "AUTOTAKEOFF_DATASET",
        r"D:\AUTOTAKEOFF\cubicasa5k\high_quality_architectural",
    )
)
SVG_PATH = DATASET_ROOT / "41" / "model.svg"
IMAGE_PATH = DATASET_ROOT / "41" / "F1_scaled.png"

# Pixels with average RGB brightness below this value count as drawing pixels.
# White paper is near 255; the threshold includes dark lines and antialiased edges.
DARK_PIXEL_THRESHOLD = 200


def local_name(tag):
    """Return an XML tag without its optional namespace."""
    return tag.rsplit("}", 1)[-1]


def read_polygon_points(points_text):
    """Convert an SVG polygon points string into numeric (x, y) pairs."""
    values = points_text.replace(",", " ").split()
    numbers = [float(value) for value in values]
    return list(zip(numbers[0::2], numbers[1::2]))


def get_svg_floor_plan_bounds(svg_path):
    """Find bounds from polygons directly inside wall and space elements."""
    root = ET.parse(svg_path).getroot()
    all_x = []
    all_y = []

    for element in root.iter():
        class_name = element.attrib.get("class", "")
        is_main_geometry = (
            class_name in ("Wall", "Wall External")
            or class_name.startswith("Space ")
        )
        if not is_main_geometry:
            continue

        # Use the annotation's immediate polygon children. Descendant polygons
        # can belong to dimension markers and use their own local coordinates.
        for child in element:
            if local_name(child.tag) == "polygon":
                points = read_polygon_points(child.attrib.get("points", ""))
                all_x.extend(x for x, _ in points)
                all_y.extend(y for _, y in points)

    if not all_x or not all_y:
        raise ValueError("No usable wall or space polygon coordinates were found.")

    return min(all_x), max(all_x), min(all_y), max(all_y)


def get_dark_pixel_bounds(image_path):
    """Return the bounds of pixels whose average brightness is below threshold."""
    with Image.open(image_path) as image_file:
        rgb_image = image_file.convert("RGB")
        width, height = rgb_image.size
        pixels = rgb_image.load()

        min_x = width
        max_x = -1
        min_y = height
        max_y = -1

        for y in range(height):
            for x in range(width):
                red, green, blue = pixels[x, y]
                brightness = (red + green + blue) / 3
                if brightness < DARK_PIXEL_THRESHOLD:
                    min_x = min(min_x, x)
                    max_x = max(max_x, x)
                    min_y = min(min_y, y)
                    max_y = max(max_y, y)

    if max_x < 0:
        raise ValueError("No pixels were darker than the configured threshold.")

    return width, height, min_x, max_x, min_y, max_y


def main():
    """Print SVG bounds, PNG drawing bounds, and the estimated mapping."""
    svg_min_x, svg_max_x, svg_min_y, svg_max_y = get_svg_floor_plan_bounds(SVG_PATH)
    image_width, image_height, png_min_x, png_max_x, png_min_y, png_max_y = (
        get_dark_pixel_bounds(IMAGE_PATH)
    )

    svg_width = svg_max_x - svg_min_x
    svg_height = svg_max_y - svg_min_y
    png_width = png_max_x - png_min_x
    png_height = png_max_y - png_min_y
    if svg_width == 0 or svg_height == 0:
        raise ValueError("The SVG floor-plan bounds have zero width or height.")

    x_scale = png_width / svg_width
    y_scale = png_height / svg_height
    x_offset = png_min_x - svg_min_x * x_scale
    y_offset = png_min_y - svg_min_y * y_scale

    scale_difference_percent = (
        abs(x_scale - y_scale) / ((x_scale + y_scale) / 2) * 100
        if x_scale + y_scale
        else 0
    )
    is_uniform = scale_difference_percent <= 1.0

    print("SVG / IMAGE COORDINATE MAPPING DIAGNOSTIC")
    print(f"SVG: {SVG_PATH}")
    print(f"Image: {IMAGE_PATH}")
    print()
    print("SVG floor-plan bounds (Wall, Wall External, Space ... polygons):")
    print(f"  min_x: {svg_min_x:.2f}")
    print(f"  max_x: {svg_max_x:.2f}")
    print(f"  min_y: {svg_min_y:.2f}")
    print(f"  max_y: {svg_max_y:.2f}")
    print(f"  width: {svg_width:.2f}")
    print(f"  height: {svg_height:.2f}")
    print()
    print("PNG image:")
    print(f"  dimensions: {image_width} x {image_height} pixels")
    print(
        "  Drawing pixel threshold: average RGB brightness < "
        f"{DARK_PIXEL_THRESHOLD} (0=black, 255=white); lighter pixels are ignored."
    )
    print("  PNG drawing bounds (pixel coordinates):")
    print(f"    min_x: {png_min_x}")
    print(f"    max_x: {png_max_x}")
    print(f"    min_y: {png_min_y}")
    print(f"    max_y: {png_max_y}")
    print(f"    x span (max_x - min_x): {png_width} pixels")
    print(f"    y span (max_y - min_y): {png_height} pixels")
    print()
    print("Estimated independent scales and offsets:")
    print(f"  x_scale: {x_scale:.8f}")
    print(f"  y_scale: {y_scale:.8f}")
    print(f"  x_offset: {x_offset:.4f}")
    print(f"  y_offset: {y_offset:.4f}")
    print("Mapping:")
    print(f"  image_x = svg_x * {x_scale:.8f} + {x_offset:.4f}")
    print(f"  image_y = svg_y * {y_scale:.8f} + {y_offset:.4f}")
    print()
    print(
        "Scale comparison: "
        f"{'approximately uniform' if is_uniform else 'X and Y scales differ significantly'}"
    )
    print(f"  Relative X/Y scale difference: {scale_difference_percent:.3f}%")
    print("  Uniformity threshold: at most 1.000% relative difference")


if __name__ == "__main__":
    main()
