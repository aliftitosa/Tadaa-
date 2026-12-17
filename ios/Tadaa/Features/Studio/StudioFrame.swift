import CoreGraphics

/// One rendered frame for the preview. `CGImage` is immutable, so sending it is safe.
nonisolated struct StudioFrame: @unchecked Sendable {
    let image: CGImage
    let faceFound: Bool
}
