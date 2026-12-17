# Model hand-off

Alif trains the models; the iOS app (and later Android) only consumes them. This folder is the contract
between the two. The app never depends on how a model was trained, only on what is written here.

| Model | Owner | Status | Contract |
|---|---|---|---|
| Face landmarks | Apple Vision on iOS, MediaPipe in Python | Ready-made | [`face_landmarks/`](face_landmarks/README.md) |
| Face parsing | Alif | To train | [`face_parsing/`](face_parsing/model_card.md) |
| Acne type detector (6 types) | Alif | To train | [`acne_detector/`](acne_detector/model_card.md) |

Skin tone / undertone is colour science, not a model. Skincare and occasion text come from Apple Foundation Models in the app, with rules as fallback.
`AgeGenderViT` and `SkinTypeViT` are retired.

## What one hand-off contains

```
ml/models/<name>/
├── model_card.md      # the contract: input, output, labels, thresholds, metrics, data licences
├── export/            # <name>.mlpackage (iOS) + <name>.tflite (Android)   — git-ignored if > 50 MB
└── golden/            # ~20 test cases the apps must reproduce
    ├── 001.jpg        # full camera frame (not a crop)
    ├── 001.json       # landmarks used + expected output summary (see below)
    └── ...
```

`golden/` tests the **model**, not the landmark step: each case is an already aligned crop plus the
expected output, so iOS and Android can feed the exact same pixels.

```
golden/001_crop.png      # aligned crop, exactly the model input size
golden/001.json          # {"expected": {"per_class_pixels": [...], "lips_mask_sha1": "..."}} or boxes
```

The app's tests run the exported model on the same crop and must match within the tolerance written in the
model card (for example: ≥ 99 % of pixels get the same class).

## Shared rules

1. One source: train in PyTorch, export with `ml/scripts/export_model.py` to Core ML and LiteRT (`.tflite`).
2. Bake normalisation into the model. The app always feeds **RGB float32 in [0, 1], NCHW**.
3. Use `ml/scripts/face_align.py` for every face crop. It uses only the two eye centres; the iOS
   `FaceAligner` does the same with Apple Vision pupils, so crops in Python and on the phone line up.
4. Report metrics per skin-tone group (Monk scale 1–3 / 4–6 / 7–10), not only overall.
5. Data licence: this is a portfolio project, so non-commercial datasets (AcneSCU, ACNE04) are allowed.
   Cite every dataset in the model card. Our own photos need written consent from each person.
6. Bump `version` in the model card on every hand-off; the app logs it.
