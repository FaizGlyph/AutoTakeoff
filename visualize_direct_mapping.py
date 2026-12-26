"""Visualize direct per-plan SVG viewBox-to-PNG canvas mapping.

This diagnostic draws direct Wall/Wall External polygon children from model.svg
using sx=PNG width/viewBox width and sy=PNG height/viewBox height. It performs
no ECC, feature matching, registration, cropping, or manual alignment. SVG
polygon coordinates are mapped as x'=(x-viewBox_x)*sx, y'=(y-viewBox_y)*sy.
The PNG itself is copied unchanged; the independently rendered annotation and
overlay canvases use the PNG's pixel dimensions. Thus only the annotation
coordinates receive the requested independent X/Y scales.

For the selected plans, the prior structural check found no non-identity wall
ancestor transforms. This simple renderer does not implement arbitrary SVG
transform or clip-path semantics; it records non-identity wall ancestor
transforms as warnings if encountered. It extracts direct polygon children
of exact class values "Wall" and "Wall External", avoiding nested geometry.
"""

from pathlib import Path
import csv
import math
import os
import shutil
import xml.etree.ElementTree as ET

import cv2
import numpy as np


DATASET = Path(
    os.environ.get(
        "AUTOTAKEOFF_DATASET",
        r"D:\AUTOTAKEOFF\cubicasa5k\high_quality_architectural",
    )
)
OUTPUT_DIR = Path(r"D:\AUTOTAKEOFF\project\direct_mapping_visuals")
PLAN_IDS = ["1", "1478", "3971", "6249", "8265", "10008", "11141", "12258", "13640", "20113"]
WALL_CLASSES = {"Wall", "Wall External"}
WALL_COLOR = (255, 0, 255)  # magenta in OpenCV BGR
FILL_COLOR = (255, 180, 255)
OVERLAY_ALPHA = 0.30


def local_name(tag):
    return tag.rsplit("}", 1)[-1]


def parse_points(points_text):
    values = points_text.replace(",", " ").split()
    if len(values) < 6 or len(values) % 2:
        raise ValueError("wall polygon has malformed points")
    numbers = [float(value) for value in values]
    if not all(math.isfinite(value) for value in numbers):
        raise ValueError("wall polygon has a non-finite coordinate")
    return list(zip(numbers[0::2], numbers[1::2]))


def parse_view_box(root):
    text = root.attrib.get("viewBox")
    if not text:
        raise ValueError("SVG has no viewBox")
    values = [float(value) for value in text.replace(",", " ").split()]
    if len(values) != 4 or not all(math.isfinite(value) for value in values):
        raise ValueError(f"invalid SVG viewBox: {text!r}")
    min_x, min_y, width, height = values
    if width <= 0 or height <= 0:
        raise ValueError("SVG viewBox width and height must be positive")
    return text, min_x, min_y, width, height


def is_nonidentity_transform(value):
    """Detect unsupported transform syntax conservatively; identity matrix is safe."""
    value = value.strip()
    if value == "matrix(1,0,0,1,0,0)" or value == "matrix(1 0 0 1 0 0)":
        return False
    # The prior investigation found identity transforms in this family; any
    # other transform syntax is reported rather than silently applied/ignored.
    return bool(value)


def extract_wall_polygons(root):
    parents = {child: parent for parent in root.iter() for child in parent}
    polygons = []
    warnings = []
    malformed = 0
    for element in root.iter():
        class_value = element.attrib.get("class", "")
        if class_value not in WALL_CLASSES:
            continue
        cursor = element
        while cursor is not None:
            transform = cursor.attrib.get("transform")
            if transform and is_nonidentity_transform(transform):
                warning = f"unsupported non-identity transform {transform!r} on wall or ancestor"
                if warning not in warnings:
                    warnings.append(warning)
            if cursor.attrib.get("clip-path"):
                warning = f"clip-path {cursor.attrib['clip-path']!r} on wall or ancestor is not applied"
                if warning not in warnings:
                    warnings.append(warning)
            cursor = parents.get(cursor)

        for child in element:
            if local_name(child.tag) != "polygon":
                continue
            try:
                polygons.append(parse_points(child.attrib.get("points", "")))
            except ValueError:
                malformed += 1
    if malformed:
        warnings.append(f"{malformed} malformed wall polygons skipped")
    if not polygons:
        raise ValueError("no usable direct Wall/Wall External polygons found")
    return polygons, warnings, malformed


def mapped_polygons(polygons, min_x, min_y, sx, sy, canvas_width, canvas_height):
    mapped = []
    out_of_canvas_vertices = 0
    for polygon in polygons:
        points = [
            [round((x - min_x) * sx), round((y - min_y) * sy)]
            for x, y in polygon
        ]
        out_of_canvas_vertices += sum(
            x < 0 or y < 0 or x >= canvas_width or y >= canvas_height
            for x, y in points
        )
        mapped.append(np.asarray(points, dtype=np.int32))
    return mapped, out_of_canvas_vertices


def draw_annotations(canvas, polygons, outline_color, fill_color=None, alpha=0.0):
    if fill_color is not None and alpha > 0:
        layer = canvas.copy()
        for polygon in polygons:
            cv2.fillPoly(layer, [polygon], fill_color)
        canvas = cv2.addWeighted(layer, alpha, canvas, 1.0 - alpha, 0)
    for polygon in polygons:
        cv2.polylines(canvas, [polygon], True, outline_color, 3, cv2.LINE_AA)
    return canvas


def make_contact_sheet(overlays):
    tiles = []
    tile_width, tile_height = 420, 320
    for plan_id, image in overlays:
        height, width = image.shape[:2]
        scale = min((tile_width - 12) / width, (tile_height - 32) / height)
        thumb = cv2.resize(image, (round(width * scale), round(height * scale)))
        tile = np.full((tile_height, tile_width, 3), 255, dtype=np.uint8)
        x = (tile_width - thumb.shape[1]) // 2
        y = 26 + (tile_height - 26 - thumb.shape[0]) // 2
        tile[y:y + thumb.shape[0], x:x + thumb.shape[1]] = thumb
        cv2.putText(tile, f"Plan {plan_id}", (10, 19), cv2.FONT_HERSHEY_SIMPLEX,
                    0.55, (0, 0, 0), 1, cv2.LINE_AA)
        tiles.append(tile)
    rows = [cv2.hconcat(tiles[index:index + 2]) for index in range(0, len(tiles), 2)]
    return cv2.vconcat(rows)


def process_plan(plan_id):
    folder = DATASET / plan_id
    png_path = folder / "F1_scaled.png"
    svg_path = folder / "model.svg"
    row = {
        "plan_id": plan_id,
        "png_width": "",
        "png_height": "",
        "svg_viewbox_width": "",
        "svg_viewbox_height": "",
        "x_scale_factor": "",
        "y_scale_factor": "",
        "overlay_generated_successfully": False,
        "mapped_vertices_outside_png_canvas": "",
        "warnings_or_errors": "",
    }
    try:
        if not png_path.is_file() or not svg_path.is_file():
            missing = [path.name for path in (png_path, svg_path) if not path.is_file()]
            raise FileNotFoundError("missing " + ", ".join(missing))
        png = cv2.imread(str(png_path), cv2.IMREAD_COLOR)
        if png is None:
            raise ValueError("PNG could not be read")
        png_height, png_width = png.shape[:2]
        root = ET.parse(svg_path).getroot()
        view_box, min_x, min_y, view_width, view_height = parse_view_box(root)
        sx = png_width / view_width
        sy = png_height / view_height
        polygons, warnings, malformed = extract_wall_polygons(root)
        mapped, outside_vertices = mapped_polygons(
            polygons, min_x, min_y, sx, sy, png_width, png_height
        )
        if outside_vertices:
            warnings.append(f"{outside_vertices} mapped wall vertices fall outside PNG pixel bounds and will be clipped at the canvas edge")

        # Copy the source image byte-for-byte; do not resize or re-encode it.
        shutil.copyfile(png_path, OUTPUT_DIR / f"{plan_id}_original.png")
        independent = np.full_like(png, 255)
        independent = draw_annotations(independent, mapped, WALL_COLOR, FILL_COLOR, 0.55)
        overlay = draw_annotations(png.copy(), mapped, WALL_COLOR, FILL_COLOR, OVERLAY_ALPHA)
        if not cv2.imwrite(str(OUTPUT_DIR / f"{plan_id}_svg_walls.png"), independent):
            raise OSError("could not save independent SVG wall rendering")
        if not cv2.imwrite(str(OUTPUT_DIR / f"{plan_id}_overlay.png"), overlay):
            raise OSError("could not save overlay")

        row.update(
            png_width=png_width,
            png_height=png_height,
            svg_viewbox_width=view_width,
            svg_viewbox_height=view_height,
            x_scale_factor=f"{sx:.10f}",
            y_scale_factor=f"{sy:.10f}",
            overlay_generated_successfully=True,
            mapped_vertices_outside_png_canvas=outside_vertices,
            warnings_or_errors="; ".join(warnings) if warnings else "None",
        )
        return row, overlay
    except (OSError, ValueError, ET.ParseError, cv2.error) as exc:
        row["warnings_or_errors"] = f"{type(exc).__name__}: {exc}"
        return row, None


def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    rows = []
    overlays = []
    for plan_id in PLAN_IDS:
        row, overlay = process_plan(plan_id)
        rows.append(row)
        if overlay is not None:
            overlays.append((plan_id, overlay))

    csv_path = OUTPUT_DIR / "direct_mapping_summary.csv"
    fields = [
        "plan_id", "png_width", "png_height", "svg_viewbox_width",
        "svg_viewbox_height", "x_scale_factor", "y_scale_factor",
        "overlay_generated_successfully", "mapped_vertices_outside_png_canvas",
        "warnings_or_errors",
    ]
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)

    contact_sheet_path = OUTPUT_DIR / "all_overlays_contact_sheet.png"
    if overlays:
        if not cv2.imwrite(str(contact_sheet_path), make_contact_sheet(overlays)):
            raise OSError(f"could not write contact sheet: {contact_sheet_path}")

    print("DIRECT VIEWBOX-TO-PNG MAPPING VISUALIZATION")
    print("Mapping used: x'=(x-viewBox_x)*PNG_width/viewBox_width; y'=(y-viewBox_y)*PNG_height/viewBox_height")
    print("Original PNGs are byte-for-byte copies; no ECC, feature matching, crop, or image resizing is used.")
    print("Any mapped points outside the PNG pixel bounds are reported and clipped by the fixed-size output canvas.")
    print("\nPlan | PNG size | SVG viewBox size | sx | sy | overlay generated | warnings/errors")
    for row in rows:
        print(
            f"{row['plan_id']} | {row['png_width']}x{row['png_height']} | "
            f"{row['svg_viewbox_width']}x{row['svg_viewbox_height']} | "
            f"{row['x_scale_factor']} | {row['y_scale_factor']} | "
            f"{row['overlay_generated_successfully']} | outside vertices={row.get('mapped_vertices_outside_png_canvas', '')} | {row['warnings_or_errors']}"
        )
    print(f"\nOutput directory: {OUTPUT_DIR}")
    print(f"Contact sheet: {contact_sheet_path if overlays else 'not generated (no successful overlays)'}")
    print(f"CSV: {csv_path}")
    print("Visuals are for manual inspection only; no alignment classification is made.")


if __name__ == "__main__":
    main()
