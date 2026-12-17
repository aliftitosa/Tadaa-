# Progress

_Last updated: 17 Dec 2026_

## Done

- [x] App flow: onboarding → capture → analyzing → result → recommendation
- [x] Camera capture (front/back) and photo library picker
- [x] Acne detector: YOLO11n trained on ACNE04-v2 (mAP@50 0.53), exported to Core ML
- [x] Age/gender and skin-type ViT models converted to Core ML
- [x] On-device recommendations with Foundation Models and a conservative policy prompt
- [x] Real inference pipeline (replaced the demo mock that returned fixed results)
  - upright orientation before inference
  - correct BGRA pixel layout (channels were swapped before)
  - letterboxed detector input (was stretched)
  - Vision face crop for all models
  - bounding boxes aligned to the displayed photo
- [x] Repo restructured (ios / ml / docs), README, .gitignore
- [x] Notebook paths point to `_local/` and resolve from the repo root

## Next

- [ ] Build and test the new pipeline on device (confidence threshold already set to the F1 peak, 0.25)
- [ ] Verify the gender output mapping (`genderProbability >= 0.5` = female) with a few known photos
- [ ] Improve acne recall (0.49): YOLO11s/m, more epochs, augmentations, or tiling the face at higher resolution
- [ ] Personalization screen to fill `UserProfile` (it is never set today; the prompt falls back to model output)
- [ ] Remove or implement the empty "existing account" button on onboarding
- [ ] App icon and README screenshots
- [ ] Unit tests for `AcneDetector` decoding / NMS and `LetterboxTransform`
- [ ] Scan history (SwiftData) to track progress over time
- [ ] Shrink the ViT models (8-bit palettization) so they fit in git or download on demand
- [ ] Choose a repo license (the acne model inherits AGPL-3.0 from Ultralytics)
