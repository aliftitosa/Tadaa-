import CoreImage

/// Pixel-wise face parsing. Kept for the avatar: it separates hair, skin and brows in the face photo (F2).
nonisolated protocol FaceParsing: AnyObject, Sendable {
    /// `crop` is the aligned face (`FaceAligner.faceParsing`) in Core Image space.
    func parse(crop: CIImage, context: CIContext) throws -> FaceParsingResult
}
