# Tadaa

On-device beauty & fashion rehearsal for iPhone: try a look on your own face before an important occasion, then *tadaa*.

> Solo project, Apple Developer Academy – Challenge 6. Formerly **SkinLens**.
> The app is being redesigned as Tadaa (realistic AR makeup, skin check, and later 3D outfits from photos of your own clothes).
> The code in `ios/` is still the SkinLens v1 skin-analysis app described below.
> Tadaa is a wellness app, not a medical device. Results are estimates, not a diagnosis.

<!-- Add screenshots here, e.g. docs/media/onboarding.png, docs/media/result.png -->
Demo video (SkinLens v1): [`docs/media/skinlens-mockup.mov`](docs/media/skinlens-mockup.mov)

## Features

- **Face capture** – front/back camera with a face guide, or pick a photo from the library.
- **Acne detection** – YOLO11n model trained on the ACNE04-v2 expert annotations; boxes drawn on the photo with
  confidence, plus a count-based severity (Hayashi criteria).
- **Age, gender & skin type** – two Vision Transformer models run on the detected face crop.
- **Personal recommendations** – Apple Foundation Models (`LanguageModelSession` + `@Generable`) turn the analysis
  into one primary action and two supporting actions, under a conservative, non-medical policy prompt.
- **Fully on-device** – Core ML, Vision and Foundation Models; no backend, no network calls.

## How it works

```mermaid
flowchart LR
    A[Photo] --> B[Fix orientation]
    B --> C[Vision face detection<br/>square face crop]
    C --> D[AgeGenderViT<br/>224×224]
    C --> E[SkinTypeViT<br/>224×224]
    C --> F[AcneDetectionYOLO11<br/>1024 letterbox]
    F --> G[Decode + NMS in Swift]
    D & E & G --> H[SkinAnalysisResult]
    H --> I[Foundation Models<br/>skincare plan]
```

Key implementation details (`ios/SkinLens/Core/ML`):

- `ImagePreprocessor` redraws camera photos upright before inference and letterboxes the detector input with
  gray padding, matching how Ultralytics trains.
- `AcneDetector` decodes the raw `[1, 5, 21504]` YOLO tensor, applies NMS and maps boxes back from the letterboxed
  face crop to the full photo.
- `SkinAnalysisService` runs off the main actor; models are loaded lazily on first scan.

## Tech stack

Swift · SwiftUI · Core ML · Vision · AVFoundation · PhotosUI · Foundation Models · Python · Ultralytics YOLO11 ·
PyTorch · Hugging Face Transformers · coremltools

## Project structure

```
.
├── ios/                         Xcode project
│   ├── SkinLens.xcodeproj
│   └── SkinLens/
│       ├── App/                 App entry, root navigation, view model
│       ├── Features/            One folder per screen
│       │   ├── Onboarding/
│       │   ├── Capture/         Camera + photo picker
│       │   ├── Analysis/        Loading / scanning screen
│       │   ├── Result/          Photo with acne boxes + metrics
│       │   └── Recommendation/
│       ├── Core/
│       │   ├── ML/              Preprocessing, face crop, YOLO decoding, analysis service
│       │   ├── Recommendation/  Foundation Models prompt + generable types
│       │   └── Models/          Plain data types
│       └── Resources/           Assets and Core ML models
├── ml/                          Training, evaluation and conversion notebooks (see ml/README.md)
└── docs/                        Media and progress notes
```

## Getting started

Requirements: Xcode 26+, iOS 26+ device (camera; Apple Intelligence is needed for recommendations).

1. Clone the repo and open `ios/SkinLens.xcodeproj`.
2. Set your own signing team in *Signing & Capabilities*.
3. Run on a device.

### Core ML models

| Model | Size | In git |
|---|---|---|
| `AcneDetectionYOLO11.mlpackage` | 11 MB | ✅ |
| `AgeGenderViT.mlpackage` | 165 MB | ❌ over GitHub's 100 MB limit |
| `SkinTypeViT.mlpackage` | 164 MB | ❌ over GitHub's 100 MB limit |

The app builds and runs without the two ViT models; the age, gender and skin-type cards then show "—".
To enable them, run `ml/notebooks/vit-conversion/convert_vit_models_to_coreml.ipynb` and copy both
`.mlpackage` folders into `ios/SkinLens/Resources/MLModels/`.

## Model performance

Acne detector (YOLO11n, 1024 px, ACNE04-v2 validation split): precision 0.61, recall 0.49, mAP@50 0.53,
mAP@50-95 0.21. Details in [`ml/README.md`](ml/README.md).

## Product docs & roadmap

- [`docs/PRD.md`](docs/PRD.md) — product requirements for the Tadaa MVP (features F1–F7, acceptance criteria)
- [`docs/SDD.md`](docs/SDD.md) — software design: architecture, data model, Foundation Models spec
- [`docs/PROGRESS.md`](docs/PROGRESS.md) — SkinLens v1 progress log

## Credits & licenses

- ACNE04 dataset – Wu et al., ICCV 2019; ACNE04-v2 annotations – AcneAI, MICCAI 2024. Research use.
- [Ultralytics YOLO11](https://github.com/ultralytics/ultralytics) – AGPL-3.0. The exported acne model is a
  derivative work and inherits that license.
- [`abhilash88/age-gender-prediction`](https://huggingface.co/abhilash88/age-gender-prediction),
  [`dima806/skin_types_image_detection`](https://huggingface.co/dima806/skin_types_image_detection) – see each model card.
