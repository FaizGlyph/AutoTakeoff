"""Experimentally align SVG wall polygons with a floor-plan PNG using OpenCV."""

from pathlib import Path
import os
import xml.etree.ElementTree as ET

import cv2
import numpy as np


DATASET_ROOT = Path(
    os.environ.get(
        "AUTOTAKEOFF_DATASET",
        r"D:\AUTOTAKEOFF\cubicasa5k\high_quality_architectural",
    )
)
SVG_PATH = DATASET_ROOT / "41" / "model.svg"
IMAGE_PATH = DATASET_ROOT / "41" / "F1_scaled.png"
OUTPUT_PATH = Path(r"D:\AUTOTAKEOFF\project\registered_overlay.png")

WALL_CLASSES = {"Wall", "Wall External"}
OVERLAY_COLOR = (0, 0, 255)  # Red in OpenCV's BGR channel order.
OVERLAY_ALPHA = 0.75


def local_name(tag):
    """Return an XML element's tag without its namespace."""
    return tag.rsplit("}", 1)[-1]


def read_polygon_points(points_text):
    """Parse an SVG polygon points attribute into numeric coordinate pairs."""
    values = points_text.replace(",", " ").split()
    numbers = [float(value) for value in values]
    return list(zip(numbers[0::2], numbers[1::2]))


def render_svg_walls(svg_path):
    """Render only Wall and Wall External polygons in SVG viewBox coordinates."""
    root = ET.parse(svg_path).getroot()
    view_box = root.attrib.get("viewBox")
    if not view_box:
        raise ValueError("The SVG has no viewBox, so its coordinate canvas is unknown.")

    view_values = [float(value) for value in view_box.replace(",", " ").split()]
    if len(view_values) != 4:
        raise ValueError(f"Unexpected SVG viewBox value: {view_box}")
    view_min_x, view_min_y, view_width, view_height = view_values
    canvas_width = round(view_width)
    canvas_height = round(view_height)
    if canvas_width <= 0 or canvas_height <= 0:
        raise ValueError("The SVG viewBox has an invalid width or height.")

    wall_fill = np.zeros((canvas_height, canvas_width), dtype=np.uint8)
    wall_outline = np.zeros_like(wall_fill)
    polygon_count = 0

    for element in root.iter():
        if element.attrib.get("class", "") not in WALL_CLASSES:
            continue

        # Read direct polygon children so nested symbols and dimension markers
        # are not mistaken for wall geometry.
        for child in element:
            if local_name(child.tag) != "polygon":
                continue

            points = read_polygon_points(child.attrib.get("points", ""))
            if len(points) < 3:
                continue

            canvas_points = np.array(
                [
                    [
                        round(x - view_min_x),
                        round(y - view_min_y),
                    ]
                    for x, y in points
                ],
                dtype=np.int32,
            )
            cv2.fillPoly(wall_fill, [canvas_points], 255)
            cv2.polylines(
                wall_outline,
                [canvas_points],
                isClosed=True,
                color=255,
                thickness=2,
                lineType=cv2.LINE_AA,
            )
            polygon_count += 1

    if polygon_count == 0:
        raise ValueError("No Wall or Wall External polygons were found.")

    return wall_fill, wall_outline, (view_min_x, view_min_y, view_width, view_height), polygon_count


def prepare_registration_images(svg_walls, png_path):
    """Resize the SVG canvas to the PNG size and prepare grayscale inputs."""
    background = cv2.imread(str(png_path), cv2.IMREAD_COLOR)
    if background is None:
        raise FileNotFoundError(f"Could not read floor-plan image: {png_path}")

    image_height, image_width = background.shape[:2]
    svg_walls_at_image_size = cv2.resize(
        svg_walls,
        (image_width, image_height),
        interpolation=cv2.INTER_NEAREST,
    )

    # OpenCV's ECC registration works with same-sized grayscale float images.
    target_gray = cv2.cvtColor(background, cv2.COLOR_BGR2GRAY)
    _, target_walls = cv2.threshold(target_gray, 190, 255, cv2.THRESH_BINARY_INV)

    template_soft = cv2.GaussianBlur(svg_walls_at_image_size, (5, 5), 0)
    target_soft = cv2.GaussianBlur(target_walls, (5, 5), 0)
    template_float = template_soft.astype(np.float32) / 255.0
    target_float = target_soft.astype(np.float32) / 255.0

    return background, svg_walls_at_image_size, template_float, target_float


def register_affine(template, target):
    """Estimate an affine transform, refining it from coarse to full resolution."""
    height, width = template.shape
    warp_matrix = np.eye(2, 3, dtype=np.float32)
    criteria = (
        cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT,
        250,
        1e-6,
    )

    # Coarse-to-fine refinement allows ECC to handle moderate initial offsets.
    correlation = 0.0
    previous_scale = None
    for scale in (0.25, 0.5, 1.0):
        level_width = max(1, round(width * scale))
        level_height = max(1, round(height * scale))
        template_level = cv2.resize(template, (level_width, level_height))
        target_level = cv2.resize(target, (level_width, level_height))

        if previous_scale is not None:
            translation_scale = scale / previous_scale
            warp_matrix[0, 2] *= translation_scale
            warp_matrix[1, 2] *= translation_scale

        correlation, warp_matrix = cv2.findTransformECC(
            template_level,
            target_level,
            warp_matrix,
            cv2.MOTION_AFFINE,
            criteria,
            None,
            5,
        )

        previous_scale = scale

    return correlation, warp_matrix


def compose_svg_to_image_matrix(warp_matrix, view_box, image_size):
    """Combine the viewBox-to-canvas resize with ECC's affine correction."""
    view_min_x, view_min_y, view_width, view_height = view_box
    image_width, image_height = image_size
    base = np.array(
        [
            [image_width / view_width, 0, -view_min_x * image_width / view_width],
            [0, image_height / view_height, -view_min_y * image_height / view_height],
            [0, 0, 1],
        ],
        dtype=np.float64,
    )
    correction = np.vstack((warp_matrix.astype(np.float64), [0, 0, 1]))
    return (correction @ base)[:2, :]


def main():
    """Run one affine registration experiment and save its visual overlay."""
    wall_fill, wall_outline, view_box, polygon_count = render_svg_walls(SVG_PATH)
    background, resized_fill, template, target = prepare_registration_images(
        wall_fill, IMAGE_PATH
    )
    height, width = background.shape[:2]

    try:
        correlation, warp_matrix = register_affine(template, target)
    except cv2.error as error:
        raise RuntimeError(f"OpenCV affine registration failed: {error}") from error

    transformed_outline = cv2.warpAffine(
        cv2.resize(wall_outline, (width, height), interpolation=cv2.INTER_NEAREST),
        warp_matrix,
        (width, height),
        flags=cv2.INTER_NEAREST,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=0,
    )
    overlay = background.copy()
    color_layer = np.zeros_like(background)
    color_layer[transformed_outline > 0] = OVERLAY_COLOR
    outline_pixels = transformed_outline > 0
    overlay[outline_pixels] = cv2.addWeighted(
        background[outline_pixels],
        1.0 - OVERLAY_ALPHA,
        color_layer[outline_pixels],
        OVERLAY_ALPHA,
        0,
    )

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    if not cv2.imwrite(str(OUTPUT_PATH), overlay):
        raise OSError(f"Could not save overlay image: {OUTPUT_PATH}")

    svg_to_image_matrix = compose_svg_to_image_matrix(
        warp_matrix, view_box, (width, height)
    )
    determinant = float(np.linalg.det(warp_matrix[:, :2]))
    reliability_reasons = []
    if correlation < 0.30:
        reliability_reasons.append("ECC correlation is below 0.30")
    if not np.isfinite(warp_matrix).all():
        reliability_reasons.append("the estimated matrix contains non-finite values")
    if not 0.5 <= determinant <= 2.0:
        reliability_reasons.append("the affine area scale is outside the 0.5 to 2.0 range")

    print("SVG WALL TO FLOOR-PLAN IMAGE REGISTRATION")
    print(f"SVG wall polygons rendered: {polygon_count}")
    print(f"Method used: OpenCV findTransformECC with affine motion (coarse-to-fine)")
    print(f"ECC correlation score: {correlation:.6f}")
    print("SVG-coordinate to image-pixel transformation matrix:")
    for row in svg_to_image_matrix:
        print(f"  [{row[0]:.8f}, {row[1]:.8f}, {row[2]:.4f}]")
    print("Registration correction matrix (on the resized SVG canvas):")
    for row in warp_matrix:
        print(f"  [{row[0]:.8f}, {row[1]:.8f}, {row[2]:.4f}]")
    if reliability_reasons:
        print("Registration reliability: UNRELIABLE")
        for reason in reliability_reasons:
            print(f"  Reason: {reason}")
    else:
        print("Registration reliability: usable as a visual experiment; inspect the overlay.")
    print(f"Output path: {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
