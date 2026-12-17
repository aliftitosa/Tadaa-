import CoreGraphics

/// Face landmarks in pixel coordinates of the frame, origin top-left
/// (the same convention as `ml/scripts/face_align.py`).
nonisolated struct FaceLandmarks: Sendable {
    /// All landmark points (Apple Vision: 76 points, revision 3).
    let points: [CGPoint]
    /// Pupil centres. The face crop depends only on these two points, so crops made in Python
    /// (MediaPipe irises) and on the phone (Vision pupils) line up.
    let leftEye: CGPoint
    let rightEye: CGPoint
    let imageSize: CGSize
}
