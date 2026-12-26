"""Prepare manual SVG-to-PNG wall-landmark correspondence diagnostics.

Candidate points are derived from SVG wall polygon vertices. They are not
asserted to match any raster point. The only shown projection is the direct
per-plan viewBox-to-PNG canvas mapping; no image is warped and no ECC or feature
matching is used. The PNG is copied byte-for-byte.
"""

from collections import Counter
from pathlib import Path
import csv
import math
import os
import re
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
OUTPUT_DIR = Path(r"D:\AUTOTAKEOFF\project\wall_landmark_investigation")
PLAN_IDS = ["1478", "3971", "10008", "11141", "1", "6249", "8265", "12258", "13640", "20113"]
WALL_CLASSES = {"Wall", "Wall External"}
MAX_LANDMARKS_PER_PLAN = 24
MAGENTA = (255, 0, 255)
CYAN = (255, 255, 0)
WALL_FILL = (255, 210, 255)


def local_name(tag):
    return tag.rsplit("}", 1)[-1]


def parse_polygon(text):
    values = text.replace(",", " ").split()
    if len(values) < 6 or len(values) % 2:
        raise ValueError("wall polygon has malformed points")
    numbers = [float(value) for value in values]
    if not all(math.isfinite(value) for value in numbers):
        raise ValueError("wall polygon has non-finite coordinates")
    return list(zip(numbers[::2], numbers[1::2]))


def parse_viewbox(root):
    value = root.get("viewBox")
    if not value:
        raise ValueError("SVG has no viewBox")
    parts = [float(part) for part in value.replace(",", " ").split()]
    if len(parts) != 4 or not all(math.isfinite(part) for part in parts):
        raise ValueError(f"invalid SVG viewBox {value!r}")
    min_x, min_y, width, height = parts
    if width <= 0 or height <= 0:
        raise ValueError("viewBox width and height must be positive")
    return min_x, min_y, width, height


def point_on_segment(point, start, end, tolerance=1.5):
    """Test whether a vertex lies on another polygon edge, excluding endpoints."""
    px, py = point
    ax, ay = start
    bx, by = end
    dx, dy = bx - ax, by - ay
    length_squared = dx * dx + dy * dy
    if length_squared == 0:
        return False
    t = ((px - ax) * dx + (py - ay) * dy) / length_squared
    if t <= 1e-5 or t >= 1 - 1e-5:
        return False
    closest_x, closest_y = ax + t * dx, ay + t * dy
    return math.hypot(px - closest_x, py - closest_y) <= tolerance


def candidate_landmarks(polygons):
    """Rank unique polygon vertices for manual review; never assign PNG matches."""
    counts = Counter()
    for polygon in polygons:
        counts.update((round(x, 2), round(y, 2)) for x, y in polygon)
    points = list(counts)
    xs = [point[0] for point in points]
    ys = [point[1] for point in points]
    min_x, max_x, min_y, max_y = min(xs), max(xs), min(ys), max(ys)

    records = []
    for point, occurrence_count in counts.items():
        on_other_edge = any(
            point_on_segment(point, start, end)
            for polygon in polygons
            for start, end in zip(polygon, polygon[1:] + polygon[:1])
        )
        extreme_axes = sum((abs(point[0] - min_x) < 0.02, abs(point[0] - max_x) < 0.02,
                            abs(point[1] - min_y) < 0.02, abs(point[1] - max_y) < 0.02))
        descriptions = ["SVG wall polygon vertex"]
        if occurrence_count > 1:
            descriptions.append(f"shared vertex in {occurrence_count} polygon records")
        if on_other_edge:
            descriptions.append("vertex lies on another wall polygon edge")
        if extreme_axes:
            descriptions.append("outer wall-boundary extreme candidate")
        # Prefer repeated/intersection-like points, then outer extents, while
        # retaining deterministic geometric ordering as a tie breaker.
        score = (int(on_other_edge) * 4 + max(0, occurrence_count - 1) * 3 + extreme_axes * 2)
        records.append({
            "svg_x": point[0],
            "svg_y": point[1],
            "description": "; ".join(descriptions),
            "score": score,
        })
    records.sort(key=lambda item: (-item["score"], item["svg_y"], item["svg_x"]))
    return records[:MAX_LANDMARKS_PER_PLAN]


def project_point(point, viewbox, png_width, png_height):
    min_x, min_y, view_width, view_height = viewbox
    sx, sy = png_width / view_width, png_height / view_height
    return round((point[0] - min_x) * sx), round((point[1] - min_y) * sy)


def extract_geometry(root):
    parents = {child: parent for parent in root.iter() for child in parent}
    polygons = []
    warnings = []
    malformed = 0
    for element in root.iter():
        if element.get("class", "") not in WALL_CLASSES:
            continue
        cursor = element
        while cursor is not None:
            transform = cursor.get("transform")
            if transform and not re.fullmatch(r"\s*matrix\(\s*1[ ,]+0[ ,]+0[ ,]+1[ ,]+0[ ,]+0\s*\)\s*", transform):
                warnings.append(f"unsupported wall/ancestor transform: {transform}")
            if cursor.get("clip-path"):
                warnings.append(f"wall/ancestor clip-path not applied: {cursor.get('clip-path')}")
            cursor = parents.get(cursor)
        for child in element:
            if local_name(child.tag) == "polygon":
                try:
                    polygons.append(parse_polygon(child.get("points", "")))
                except ValueError:
                    malformed += 1
    if malformed:
        warnings.append(f"{malformed} malformed wall polygons skipped")
    if not polygons:
        raise ValueError("no usable direct Wall/Wall External polygons found")
    return polygons, warnings


def draw_polygons(canvas, polygons, line_color, fill_color=None, fill_alpha=0.0):
    if fill_color is not None and fill_alpha:
        layer = canvas.copy()
        for polygon in polygons:
            cv2.fillPoly(layer, [polygon], fill_color)
        canvas = cv2.addWeighted(layer, fill_alpha, canvas, 1 - fill_alpha, 0)
    for polygon in polygons:
        cv2.polylines(canvas, [polygon], True, line_color, 2, cv2.LINE_AA)
    return canvas


def draw_landmarks(canvas, candidate_records, viewbox, width, height):
    for index, record in enumerate(candidate_records, start=1):
        px, py = project_point((record["svg_x"], record["svg_y"]), viewbox, width, height)
        if not (0 <= px < width and 0 <= py < height):
            continue
        label = f"L{index:02d}"
        label_offsets = [(12, -10), (12, 18), (-42, -10), (-42, 18),
                         (22, -28), (-50, -28), (22, 38), (-50, 38)]
        offset_x, offset_y = label_offsets[(index - 1) % len(label_offsets)]
        offset_y += 42 * ((index - 1) // len(label_offsets))
        label_x, label_y = px + offset_x, py + offset_y
        cv2.line(canvas, (px, py), (label_x, label_y - 4), (0, 0, 0), 1, cv2.LINE_AA)
        cv2.circle(canvas, (px, py), 7, CYAN, -1, cv2.LINE_AA)
        cv2.circle(canvas, (px, py), 9, (0, 0, 0), 1, cv2.LINE_AA)
        cv2.putText(canvas, label, (label_x, label_y), cv2.FONT_HERSHEY_SIMPLEX,
                    0.48, (0, 0, 0), 3, cv2.LINE_AA)
        cv2.putText(canvas, label, (label_x, label_y), cv2.FONT_HERSHEY_SIMPLEX,
                    0.48, (255, 255, 255), 1, cv2.LINE_AA)
    return canvas


def process_plan(plan_id):
    folder = DATASET / plan_id
    png_path = folder / "F1_scaled.png"
    svg_path = folder / "model.svg"
    if not png_path.is_file() or not svg_path.is_file():
        missing = [path.name for path in (png_path, svg_path) if not path.is_file()]
        return {"plan_id": plan_id, "status": "FAILURE", "error": "missing " + ", ".join(missing)}, [], None
    try:
        png = cv2.imread(str(png_path), cv2.IMREAD_COLOR)
        if png is None:
            raise ValueError("could not read F1_scaled.png")
        height, width = png.shape[:2]
        root = ET.parse(svg_path).getroot()
        viewbox = parse_viewbox(root)
        polygons, warnings = extract_geometry(root)
        candidates = candidate_landmarks(polygons)
        mapped_polygons = [
            np.asarray([project_point(point, viewbox, width, height) for point in polygon], dtype=np.int32)
            for polygon in polygons
        ]
        min_x, min_y, view_width, view_height = viewbox
        sx, sy = width / view_width, height / view_height

        prefix = OUTPUT_DIR / plan_id
        shutil.copyfile(png_path, Path(f"{prefix}_original.png"))
        svg_only = draw_polygons(np.full_like(png, 255), mapped_polygons, MAGENTA, WALL_FILL, 0.45)
        landmark_map = draw_polygons(np.full_like(png, 255), mapped_polygons, MAGENTA)
        landmark_map = draw_landmarks(landmark_map, candidates, viewbox, width, height)
        overlay = draw_polygons(png.copy(), mapped_polygons, MAGENTA, WALL_FILL, 0.24)
        overlay = draw_landmarks(overlay, candidates, viewbox, width, height)

        outputs = {
            f"{prefix}_svg_walls.png": svg_only,
            f"{prefix}_landmarks.png": landmark_map,
            f"{prefix}_overlay.png": overlay,
        }
        for path, image in outputs.items():
            if not cv2.imwrite(str(path), image):
                raise OSError(f"could not save {path.name}")

        template_rows = []
        for index, landmark in enumerate(candidates, start=1):
            template_rows.append({
                "plan_id": plan_id,
                "landmark_id": f"L{index:02d}",
                "svg_x": f"{landmark['svg_x']:.2f}",
                "svg_y": f"{landmark['svg_y']:.2f}",
                "png_x": "",
                "png_y": "",
                "landmark_description": landmark["description"],
                "verified": "",
            })

        result = {
            "plan_id": plan_id,
            "status": "SUCCESS",
            "png_width": width,
            "png_height": height,
            "svg_viewbox": ",".join(f"{value:.6f}" for value in viewbox),
            "x_scale": f"{sx:.10f}",
            "y_scale": f"{sy:.10f}",
            "wall_polygon_count": len(polygons),
            "candidate_landmark_count": len(candidates),
            "warnings": "; ".join(sorted(set(warnings))) or "None",
            "original_png": f"{prefix}_original.png",
            "svg_wall_view": f"{prefix}_svg_walls.png",
            "landmark_view": f"{prefix}_landmarks.png",
            "direct_mapping_overlay": f"{prefix}_overlay.png",
        }
        return result, template_rows, overlay
    except (OSError, ValueError, ET.ParseError, cv2.error) as exc:
        return {"plan_id": plan_id, "status": "FAILURE", "error": f"{type(exc).__name__}: {exc}"}, [], None


def write_readme(results, path):
    lines = [
        "# Wall landmark investigation",
        "",
        "The IDs on the diagnostic images name candidate SVG polygon vertices only. They do not claim a correspondence to any PNG location. Enter raster coordinates only after manually identifying the same physical wall landmark, then set `verified` to `yes`.",
        "",
        "## Outputs",
        "",
        "Each successful plan has an unchanged original PNG copy, an independent wall rendering, a candidate-landmark view, and a direct viewBox-mapping overlay. The landmark view and overlay label candidate SVG vertices; the overlay places them using the direct per-plan scale solely as a visual aid.",
        "The SVG renderer is a small polygon extractor: it reads direct polygon children of exact `Wall` or `Wall External` class elements, maps their original polygon points using the viewBox formula, and draws them on a canvas with the PNG dimensions. It does not rasterize the full SVG, infer image points, or apply non-identity transforms/clip paths. Any such SVG annotation ancestry is flagged in the report.",
        "",
        "## Manual correspondence template",
        "",
        "Fill `png_x` and `png_y` with pixel coordinates measured in the original PNG. Use the same clearly defined physical landmark in both sources (for example, an outer wall corner or a distinctive T-intersection). Mark `verified=yes` only after checking both views. The projected SVG point shown by the direct overlay is not an independently verified PNG coordinate.",
        "",
        "## Fitting transformations",
        "",
        "Given verified pairs `(x_i, y_i)` in SVG coordinates and `(u_i, v_i)` in PNG pixels:",
        "",
        "- Translation only: estimate `u=x+t_x`, `v=y+t_y` from the mean coordinate differences. This assumes scale and orientation already match.",
        "- Independent scale plus translation: estimate `u=s_x*x+t_x`, `v=s_y*y+t_y` by least squares, fitting each axis separately. At least two distinct x and y coordinates are required; use more points to reduce noise.",
        "- Similarity: estimate `u=a*x-b*y+t_x`, `v=b*x+a*y+t_y`. This permits uniform scale, rotation, and translation while preserving angles. Two distinct pairs determine the parameters mathematically; use several spatially spread pairs in practice.",
        "- Affine: estimate `u=a*x+b*y+t_x`, `v=c*x+d*y+t_y`. At least three non-collinear pairs are needed to solve the six parameters. More well-spread points are preferable.",
        "",
        "For each model, calculate residuals on points not used for fitting: `e_i=sqrt((u_i-u_hat_i)^2+(v_i-v_hat_i)^2)`. Report validation mean, median, and maximum error in PNG pixels. Also inspect residual direction and whether errors cluster in one region.",
        "",
        "## Holdout validation",
        "",
        "Do not report fitting-point error as validation. Record a set of correspondences for fitting and a separate, spatially distributed set for validation. Fit candidate transformations using only the fit set; apply them unchanged to the holdout set. Compare validation residuals across transformation types. Repeat across plans because a mapping may vary by plan. Avoid selecting the model and reporting its score on the same holdout set if you will use that score to tune it; reserve another final holdout or use cross-validation.",
        "",
        "## Current evidence and limits",
        "",
        f"Candidate diagnostic images and points were generated for {sum(row.get('status') == 'SUCCESS' for row in results)} of {len(results)} plans. The candidate vertices are geometry-derived but their raster correspondences remain unverified until the template is completed.",
        "The direct overlay is shown only to help locate candidate features. It is not a fitted result or an alignment judgment. A new transformation experiment is justified only after enough clear, manually verified landmarks are recorded, including non-collinear fit points and separate holdout points.",
        "",
        "No ECC, feature matching, automatic image warp, segmentation mask, or training was used.",
    ]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    results = []
    template_rows = []
    overlays = []
    for plan_id in PLAN_IDS:
        result, plan_template, overlay = process_plan(plan_id)
        results.append(result)
        template_rows.extend(plan_template)
        if overlay is not None:
            overlays.append((plan_id, overlay))

    report_path = OUTPUT_DIR / "landmark_plan_report.csv"
    report_fields = [
        "plan_id", "status", "png_width", "png_height", "svg_viewbox", "x_scale", "y_scale",
        "wall_polygon_count", "candidate_landmark_count", "warnings", "error", "original_png",
        "svg_wall_view", "landmark_view", "direct_mapping_overlay",
    ]
    with report_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=report_fields)
        writer.writeheader()
        writer.writerows(results)

    template_path = OUTPUT_DIR / "manual_correspondences_template.csv"
    template_fields = ["plan_id", "landmark_id", "svg_x", "svg_y", "png_x", "png_y", "landmark_description", "verified"]
    with template_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=template_fields)
        writer.writeheader()
        writer.writerows(template_rows)

    readme_path = OUTPUT_DIR / "README.md"
    write_readme(results, readme_path)
    contact_path = OUTPUT_DIR / "all_plans_contact_sheet.png"
    if overlays:
        tiles = []
        for plan_id, image in overlays:
            h, w = image.shape[:2]
            scale = min(360 / w, 270 / h)
            thumb = cv2.resize(image, (round(w * scale), round(h * scale)))
            tile = np.full((300, 370, 3), 255, dtype=np.uint8)
            x, y = (370 - thumb.shape[1]) // 2, 26 + (274 - thumb.shape[0]) // 2
            tile[y:y + thumb.shape[0], x:x + thumb.shape[1]] = thumb
            cv2.putText(tile, f"Plan {plan_id}", (8, 19), cv2.FONT_HERSHEY_SIMPLEX,
                        0.55, (0, 0, 0), 1, cv2.LINE_AA)
            tiles.append(tile)
        sheet = cv2.vconcat([cv2.hconcat(tiles[i:i + 2]) for i in range(0, len(tiles), 2)])
        if not cv2.imwrite(str(contact_path), sheet):
            raise OSError(f"could not write {contact_path}")

    print("WALL LANDMARK INVESTIGATION")
    print("Candidate IDs mark SVG vertices only; no raster correspondence is inferred.")
    print("\nPlan | status | wall polygons | candidate landmarks | warning/error")
    for row in results:
        print(f"{row['plan_id']} | {row['status']} | {row.get('wall_polygon_count', '')} | {row.get('candidate_landmark_count', '')} | {row.get('warnings', row.get('error', ''))}")
    print(f"\nImages and reports: {OUTPUT_DIR}")
    print(f"Manual correspondence template: {template_path}")
    print(f"Plan report: {report_path}")
    print(f"Contact sheet: {contact_path if overlays else 'not generated'}")
    print(f"Instructions: {readme_path}")


if __name__ == "__main__":
    main()
