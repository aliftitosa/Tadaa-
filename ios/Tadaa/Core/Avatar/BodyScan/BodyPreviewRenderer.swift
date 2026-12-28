import CoreGraphics
import CoreImage
import CoreVideo

/// One sensor image on its way to the screen. The buffer is only read, so sending it is safe.
nonisolated struct BodyPreviewFrame: @unchecked Sendable {
    let pixelBuffer: CVPixelBuffer
    let timestamp: Double
}

/// Turns sensor images upright and shrinks them for the preview, off the main actor.
actor BodyPreviewRenderer {

    private let context = CIContext()

    func render(_ frame: BodyPreviewFrame) -> CGImage? {
        let upright = CIImage(cvPixelBuffer: frame.pixelBuffer)
            .oriented(.right)
            .transformed(by: CGAffineTransform(scaleX: 0.5, y: 0.5))
        return context.createCGImage(upright, from: upright.extent)
    }
}
