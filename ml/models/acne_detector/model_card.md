# Acne type detector — model card (contract)

Detects acne lesions **and their type**, because each type gets a different skincare step in the app.
Replaces the old single-class YOLO11n (recall 0.49). Notebooks: `ml/notebooks/acne-types/`.

| Field | Value |
|---|---|
| Version | 0.0.0 (the app still uses `AcneDetectionYOLO11` until this lands) |
| Task | Object detection, 6 classes, on an aligned face crop |
| Exported files | `export/AcneTypeDetector.mlpackage`, `export/acne_type_detector.tflite` |

## Classes (order = class id)

| Id | Class | Common name | What the app does with it |
|---|---|---|---|
| 0 | `komedo_terbuka` | blackhead | gentle exfoliation step (e.g. salicylic acid) |
| 1 | `komedo_tertutup` | whitehead | same family as blackheads |
| 2 | `papul` | red bump, no pus | acne wash step (benzoyl peroxide or salicylic acid), "jangan dipencet" |
| 3 | `pustul` | bump with pus | same as papul |
| 4 | `nodul_kista` | large, deep, painful | no routine: advise seeing a dermatologist |
| 5 | `bekas` | acne mark or scar | not counted as active acne |

The app turns counts per class into a routine with Foundation Models, inside fixed safety rules
(see SDD). The model only reports what it sees.

## Input

| Name | Shape | Type | Meaning |
|---|---|---|---|
| `image` | `[1, 3, 1024, 1024]` | float32 | RGB in [0, 1], NCHW. Crop from `face_align.py` with the `ACNE` preset (size 1024, scale 3.0, drop 0.45). |

## Output

| Name | Shape | Type | Meaning |
|---|---|---|---|
| `boxes` | `[1, 4 + 6, N]` | float32 | Raw YOLO head: `cx, cy, w, h` in crop pixels, then one score per class. No NMS inside; the app runs NMS. |

## Thresholds (the app reads these from here, not from code)

| Name | Value |
|---|---|
| `score_threshold` per class | (fill in from the validation F1 peak) |
| `nms_iou` | 0.45 |

## Quality bar

| Metric | Target |
|---|---|
| Recall, all types merged | higher than 0.49 (old model) |
| Per-class AP50 and confusion matrix | report it; papul vs pustul confusion is expected |
| `nodul_kista` recall | as high as possible: missing it means missing the "see a dermatologist" advice |

## Data (portfolio, non-commercial)

| Dataset | Images | Labels | Note |
|---|---|---|---|
| AcneSCU (Roboflow copy `detect-4fwbi/acnescu`) | 275 | 10 classes, by dermatologists | Clinical VISIA photos. Official copy: email the authors of "Learning High-quality Proposals for Acne Detection". Cite the paper. |
| acne-trainer (`acnetrainer/acne-trainer`) | ~919 | blackhead, whitehead, papule, pustule, nodule | Origin unclear; check quality in notebook 01 |
| ACNE04 / ACNE04-v2 | 1,457 | location only, no type | Can help "is there acne here" but not the type |
