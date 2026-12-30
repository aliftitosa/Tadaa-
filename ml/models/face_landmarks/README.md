# Face landmarks

Not trained by us. Used to align every face crop and to anchor makeup between parsing frames.

| Where | Tool | Eye centres used for the crop |
|---|---|---|
| iOS app | Apple Vision `VNDetectFaceLandmarksRequest` (revision 3, 76 points) | `leftPupil`, `rightPupil` |
| Python (making training crops, golden files) | MediaPipe Face Landmarker (`face_landmarker.task`) | iris centres, indices 468 and 473 |
| Android (later) | MediaPipe Face Landmarker | iris centres |

The crop (`ml/scripts/face_align.py`, Swift `FaceAligner`) depends **only on the two eye centres**, so the
different landmark tools give nearly the same crop. To absorb the small remaining difference, train with
light jitter augmentation: rotation ±8°, scale ±10 %, shift ±5 % of the crop.

Download `face_landmarker.task` (notebook 03 does it automatically) from
https://huggingface.co/litert-community/MediaPipe-FaceLandmarker/resolve/main/face_landmarker.task
into `_local/jerawat/models/`. It is only needed in Python. Check the licence on its
[model card](https://huggingface.co/litert-community/MediaPipe-FaceLandmarker).
