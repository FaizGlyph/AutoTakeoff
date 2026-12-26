# AutoTakeoff

AutoTakeoff is an experimental Python prototype for automated construction quantity extraction from 2D architectural floor plans. It currently focuses on reading CubiCasa5K SVG annotations, calculating room areas, estimating wall lengths, and counting doors and windows.

The repository is a research and diagnostic workspace, not a completed construction-cost or machine-learning application.

## Problem statement

Architectural floor plans contain the geometry needed for preliminary construction quantities, but extracting those quantities manually is repetitive and error-prone. AutoTakeoff explores how annotation geometry can be parsed and summarized before any segmentation or production estimation workflow is introduced.

## Objectives

- Inspect and validate CubiCasa5K SVG annotation structure.
- Extract room polygons and calculate room areas.
- Estimate wall quantities from annotation geometry.
- Count physical door and window annotation groups.
- Investigate SVG-to-PNG coordinate mapping.
- Preserve diagnostic evidence and manual landmark-review tools.

## Current implementation

### Implemented

- SVG parsing with Python's standard-library XML parser.
- Room area calculation using the Shoelace formula.
- Wall-length estimation using the longest dimension of each wall polygon's bounding box.
- Door and window counting from complete SVG class attributes.
- A 30-plan validation script with aggregate and per-plan output.
- Dataset inspection scripts for annotation classes, coordinates, and training-pair metadata.
- Experimental direct SVG viewBox-to-PNG coordinate mapping.
- Experimental OpenCV ECC affine registration.
- Diagnostic reports, overlays, and contact sheets.
- A local browser-based landmark picker for Plan 1478.

### Experimental

- SVG-to-PNG coordinate mapping is not resolved.
- OpenCV ECC registration is a visual experiment, not verified geometric alignment.
- Direct mapping diagnostics use a simple viewBox-to-canvas scale and do not implement arbitrary SVG transforms or clipping.
- Manual landmark templates are candidate SVG vertices; raster correspondences remain unverified unless explicitly recorded and checked.

### Not implemented

- No segmentation model has been trained.
- No completed ML inference pipeline exists.
- No integrated Streamlit application exists.
- No cost-estimation interface or bill-of-quantities generation exists.
- No production deployment exists.

## Technology stack

- Python
- Standard-library `xml.etree.ElementTree`, `csv`, `http.server`, and `pathlib`
- NumPy
- OpenCV
- Pillow

The project does not currently use a Python packaging configuration or an application framework.

## Dataset and attribution

The project uses the [CubiCasa5K dataset](https://github.com/CubiCasa/CubiCasa5k), a large floor-plan image and annotation dataset. The [original dataset is hosted on Zenodo](https://zenodo.org/records/2613548). CubiCasa5K is licensed under the [Creative Commons Attribution-NonCommercial 4.0 International licence (CC BY-NC 4.0)](https://creativecommons.org/licenses/by-nc/4.0/).

The dataset licence requires attribution and prohibits commercial use. The source-code licence for this repository has not been selected; the CubiCasa5K licence does **not** apply to AutoTakeoff's own source code.

The original CubiCasa5K dataset and archive are intentionally excluded from this repository:

- `cubicasa5k/`
- `cubicasa5k.zip`

Do not upload the dataset, original plan images, or SVG annotations in bulk. If dataset-derived material is published, preserve the required CC BY-NC 4.0 attribution and restrictions.

## Quantity methodology

### Room area

For each `Space ...` SVG element, the first direct polygon is parsed. Its area is calculated with the Shoelace formula and converted from SVG units to square metres using 100 SVG units per metre.

### Wall length

For each `Wall` or `Wall External` polygon, the script calculates the polygon's bounding-box width and height. It uses the longer dimension as an approximate wall length and converts it to metres using 100 SVG units per metre.

This is not a measured wall-centerline length and should not be treated as a construction-accurate quantity.

### Doors and windows

- Physical doors are counted from SVG group elements whose complete class begins with `Door `.
- The `Doors` container is excluded from the physical door count.
- Windows are counted from exact `Window Regular` group elements.

## Actual validation results

The current `validate_quantities_30.py` script was run against the first 30 numeric plan folders in `high_quality_architectural`.

- Plans processed successfully: **30/30**
- Rooms extracted: **400**
- Aggregate room area: **3,377.24 m²**
- Estimated wall length: **2,904.83 m**
- Physical doors counted: **335**
- Windows counted: **272**

These results describe annotation extraction only. They are not a trained-model evaluation or a construction-cost estimate.

## Project structure

```text
.
├── README.md
├── requirements.txt
├── .gitignore
├── validate_quantities_30.py
├── validate_registration.py
├── investigate_coordinate_mapping.py
├── investigate_wall_landmarks.py
├── visualize_direct_mapping.py
├── landmark_picker_1478.py
├── count_openings.py
├── explore_dataset.py
├── extract/
├── find/
├── inspect/
├── register/
├── test/
├── validate/
├── check/
├── coordinate_mapping_investigation/
└── wall_landmark_investigation/
```

The generated diagnostic PNG directories are excluded from Git:

- `direct_mapping_visuals/`
- `registration_validation/`
- `wall_landmark_investigation/*.png`

Useful text reports and landmark templates remain:

- `coordinate_mapping_investigation/`
- `wall_landmark_investigation/README.md`
- `wall_landmark_investigation/landmark_plan_report.csv`
- `wall_landmark_investigation/manual_correspondences_template.csv`

## Installation

The quantity validation script was run with Python 3.14.3. The external package versions listed in `requirements.txt` match the inspected local environment.

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

The dataset is not installed by this repository. Obtain CubiCasa5K separately and comply with its CC BY-NC 4.0 licence.

Set the dataset root to the extracted `high_quality_architectural` directory:

```powershell
$env:AUTOTAKEOFF_DATASET = "D:\AUTOTAKEOFF\cubicasa5k\high_quality_architectural"
```

If `AUTOTAKEOFF_DATASET` is not set, scripts retain the existing Windows default:

```text
D:\AUTOTAKEOFF\cubicasa5k\high_quality_architectural
```

Scripts that accept command-line file paths can use those paths directly instead of the environment variable.

## Running existing scripts

Run commands from the repository root.

### Quantity validation

```powershell
python validate_quantities_30.py
```

This validates the first 30 numeric plan folders and prints per-plan and aggregate quantities.

### Extract quantities from one SVG

```powershell
python extract/_quantities.py "D:\path\to\model.svg"
```

If no path is supplied, the script uses plan 41 under `AUTOTAKEOFF_DATASET`.

### Dataset and annotation inspection

```powershell
python inspect/verify_opening_classes.py
python count_openings.py
python explore_dataset.py
python inspect/_doors.py
python inspect/folder/_10000.py
python inspect/_svg_coordinates.py "D:\path\to\model.svg"
python inspect/_training_pair.py "D:\path\to\F1_original.png" "D:\path\to\F1_scaled.png" "D:\path\to\model.svg"
```

### Coordinate-mapping diagnostics

```powershell
python investigate_coordinate_mapping.py
python visualize_direct_mapping.py
python find/_coordinate_mapping.py
python test/_coordinate_overlay.py
python check/_registration_tools.py
```

These scripts generate diagnostic reports or images. Their outputs are for manual review and are not evidence of verified alignment.

### Registration experiment

```powershell
python register/_svg_to_image.py
python validate_registration.py
```

The registration scripts use OpenCV ECC affine registration. Their numeric scores and overlays remain experimental and require visual/geometric verification.

### Plan 1478 landmark picker

```powershell
python landmark_picker_1478.py
```

Open `http://127.0.0.1:8765/`. The picker reads the existing candidate template and writes a local correspondence CSV only when Save CSV is pressed. It does not infer verified PNG coordinates.

## Known limitations

- Wall lengths are approximate bounding-box estimates.
- SVG-to-PNG alignment remains unresolved.
- ECC registration scores do not prove geometric correctness.
- Direct coordinate mapping does not implement arbitrary SVG transform or clipping semantics.
- The dataset's original images and annotations are private to the local workspace and excluded from Git.
- No segmentation model or ML inference pipeline exists.
- No cost estimation, BOQ, Streamlit interface, or deployment is implemented.
- The scripts use fixed plan selections or example plan IDs in several diagnostics.

## Development status

The repository is an early quantity-extraction and coordinate-investigation prototype. It preserves useful experimental scripts and reports while clearly separating completed annotation extraction from unfinished model and application work.

## Future improvements

- Add verified point correspondences and holdout validation for SVG-to-PNG mapping.
- Improve wall-length geometry with true wall-centerline or segment extraction.
- Train and evaluate a floor-plan segmentation model.
- Build a validated inference pipeline.
- Add configurable unit prices and construction-cost estimation.
- Add a user interface and production deployment only after core extraction accuracy is established.

## Source-code licence

No source-code licence has been selected. The repository intentionally does not add a licence file until the project owner chooses one.
