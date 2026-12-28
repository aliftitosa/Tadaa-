import Foundation

/// One processed photo.
nonisolated struct BodyView: Sendable {
    let silhouette: BodySilhouette
    let height: Double
}

nonisolated struct BodyScanResult: Sendable {
    /// Centimetres; this is what the avatar is fitted to.
    let measurements: BodyMeasurements
    /// Difference between the tallest and shortest of the four height readings, in centimetres.
    let heightSpread: Double
    let views: [BodyPose: BodyView]
}
