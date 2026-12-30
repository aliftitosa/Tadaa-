# ML pipeline

Everything used to produce the models bundled in the iOS app.

> **Plan from Dec 2026:** models must run on iOS and Android, so the app no longer uses Vision, ARKit or
> Foundation Models. The contracts for the new models (face parsing, retrained acne detector, MediaPipe
> landmarks) are in [`models/`](models/README.md), with shared scripts `scripts/face_align.py` and
> `scripts/export_model.py`. `AgeGenderViT` and `SkinTypeViT` below are retired and will be removed from the app.

| Model | Task | Source | Notebook |
|---|---|---|---|
| `AcneDetectionYOLO11` | Acne lesion detection (1 class, 1024 px) | YOLO11n fine-tuned on ACNE04-v2 | `notebooks/acne-detection/` |
| `AgeGenderViT` | Age regression + gender | [`abhilash88/age-gender-prediction`](https://huggingface.co/abhilash88/age-gender-prediction) | `notebooks/vit-conversion/` |
| `SkinTypeViT` | Skin type: dry / normal / oily | [`dima806/skin_types_image_detection`](https://huggingface.co/dima806/skin_types_image_detection) | `notebooks/vit-conversion/` |

## Setup

```bash
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r ml/requirements.txt
```

Datasets, checkpoints and the downloaded Hugging Face weights are not in git. Locally they live in `_local/`
(git-ignored). Each notebook finds the repo root on its own and reads from `_local/`:

```
_local/
├── jerawat/                  skin and acne
│   ├── ACNE04-v2/acne04v2/   annotations, img_data/, acne04_yolo/, runs/
│   ├── acne-types/           acne type datasets, yolo_v1/, yolo_v2/, runs/
│   ├── datasets/             Roboflow datasets for the multi-class experiments, yolo11s.pt
│   ├── pretrained/           age-gender-vit/ (ONNX), skin-type-vit/ (safetensors)
│   ├── models/               face_landmarker.task
│   └── coreml_output/        ViT conversion output
└── avatar3d/                 the 3D avatar
    ├── bodym/, bodym_siap/   body measurement data and trained models
    ├── makehuman/            skin, eyes and hair assets
    ├── muka/                 the head scan (muka.json) and the head built from it
    ├── avatar/               exported body, clothes and hair
    └── models/               BodySilhouetteMeasurer.mlpackage
```

Cell outputs still show the old paths from the original runs; only the code was updated.

## Acne detection (main pipeline)

Run in order:

1. `01_filter_annotations.ipynb` – filter the ACNE04-v2 expert annotations.
2. `02_annotation_validation.ipynb` – visual sanity check of the boxes.
3. `03_acne04_to_yolo.ipynb` – convert to YOLO format and split train / val / test.
4. Train: `yolo detect train model=yolo11n.pt data=<acne04_yolo>/data.yaml imgsz=1024 epochs=100 batch=16 device=mps` (full args in `results/acne-yolo11n/args.yaml`).
5. `04_evaluate_trained_model.ipynb` – evaluate on the test split.
6. `05_convert_yolo_to_coreml.ipynb` – export `best.pt` to `AcneDetectionYOLO11.mlpackage` (no NMS; NMS runs in Swift).

### Results (YOLO11n, val split, 100 epochs)

| Precision | Recall | mAP@50 | mAP@50-95 |
|---|---|---|---|
| 0.61 | 0.49 | 0.53 | 0.21 |

Curves and the confusion matrix are in `results/acne-yolo11n/`.

## ViT conversion

`notebooks/vit-conversion/convert_vit_models_to_coreml.ipynb` converts both Hugging Face models to ML Program
`.mlpackage` files (FP16, iOS 17+), baking the ImageNet / 0.5 normalization into the model so the app can pass a
plain 224×224 RGB image. Copy the outputs into `ios/Tadaa/Resources/MLModels/`.

## Experiments (not used by the app)

`notebooks/experiments/` keeps the earlier attempt at an 8-class / 5-class "skin problem" detector built from
several Roboflow datasets (dataset overlap analysis, relabeling, Create ML conversion). It was dropped in favour of
the single-class ACNE04 model, whose expert labels were far more consistent.
