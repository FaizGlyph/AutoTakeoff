"""Inspect SVG and PNG coordinate extents without ECC registration.

The PNG ink bounds are only a rough clue: they include all dark drawing marks,
not just walls. This diagnostic does not produce masks or modify source files.
"""

from pathlib import Path
import csv
import math
import os
import re
import xml.etree.ElementTree as ET

import cv2
import numpy as np


DATASET = Path(
    os.environ.get(
        "AUTOTAKEOFF_DATASET",
        r"D:\AUTOTAKEOFF\cubicasa5k\high_quality_architectural",
    )
)
OUTPUT_DIR = Path(r"D:\AUTOTAKEOFF\project\coordinate_mapping_investigation")
PLAN_IDS = ["1", "1478", "3971", "6249", "8265", "10008", "11141", "12258", "13640", "20113"]
WALL_CLASSES = {"Wall", "Wall External"}


def local_name(tag):
    return tag.rsplit("}", 1)[-1]


def parse_number(value):
    """Read a basic SVG length, allowing a trailing px unit."""
    if value is None:
        return None
    match = re.fullmatch(r"\s*([-+]?(?:\d*\.)?\d+(?:[eE][-+]?\d+)?)\s*(?:px)?\s*", value)
    return float(match.group(1)) if match else None


def parse_polygon(text):
    values = text.replace(",", " ").split()
    if len(values) < 6 or len(values) % 2:
        raise ValueError("malformed polygon points")
    numbers = [float(value) for value in values]
    if not all(math.isfinite(number) for number in numbers):
        raise ValueError("non-finite polygon coordinate")
    return list(zip(numbers[0::2], numbers[1::2]))


def bbox(points):
    xs = [point[0] for point in points]
    ys = [point[1] for point in points]
    return min(xs), min(ys), max(xs), max(ys)


def is_identity_transform(transform):
    """Recognize common identity matrix/translate/scale/rotate SVG transforms."""
    match = re.fullmatch(r"\s*matrix\(([^)]*)\)\s*", transform)
    if match:
        try:
            values = [float(value) for value in re.split(r"[ ,]+", match.group(1).strip())]
            return len(values) == 6 and all(
                abs(actual - expected) < 1e-12
                for actual, expected in zip(values, (1, 0, 0, 1, 0, 0))
            )
        except ValueError:
            return False
    match = re.fullmatch(r"\s*(translate|scale|rotate)\(([^)]*)\)\s*", transform)
    if not match:
        return False
    try:
        values = [float(value) for value in re.split(r"[ ,]+", match.group(2).strip())]
    except ValueError:
        return False
    operation = match.group(1)
    return (
        (operation == "translate" and all(abs(value) < 1e-12 for value in values))
        or (operation == "scale" and all(abs(value - 1) < 1e-12 for value in values))
        or (operation == "rotate" and values and abs(values[0]) < 1e-12)
    )


def pixel_ink_bbox(image_path):
    image = cv2.imread(str(image_path), cv2.IMREAD_GRAYSCALE)
    if image is None:
        raise ValueError("PNG could not be read")
    height, width = image.shape
    # A simple threshold is used only to describe the broad image-content bounds.
    ys, xs = np.where(image < 220)
    if len(xs) == 0:
        ink = None
    else:
        ink = (int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max()))
    return width, height, ink


def inspect_plan(plan_id):
    folder = DATASET / plan_id
    svg_path = folder / "model.svg"
    png_path = folder / "F1_scaled.png"
    result = {"folder_id": plan_id, "status": "OK", "warnings": []}
    if not svg_path.is_file():
        result["warnings"].append("model.svg missing")
    if not png_path.is_file():
        result["warnings"].append("F1_scaled.png missing")
    if result["warnings"]:
        result["status"] = "MISSING INPUT"
        return result

    try:
        tree = ET.parse(svg_path)
        root = tree.getroot()
        width = parse_number(root.get("width"))
        height = parse_number(root.get("height"))
        view_box_text = root.get("viewBox")
        if not view_box_text:
            raise ValueError("SVG viewBox missing")
        view_box = [float(value) for value in view_box_text.replace(",", " ").split()]
        if len(view_box) != 4:
            raise ValueError(f"invalid viewBox {view_box_text!r}")
        min_x, min_y, view_width, view_height = view_box
        if view_width <= 0 or view_height <= 0:
            raise ValueError("viewBox has non-positive size")

        parents = {child: parent for parent in root.iter() for child in parent}
        wall_points = []
        wall_polygon_count = 0
        wall_group_count = 0
        wall_transform_values = []
        wall_clip_values = []
        malformed_polygons = 0
        for element in root.iter():
            if element.get("class", "") not in WALL_CLASSES:
                continue
            wall_group_count += 1
            for child in element:
                if local_name(child.tag) != "polygon":
                    continue
                try:
                    wall_points.extend(parse_polygon(child.get("points", "")))
                    wall_polygon_count += 1
                except ValueError:
                    malformed_polygons += 1
            cursor = element
            while cursor is not None:
                if cursor.get("transform"):
                    wall_transform_values.append(cursor.get("transform"))
                if cursor.get("clip-path"):
                    wall_clip_values.append(cursor.get("clip-path"))
                cursor = parents.get(cursor)
        if not wall_points:
            raise ValueError("no usable Wall/Wall External polygons")

        wall_bbox = bbox(wall_points)
        png_width, png_height, ink_bbox = pixel_ink_bbox(png_path)
        sx = png_width / view_width
        sy = png_height / view_height
        view_box_to_png_bbox = (
            (wall_bbox[0] - min_x) * sx,
            (wall_bbox[1] - min_y) * sy,
            (wall_bbox[2] - min_x) * sx,
            (wall_bbox[3] - min_y) * sy,
        )
        contain_scale = min(sx, sy)
        contain_tx = (png_width - view_width * contain_scale) / 2 - min_x * contain_scale
        contain_ty = (png_height - view_height * contain_scale) / 2 - min_y * contain_scale
        contain_bbox = (
            wall_bbox[0] * contain_scale + contain_tx,
            wall_bbox[1] * contain_scale + contain_ty,
            wall_bbox[2] * contain_scale + contain_tx,
            wall_bbox[3] * contain_scale + contain_ty,
        )

        fitted = {}
        if ink_bbox:
            wall_w = wall_bbox[2] - wall_bbox[0]
            wall_h = wall_bbox[3] - wall_bbox[1]
            if wall_w and wall_h:
                fit_x = (ink_bbox[2] - ink_bbox[0]) / wall_w
                fit_y = (ink_bbox[3] - ink_bbox[1]) / wall_h
                fitted = {
                    "ink_fit_scale_x": fit_x,
                    "ink_fit_scale_y": fit_y,
                    "ink_fit_translate_x": ink_bbox[0] - wall_bbox[0] * fit_x,
                    "ink_fit_translate_y": ink_bbox[1] - wall_bbox[1] * fit_y,
                }

        all_transforms = [element.get("transform") for element in root.iter() if element.get("transform")]
        nonidentity_wall_transforms = [value for value in wall_transform_values if not is_identity_transform(value)]
        clip_paths = [element for element in root.iter() if local_name(element.tag) == "clipPath"]
        result.update(
            svg_width=width,
            svg_height=height,
            view_box=view_box_text,
            view_box_x=min_x,
            view_box_y=min_y,
            view_box_width=view_width,
            view_box_height=view_height,
            png_width=png_width,
            png_height=png_height,
            svg_aspect=(width / height if width and height else None),
            view_box_aspect=view_width / view_height,
            png_aspect=png_width / png_height,
            svg_wall_groups=wall_group_count,
            wall_polygon_count=wall_polygon_count,
            wall_min_x=wall_bbox[0],
            wall_min_y=wall_bbox[1],
            wall_max_x=wall_bbox[2],
            wall_max_y=wall_bbox[3],
            wall_width=wall_bbox[2] - wall_bbox[0],
            wall_height=wall_bbox[3] - wall_bbox[1],
            wall_fraction_view_width=(wall_bbox[2] - wall_bbox[0]) / view_width,
            wall_fraction_view_height=(wall_bbox[3] - wall_bbox[1]) / view_height,
            canvas_scale_x=sx,
            canvas_scale_y=sy,
            canvas_translate_x=-min_x * sx,
            canvas_translate_y=-min_y * sy,
            canvas_mapped_wall_bbox=";".join(f"{value:.3f}" for value in view_box_to_png_bbox),
            contain_scale=contain_scale,
            contain_translate_x=contain_tx,
            contain_translate_y=contain_ty,
            contain_mapped_wall_bbox=";".join(f"{value:.3f}" for value in contain_bbox),
            png_ink_bbox=(";".join(map(str, ink_bbox)) if ink_bbox else ""),
            svg_transform_count=len(all_transforms),
            wall_ancestor_transform_count=len(set(wall_transform_values)),
            wall_ancestor_transforms=" | ".join(sorted(set(wall_transform_values))),
            wall_ancestor_nonidentity_transform_count=len(set(nonidentity_wall_transforms)),
            clip_path_definition_count=len(clip_paths),
            wall_ancestor_clip_count=len(set(wall_clip_values)),
            malformed_wall_polygons=malformed_polygons,
            **fitted,
        )
        if malformed_polygons:
            result["warnings"].append(f"{malformed_polygons} malformed wall polygons skipped")
        if nonidentity_wall_transforms:
            result["warnings"].append("non-identity wall or ancestor transforms exist; raw wall coordinates are not fully transformed")
        if wall_clip_values or clip_paths:
            result["warnings"].append("clip-path metadata exists; visual clipping should be checked")
        result["warnings"] = "; ".join(result["warnings"]) or "None"
    except (OSError, ValueError, ET.ParseError, cv2.error) as exc:
        result["status"] = "ERROR"
        result["warnings"] = f"{type(exc).__name__}: {exc}"
    return result


def write_summary(results, path):
    successful = [row for row in results if row["status"] == "OK"]
    scale_x_values = [row["canvas_scale_x"] for row in successful]
    scale_y_values = [row["canvas_scale_y"] for row in successful]
    lines = [
        "SVG TO PNG COORDINATE MAPPING INVESTIGATION",
        "",
        "Measured facts",
        f"Plans requested: {len(results)}; plans inspected successfully: {len(successful)}.",
        "The SVG width/height, viewBox, wall polygon bounds, PNG dimensions, and broad PNG ink bounds are measured from files.",
        "The canvas mapping columns use viewBox-to-PNG independent scaling: x'=(x-viewBoxX)*PNGWidth/viewBoxWidth; y'=(y-viewBoxY)*PNGHeight/viewBoxHeight.",
        "The contain mapping uses one uniform scale and centers the complete SVG viewBox in the PNG.",
        "The ink-fit scales/translations match only the outer wall bounding box to the broad raster ink bounding box. They are exploratory estimates, not verified correspondences.",
        f"Measured canvas-scale range across successful plans: sx {min(scale_x_values):.4f} to {max(scale_x_values):.4f}; sy {min(scale_y_values):.4f} to {max(scale_y_values):.4f}.",
        "The sample includes plan 1478 and previously low-scoring ECC plans 3971, 10008, and 11141.",
        "",
        "Plan-by-plan comparison",
        "ID | SVG WxH | viewBox | PNG WxH | SVG ratio | PNG ratio | canvas sx,sy | wall bbox | PNG ink bbox | transforms/clips",
    ]
    for row in results:
        if row["status"] != "OK":
            lines.append(f"{row['folder_id']} | {row['status']} | {row.get('warnings', '')}")
            continue
        lines.append(
            f"{row['folder_id']} | {row['svg_width']}x{row['svg_height']} | {row['view_box']} | "
            f"{row['png_width']}x{row['png_height']} | {row['svg_aspect']:.5f} | {row['png_aspect']:.5f} | "
            f"{row['canvas_scale_x']:.5f},{row['canvas_scale_y']:.5f} | "
            f"{row['wall_min_x']:.2f},{row['wall_min_y']:.2f},{row['wall_max_x']:.2f},{row['wall_max_y']:.2f} | "
            f"{row.get('png_ink_bbox', '')} | transforms:{row['svg_transform_count']}/{row['wall_ancestor_transform_count']} "
            f"(nonidentity wall ancestors:{row['wall_ancestor_nonidentity_transform_count']}), "
            f"clip defs:{row['clip_path_definition_count']}, wall clips:{row['wall_ancestor_clip_count']}"
        )

    lines.extend([
        "",
        "Assessment",
        "FACT: a direct viewBox-to-PNG mapping is always calculable from each pair of canvas sizes, but its existence does not establish that the SVG drawing occupies the same crop or margins as the PNG.",
        "FACT: the calculated canvas scales vary by plan; this sample does not support one shared numeric SVG-unit-to-pixel scale for all plans. Per-plan canvas scaling remains a candidate, not a verified annotation-to-image mapping.",
        "FACT: the image ink bounds include text, dimensions, furniture, and other dark marks; they are not wall-only bounds.",
        "HYPOTHESIS: if wall bounds mapped by direct canvas scaling are consistently inset/outset relative to image ink bounds, per-plan crop, whitespace, or image composition may explain the mismatch. This needs visual or point-level confirmation.",
        "HYPOTHESIS: per-plan crop, whitespace, or image composition may account for some differences; actual landmark correspondences are needed to distinguish those effects from independent resizing.",
        "LIMIT: matching aspect ratios alone cannot prove alignment; even identical aspect ratios allow arbitrary translation, cropping, and content differences.",
        "No ECC was used. No masks were generated. Source SVGs and PNGs were read only.",
        "",
        "Warnings",
    ])
    warnings = [(row["folder_id"], row.get("warnings", "")) for row in results if row.get("warnings") not in (None, "", "None")]
    if warnings:
        lines.extend(f"{plan_id}: {warning}" for plan_id, warning in warnings)
    else:
        lines.append("None reported by the structural scan.")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    results = [inspect_plan(plan_id) for plan_id in PLAN_IDS]
    csv_path = OUTPUT_DIR / "coordinate_mapping_report.csv"
    fields = sorted({key for row in results for key in row if key != "warnings"}) + ["warnings"]
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(results)
    summary_path = OUTPUT_DIR / "summary.txt"
    write_summary(results, summary_path)

    print(f"CSV report: {csv_path}")
    print(f"Readable summary: {summary_path}")
    print("\nPlan | status | SVG size | PNG size | SVG ratio | PNG ratio | canvas sx,sy | wall bounds | ink bounds")
    for row in results:
        if row["status"] == "OK":
            print(
                f"{row['folder_id']} | OK | {row['svg_width']}x{row['svg_height']} | "
                f"{row['png_width']}x{row['png_height']} | {row['svg_aspect']:.4f} | {row['png_aspect']:.4f} | "
                f"{row['canvas_scale_x']:.4f},{row['canvas_scale_y']:.4f} | "
                f"{row['wall_min_x']:.1f},{row['wall_min_y']:.1f},{row['wall_max_x']:.1f},{row['wall_max_y']:.1f} | "
                f"{row.get('png_ink_bbox', '')}"
            )
        else:
            print(f"{row['folder_id']} | {row['status']} | {row.get('warnings', '')}")


if __name__ == "__main__":
    main()
