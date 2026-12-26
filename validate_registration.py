"""Validate the existing affine SVG-to-image registration on 10 plans.

This is a diagnostic only. It reads SVG/PNG inputs and writes overlays plus a
CSV summary under project/registration_validation. It does not create masks.
"""

from pathlib import Path
import csv
import math
import os
import xml.etree.ElementTree as ET

import cv2
import numpy as np


DATASET = Path(
    os.environ.get(
        "AUTOTAKEOFF_DATASET",
        r"D:\AUTOTAKEOFF\cubicasa5k\high_quality_architectural",
    )
)
OUTPUT_DIR = Path(r"D:\AUTOTAKEOFF\project\registration_validation")
PLAN_COUNT = 10
WALL_CLASSES = {"Wall", "Wall External"}
OVERLAY_COLOR = (0, 0, 255)
OVERLAY_ALPHA = 0.72


def local_name(tag):
    return tag.rsplit("}", 1)[-1]


def evenly_spaced_plans():
    """Choose plans at roughly equal positions in numeric-folder order."""
    folders = sorted(
        (path for path in DATASET.iterdir() if path.is_dir() and path.name.isdigit()),
        key=lambda path: int(path.name),
    )
    if len(folders) < PLAN_COUNT:
        raise RuntimeError(f"Need {PLAN_COUNT} numeric plan folders; found {len(folders)}.")
    indices = [round(i * (len(folders) - 1) / (PLAN_COUNT - 1)) for i in range(PLAN_COUNT)]
    return [folders[index] for index in indices]


def parse_points(points_text):
    values = points_text.replace(",", " ").split()
    if len(values) < 6 or len(values) % 2:
        raise ValueError("wall polygon has malformed points")
    numbers = [float(value) for value in values]
    if not all(math.isfinite(value) for value in numbers):
        raise ValueError("wall polygon has non-finite coordinates")
    return list(zip(numbers[0::2], numbers[1::2]))


def render_svg_walls(svg_path):
    root = ET.parse(svg_path).getroot()
    view_box = root.attrib.get("viewBox")
    if not view_box:
        raise ValueError("SVG has no viewBox")
    values = [float(value) for value in view_box.replace(",", " ").split()]
    if len(values) != 4:
        raise ValueError(f"Invalid viewBox: {view_box}")
    min_x, min_y, view_width, view_height = values
    width, height = round(view_width), round(view_height)
    if width <= 0 or height <= 0:
        raise ValueError("SVG viewBox has non-positive dimensions")

    fill = np.zeros((height, width), dtype=np.uint8)
    outline = np.zeros_like(fill)
    polygon_count = 0
    for element in root.iter():
        if element.attrib.get("class", "") not in WALL_CLASSES:
            continue
        # Match the existing approach: wall geometry is a direct polygon child.
        for child in element:
            if local_name(child.tag) != "polygon":
                continue
            points = parse_points(child.attrib.get("points", ""))
            canvas_points = np.asarray(
                [[round(x - min_x), round(y - min_y)] for x, y in points],
                dtype=np.int32,
            )
            cv2.fillPoly(fill, [canvas_points], 255)
            cv2.polylines(outline, [canvas_points], True, 255, 2, cv2.LINE_AA)
            polygon_count += 1
    if polygon_count == 0:
        raise ValueError("No Wall or Wall External polygons found")
    return fill, outline, (min_x, min_y, view_width, view_height), polygon_count


def register_affine(template, target):
    """Use the same coarse-to-fine ECC affine method as the existing experiment."""
    height, width = template.shape
    warp = np.eye(2, 3, dtype=np.float32)
    criteria = (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 250, 1e-6)
    correlation = 0.0
    previous_scale = None
    for scale in (0.25, 0.5, 1.0):
        level_size = (max(1, round(width * scale)), max(1, round(height * scale)))
        template_level = cv2.resize(template, level_size)
        target_level = cv2.resize(target, level_size)
        if previous_scale is not None:
            ratio = scale / previous_scale
            warp[0, 2] *= ratio
            warp[1, 2] *= ratio
        correlation, warp = cv2.findTransformECC(
            template_level, target_level, warp, cv2.MOTION_AFFINE, criteria, None, 5
        )
        previous_scale = scale
    return float(correlation), warp


def svg_to_image_matrix(warp, view_box, image_size):
    min_x, min_y, view_width, view_height = view_box
    image_width, image_height = image_size
    base = np.array(
        [
            [image_width / view_width, 0, -min_x * image_width / view_width],
            [0, image_height / view_height, -min_y * image_height / view_height],
            [0, 0, 1],
        ],
        dtype=np.float64,
    )
    correction = np.vstack((warp.astype(np.float64), [0, 0, 1]))
    return (correction @ base)[:2, :]


def make_overlay(background, resized_outline, warp):
    height, width = background.shape[:2]
    # Preserve the existing registration experiment's warp application.
    transformed = cv2.warpAffine(
        resized_outline, warp, (width, height), flags=cv2.INTER_NEAREST,
        borderMode=cv2.BORDER_CONSTANT, borderValue=0,
    )
    mask = transformed > 0
    overlay = background.copy()
    color = np.zeros_like(background)
    color[mask] = OVERLAY_COLOR
    overlay[mask] = cv2.addWeighted(
        background[mask], 1.0 - OVERLAY_ALPHA, color[mask], OVERLAY_ALPHA, 0
    )
    return overlay


def process_plan(folder):
    result = {"folder_id": folder.name, "status": "FAILURE", "warnings_errors": ""}
    svg_path = folder / "model.svg"
    image_path = folder / "F1_scaled.png"
    try:
        for required in (svg_path, image_path):
            if not required.is_file():
                raise FileNotFoundError(f"Missing {required.name}")
        wall_fill, wall_outline, view_box, polygon_count = render_svg_walls(svg_path)
        background = cv2.imread(str(image_path), cv2.IMREAD_COLOR)
        if background is None:
            raise ValueError("OpenCV could not read F1_scaled.png")
        height, width = background.shape[:2]
        size = (width, height)
        fill_at_size = cv2.resize(wall_fill, size, interpolation=cv2.INTER_NEAREST)
        outline_at_size = cv2.resize(wall_outline, size, interpolation=cv2.INTER_NEAREST)

        target_gray = cv2.cvtColor(background, cv2.COLOR_BGR2GRAY)
        _, target_walls = cv2.threshold(target_gray, 190, 255, cv2.THRESH_BINARY_INV)
        template_soft = cv2.GaussianBlur(fill_at_size, (5, 5), 0).astype(np.float32) / 255.0
        target_soft = cv2.GaussianBlur(target_walls, (5, 5), 0).astype(np.float32) / 255.0
        correlation, warp = register_affine(template_soft, target_soft)
        matrix = svg_to_image_matrix(warp, view_box, size)
        determinant = float(np.linalg.det(warp[:, :2]))

        overlay = make_overlay(background, outline_at_size, warp)
        overlay_path = OUTPUT_DIR / f"{folder.name}_overlay.png"
        if not cv2.imwrite(str(overlay_path), overlay):
            raise OSError(f"Could not write {overlay_path}")

        # ECC correlation is the method's score. Matrix sanity checks catch
        # obvious failures, but they do not prove that the overlay is aligned.
        reasons = []
        if not np.isfinite(warp).all() or not np.isfinite(matrix).all():
            reasons.append("non-finite transform values")
        if correlation < 0.30:
            reasons.append("ECC correlation below 0.30")
        if not 0.5 <= determinant <= 2.0:
            reasons.append(f"affine area scale {determinant:.3f} outside 0.5-2.0")
        if polygon_count < 3:
            reasons.append(f"only {polygon_count} wall polygons rendered")
        result.update(
            status="FAILURE" if reasons else "PASS (visual review still required)",
            ecc_score=f"{correlation:.6f}",
            matrix="; ".join("[" + ", ".join(f"{value:.6f}" for value in row) + "]" for row in matrix),
            determinant=f"{determinant:.6f}",
            wall_polygons=polygon_count,
            overlay=str(overlay_path),
            warnings_errors="; ".join(reasons) if reasons else "No numeric warning; inspect overlay visually",
            _overlay=overlay,
        )
    except (OSError, ValueError, ET.ParseError, cv2.error) as exc:
        result["warnings_errors"] = f"{type(exc).__name__}: {exc}"
    return result


def save_contact_sheet(results):
    """Save a labeled thumbnail sheet to make visual review quicker."""
    tiles = []
    for result in results:
        image = result.get("_overlay")
        if image is None:
            continue
        height, width = image.shape[:2]
        scale = min(350 / width, 250 / height)
        image = cv2.resize(image, (round(width * scale), round(height * scale)))
        tile = cv2.copyMakeBorder(
            image, 24, 274 - image.shape[0], 0, 350 - image.shape[1],
            cv2.BORDER_CONSTANT, value=(255, 255, 255),
        )
        cv2.putText(tile, result["folder_id"], (8, 17), cv2.FONT_HERSHEY_SIMPLEX,
                    0.55, (0, 0, 0), 1, cv2.LINE_AA)
        tiles.append(tile)
    if not tiles:
        return None
    rows = [cv2.hconcat(tiles[index:index + 2]) for index in range(0, len(tiles), 2)]
    sheet = cv2.vconcat(rows)
    path = OUTPUT_DIR / "contact_sheet.png"
    if not cv2.imwrite(str(path), sheet):
        raise OSError(f"Could not write {path}")
    return path


def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    results = [process_plan(folder) for folder in evenly_spaced_plans()]
    contact_sheet = save_contact_sheet(results)

    fields = ["folder_id", "status", "ecc_score", "determinant", "matrix", "wall_polygons", "overlay", "warnings_errors"]
    csv_path = OUTPUT_DIR / "summary.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for result in results:
            writer.writerow({field: result.get(field, "") for field in fields})

    print("AFFINE REGISTRATION VALIDATION")
    print(f"Selected 10 plans from numeric-folder IDs spanning {results[0]['folder_id']} to {results[-1]['folder_id']}.")
    print("Success requires finite transform values, ECC >= 0.30, and affine area scale 0.5-2.0.")
    print("A numeric pass is provisional; inspect each saved overlay before using alignment for labels.")
    print("\nFolder | Status | ECC score | Determinant | SVG-to-image matrix | Warnings/errors")
    for result in results:
        print(
            f"{result['folder_id']} | {result['status']} | {result.get('ecc_score', '')} | "
            f"{result.get('determinant', '')} | {result.get('matrix', '')} | {result['warnings_errors']}"
        )

    print(f"\nSummary CSV: {csv_path}")
    print(f"Overlays: {OUTPUT_DIR}")
    if contact_sheet:
        print(f"Visual review contact sheet: {contact_sheet}")
    print(f"Numeric passes: {sum(result['status'].startswith('PASS') for result in results)} / {len(results)}")
    print("The ECC score measures similarity between thresholded images; it is not a geometric ground-truth accuracy score.")


if __name__ == "__main__":
    main()
