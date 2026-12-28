nonisolated enum AvatarError: Error {
    /// The file loaded, but the body shapes the sliders need are not in it.
    case missingBlendShapes
    /// `avatar_ukuran.json` is missing or does not match this version of the app.
    case missingMeasurements
}
