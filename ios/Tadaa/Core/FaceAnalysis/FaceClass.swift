/// Face parsing classes, same ids as EasyPortrait (ml/models/face_parsing/model_card.md).
nonisolated enum FaceClass: Int, CaseIterable, Sendable {
    case background, person, skin, leftBrow, rightBrow, leftEye, rightEye, lips, teeth
}
