"""Inspect a CubiCasa5k floor-plan image and its SVG annotations.

This script only reads the image and annotation. It does not create masks or
change either input file.
"""

from pathlib import Path
import os
import struct
import xml.etree.ElementTree as ET


# These are the example files. Pass different paths on the command line to
# inspect another image and annotation pair.
DATASET_ROOT = Path(
    os.environ.get(
        "AUTOTAKEOFF_DATASET",
        r"D:\AUTOTAKEOFF\cubicasa5k\high_quality_architectural",
    )
)
DEFAULT_IMAGE_PATH = DATASET_ROOT / "41" / "F1_original.png"
DEFAULT_SCALED_IMAGE_PATH = DATASET_ROOT / "41" / "F1_scaled.png"
DEFAULT_SVG_PATH = DATASET_ROOT / "41" / "model.svg"


def get_png_information(image_path):
    """Read PNG dimensions and mode from its standard PNG header."""
    with image_path.open("rb") as image_file:
        header = image_file.read(29)

    png_signature = b"\x89PNG\r\n\x1a\n"
    if len(header) < 29 or header[:8] != png_signature or header[12:16] != b"IHDR":
        raise ValueError("The image does not have a valid PNG header.")

    width, height, bit_depth, color_type = struct.unpack(">IIBB", header[16:26])

    # PNG color type identifies the channels. Bit depth refines grayscale mode.
    if color_type == 0:
        mode = "1" if bit_depth == 1 else ("I;16" if bit_depth == 16 else "L")
    elif color_type == 2:
        mode = "RGB"
    elif color_type == 3:
        mode = "P"
    elif color_type == 4:
        mode = "LA"
    elif color_type == 6:
        mode = "RGBA"
    else:
        raise ValueError(f"Unsupported PNG color type: {color_type}")

    return width, height, mode


def parse_svg_number(value):
    """Convert an SVG length such as '1200px' to its numeric part."""
    if value is None:
        return None

    number = []
    for character in value.strip():
        if character.isdigit() or character in ".+-eE":
            number.append(character)
        else:
            break

    return float("".join(number)) if number else None


def main():
    """Read both PNGs and their SVG annotation, then print their dimensions."""
    import sys

    original_path = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_IMAGE_PATH
    scaled_path = Path(sys.argv[2]) if len(sys.argv) > 2 else DEFAULT_SCALED_IMAGE_PATH
    svg_path = Path(sys.argv[3]) if len(sys.argv) > 3 else DEFAULT_SVG_PATH

    original_width, original_height, original_mode = get_png_information(original_path)
    scaled_width, scaled_height, scaled_mode = get_png_information(scaled_path)

    svg_root = ET.parse(svg_path).getroot()
    svg_width = parse_svg_number(svg_root.attrib.get("width"))
    svg_height = parse_svg_number(svg_root.attrib.get("height"))
    view_box = svg_root.attrib.get("viewBox", "(not specified)")

    view_box_values = view_box.replace(",", " ").split()
    if len(view_box_values) == 4:
        view_box_width = float(view_box_values[2])
        view_box_height = float(view_box_values[3])
    else:
        view_box_width = svg_width
        view_box_height = svg_height

    print("F1_original.png")
    print(f"Path: {original_path}")
    print(f"Width: {original_width}")
    print(f"Height: {original_height}")
    print(f"Mode: {original_mode}")
    print(f"Aspect ratio: {original_width / original_height:.6f} (width / height)")
    print()

    print("F1_scaled.png")
    print(f"Path: {scaled_path}")
    print(f"Width: {scaled_width}")
    print(f"Height: {scaled_height}")
    print(f"Mode: {scaled_mode}")
    scaled_aspect_ratio = scaled_width / scaled_height
    print(f"Aspect ratio: {scaled_aspect_ratio:.6f} (width / height)")
    print()

    print("SVG ANNOTATION")
    print(f"Path: {svg_path}")
    print(f"Width: {svg_root.attrib.get('width', '(not specified)')}")
    print(f"Height: {svg_root.attrib.get('height', '(not specified)')}")
    print(f"ViewBox: {view_box}")
    if svg_width and svg_height:
        print(f"Aspect ratio: {svg_width / svg_height:.6f} (width / height)")
    else:
        print("Aspect ratio: unavailable (SVG width or height is missing)")

    same_dimensions = (
        svg_width is not None
        and svg_height is not None
        and scaled_width == svg_width
        and scaled_height == svg_height
    )
    svg_aspect_ratio = svg_width / svg_height if svg_width and svg_height else None
    same_aspect_ratio = (
        svg_aspect_ratio is not None and scaled_aspect_ratio == svg_aspect_ratio
    )
    print("F1_scaled.png compared with model.svg:")
    print(f"Dimensions exactly match: {'Yes' if same_dimensions else 'No'}")
    print(f"Aspect ratios exactly match: {'Yes' if same_aspect_ratio else 'No'}")
    if view_box_width and view_box_height:
        print(
            "SVG viewBox aspect ratio: "
            f"{view_box_width / view_box_height:.6f} (width / height)"
        )


if __name__ == "__main__":
    main()
