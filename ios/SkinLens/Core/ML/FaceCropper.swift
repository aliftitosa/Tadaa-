import CoreGraphics
import Vision

/// Finds the main face so the ViT models and the acne detector look at the face,
/// not the background. Both kinds of model were trained on face close-ups.
nonisolated enum FaceCropper {

    /// Square crop around the largest face, in pixel coordinates (top-left origin), or `nil` if none.
    static func faceCropRect(in cgImage: CGImage, margin: CGFloat = 1.6) throws -> CGRect? {
        let request = VNDetectFaceRectanglesRequest()
        try VNImageRequestHandler(cgImage: cgImage, orientation: .up).perform([request])

        guard let face = request.results?.max(by: { area($0.boundingBox) < area($1.boundingBox) }) else {
            return nil
        }

        let width = CGFloat(cgImage.width)
        let height = CGFloat(cgImage.height)
        // Vision boxes are normalized with a bottom-left origin.
        let box = face.boundingBox
        let faceRect = CGRect(x: box.minX * width, y: (1 - box.maxY) * height,
                              width: box.width * width, height: box.height * height)

        let side = min(max(faceRect.width, faceRect.height) * margin, width, height)
        let originX = min(max(faceRect.midX - side / 2, 0), width - side)
        let originY = min(max(faceRect.midY - side / 2, 0), height - side)
        return CGRect(x: originX, y: originY, width: side, height: side).integral
    }

    private static func area(_ rect: CGRect) -> CGFloat { rect.width * rect.height }
}
