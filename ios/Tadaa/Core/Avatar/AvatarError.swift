nonisolated enum AvatarError: Error {
    /// The file loaded, but the body shapes the sliders need are not in it.
    case missingBlendShapes
}
