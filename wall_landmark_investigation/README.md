# Wall landmark investigation

The IDs on the diagnostic images name candidate SVG polygon vertices only. They do not claim a correspondence to any PNG location. Enter raster coordinates only after manually identifying the same physical wall landmark, then set `verified` to `yes`.

## Outputs

Each successful plan has an unchanged original PNG copy, an independent wall rendering, a candidate-landmark view, and a direct viewBox-mapping overlay. The landmark view and overlay label candidate SVG vertices; the overlay places them using the direct per-plan scale solely as a visual aid.
The SVG renderer is a small polygon extractor: it reads direct polygon children of exact `Wall` or `Wall External` class elements, maps their original polygon points using the viewBox formula, and draws them on a canvas with the PNG dimensions. It does not rasterize the full SVG, infer image points, or apply non-identity transforms/clip paths. Any such SVG annotation ancestry is flagged in the report.

## Manual correspondence template

Fill `png_x` and `png_y` with pixel coordinates measured in the original PNG. Use the same clearly defined physical landmark in both sources (for example, an outer wall corner or a distinctive T-intersection). Mark `verified=yes` only after checking both views. The projected SVG point shown by the direct overlay is not an independently verified PNG coordinate.

## Fitting transformations

Given verified pairs `(x_i, y_i)` in SVG coordinates and `(u_i, v_i)` in PNG pixels:

- Translation only: estimate `u=x+t_x`, `v=y+t_y` from the mean coordinate differences. This assumes scale and orientation already match.
- Independent scale plus translation: estimate `u=s_x*x+t_x`, `v=s_y*y+t_y` by least squares, fitting each axis separately. At least two distinct x and y coordinates are required; use more points to reduce noise.
- Similarity: estimate `u=a*x-b*y+t_x`, `v=b*x+a*y+t_y`. This permits uniform scale, rotation, and translation while preserving angles. Two distinct pairs determine the parameters mathematically; use several spatially spread pairs in practice.
- Affine: estimate `u=a*x+b*y+t_x`, `v=c*x+d*y+t_y`. At least three non-collinear pairs are needed to solve the six parameters. More well-spread points are preferable.

For each model, calculate residuals on points not used for fitting: `e_i=sqrt((u_i-u_hat_i)^2+(v_i-v_hat_i)^2)`. Report validation mean, median, and maximum error in PNG pixels. Also inspect residual direction and whether errors cluster in one region.

## Holdout validation

Do not report fitting-point error as validation. Record a set of correspondences for fitting and a separate, spatially distributed set for validation. Fit candidate transformations using only the fit set; apply them unchanged to the holdout set. Compare validation residuals across transformation types. Repeat across plans because a mapping may vary by plan. Avoid selecting the model and reporting its score on the same holdout set if you will use that score to tune it; reserve another final holdout or use cross-validation.

## Current evidence and limits

Candidate diagnostic images and points were generated for 10 of 10 plans. The candidate vertices are geometry-derived but their raster correspondences remain unverified until the template is completed.
The direct overlay is shown only to help locate candidate features. It is not a fitted result or an alignment judgment. A new transformation experiment is justified only after enough clear, manually verified landmarks are recorded, including non-collinear fit points and separate holdout points.

No ECC, feature matching, automatic image warp, segmentation mask, or training was used.
