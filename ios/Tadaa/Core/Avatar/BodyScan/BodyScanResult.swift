import Foundation

/// One processed photo.
nonisolated struct BodyView: Sendable {
    let silhouette: BodySilhouette
    /// Whether the outline must be flipped to look like the photos the model learned from.
    let isMirrored: Bool
}

nonisolated struct BodyScanResult: Sendable {
    /// Centimetres; this is what the avatar is fitted to.
    let measurements: BodyMeasurements
    let views: [BodyPose: BodyView]
}
