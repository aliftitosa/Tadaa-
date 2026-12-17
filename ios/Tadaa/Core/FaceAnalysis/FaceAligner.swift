import CoreGraphics
import Foundation

/// Square, upright face crop from the two eye centres only.
/// Same maths as `ml/scripts/face_align.py`: change both together, otherwise the models see
/// different crops on the phone than in training.
nonisolated struct FaceAligner: Sendable {
    /// Crop side in pixels.
    let size: CGFloat
    /// Crop side as a multiple of the distance between the eyes.
    let scale: CGFloat
    /// How far below the eye line the crop centre sits, as a multiple of the eye distance.
    let drop: CGFloat

    /// Forehead to chin plus some hair or hijab.
    static let faceParsing = FaceAligner(size: 256, scale: 3.6, drop: 0.45)
    /// Forehead to chin, tighter, high resolution for small lesions.
    static let acne = FaceAligner(size: 1024, scale: 3.0, drop: 0.45)

    /// Frame pixels → crop pixels, both with the origin at the top-left.
    func matrix(for face: FaceLandmarks) -> CGAffineTransform {
        let (left, right) = face.leftEye.x <= face.rightEye.x ? (face.leftEye, face.rightEye) : (face.rightEye, face.leftEye)
        let dx = right.x - left.x
        let dy = right.y - left.y
        let eyeDistance = max(hypot(dx, dy), 1)
        let angle = atan2(dy, dx)

        // Centre: midpoint of the eyes, moved "down" the face (perpendicular to the eye line).
        let centerX = (left.x + right.x) / 2 - sin(angle) * drop * eyeDistance
        let centerY = (left.y + right.y) / 2 + cos(angle) * drop * eyeDistance

        let s = size / (scale * eyeDistance)
        let cosA = cos(angle) * s
        let sinA = sin(angle) * s

        // crop = s · R(−angle) · (p − centre) + size / 2
        return CGAffineTransform(
            a: cosA, b: -sinA, c: sinA, d: cosA,
            tx: size / 2 - (cosA * centerX + sinA * centerY),
            ty: size / 2 - (-sinA * centerX + cosA * centerY)
        )
    }

    /// The same mapping in Core Image space, where the origin is bottom-left.
    func coreImageTransform(for face: FaceLandmarks) -> CGAffineTransform {
        let flipFrame = CGAffineTransform(a: 1, b: 0, c: 0, d: -1, tx: 0, ty: face.imageSize.height)
        let flipCrop = CGAffineTransform(a: 1, b: 0, c: 0, d: -1, tx: 0, ty: size)
        return flipFrame.concatenating(matrix(for: face)).concatenating(flipCrop)
    }
}
