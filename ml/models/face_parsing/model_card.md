# Face parsing — model card (contract)

The model that makes makeup look real: a soft, per-pixel mask of lips, skin, brows and eyes.
Everything below is what the app expects. Fill in the empty fields on each hand-off.

| Field | Value |
|---|---|
| Version | 0.0.0 (not delivered yet; the app uses a mock) |
| Task | Semantic segmentation of an aligned face crop |
| Suggested architecture | Light encoder–decoder: BiSeNetV2, MobileNetV3 + LR-ASPP, or a small U-Net |
| Exported files | `export/FaceParsing.mlpackage`, `export/face_parsing.tflite` |
| Size target | < 8 MB at FP16 |

## Input

| Name | Shape | Type | Meaning |
|---|---|---|---|
| `image` | `[1, 3, 256, 256]` | float32 | RGB in [0, 1], NCHW. The crop from `ml/scripts/face_align.py` (`FACE_PARSING` preset: size 256, scale 3.6, drop 0.45). Normalisation (mean/std) lives inside the model. |

## Output

| Name | Shape | Type | Meaning |
|---|---|---|---|
| `probs` | `[1, 9, 256, 256]` | float32 | Softmax probabilities per class (softmax inside the model). |

The app uses the probability of a class as a soft mask (for feathered lipstick edges), not only argmax.

## Labels (same ids as EasyPortrait)

| Id | Class | Used for |
|---|---|---|
| 0 | background | — |
| 1 | person (hair, hijab, neck, clothes) | keeps makeup off hijab and hair |
| 2 | skin | foundation, blush area, skin tone |
| 3 | left brow | brow colour |
| 4 | right brow | brow colour |
| 5 | left eye | eyelid area is above it |
| 6 | right eye | eyelid area is above it |
| 7 | lips | lipstick |
| 8 | teeth | lipstick must never touch these |

## Quality bar for the MVP gate

| Metric | Target |
|---|---|
| Lips F1 (own Indonesian test set) | ≥ 0.90 |
| Lips F1 gap between MST groups | ≤ 0.05 |
| Teeth recall when smiling | ≥ 0.85 (lipstick on teeth looks fake instantly) |
| Speed, iPhone 12-class, Core ML | ≤ 12 ms per crop |
| Parity Python vs app (golden) | ≥ 99 % same argmax pixels |

## Data

| Dataset | Licence | Use |
|---|---|---|
| [EasyPortrait](https://huggingface.co/datasets/gofixyourself/EasyPortrait) — 20k images, same 9 classes | CC BY-SA 4.0 (attribution required) | Main training data |
| Own selfies, 150–300 Indonesian Gen Z, varied light, with/without hijab, glasses, big smiles | Own, written consent | Fine-tune + the test set that decides the gate |
| CelebAMask-HQ, LaPa, FaceSynthetics | Non-commercial / own terms | Experiments only, never in a shipped model |

Preprocessing for training: run `face_align.py` on every EasyPortrait image and warp its mask with the
same matrix (nearest-neighbour), so the model only ever sees crops like the phone will send. Add the jitter
augmentation from `face_landmarks/README.md`.

## Metrics (fill in)

| Split | Lips F1 | Teeth F1 | Skin F1 | Brows F1 | mIoU |
|---|---|---|---|---|---|

## Known failure cases (fill in)
