import CoreImage

/// Pixel-wise face parsing. Alif's model implements it; until it lands, Studio runs without makeup.
nonisolated protocol FaceParsing: AnyObject, Sendable {
    /// `crop` is the aligned face (`FaceAligner.faceParsing`) in Core Image space.
    func parse(crop: CIImage, context: CIContext) throws -> FaceParsingResult
}
