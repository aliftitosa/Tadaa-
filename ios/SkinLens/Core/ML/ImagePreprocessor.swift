import UIKit
import CoreVideo

/// Maps boxes predicted on a letterboxed model input back to the source image.
nonisolated struct LetterboxTransform: Sendable {
    let scale: CGFloat
    let padX: CGFloat
    let padY: CGFloat
    let sourceSize: CGSize

    /// `modelRect` is in model-input pixels (top-left origin).
    /// Returns a rect normalized to the source image, clipped to 0...1.
    func normalizedSourceRect(fromModelRect modelRect: CGRect) -> CGRect {
        let rect = CGRect(
            x: (modelRect.minX - padX) / scale / sourceSize.width,
            y: (modelRect.minY - padY) / scale / sourceSize.height,
            width: modelRect.width / scale / sourceSize.width,
            height: modelRect.height / scale / sourceSize.height
        )
        return rect.intersection(CGRect(x: 0, y: 0, width: 1, height: 1))
    }
}

nonisolated enum ImagePreprocessor {

    /// Returns pixels in `.up` orientation.
    /// Camera photos keep raw sensor pixels plus an orientation flag; Core ML only sees the raw
    /// pixels, so skipping this step feeds the models a sideways face.
    static func uprightCGImage(from image: UIImage) -> CGImage? {
        if image.imageOrientation == .up, let cgImage = image.cgImage {
            return cgImage
        }
        let format = UIGraphicsImageRendererFormat()
        format.scale = image.scale
        format.opaque = true
        let renderer = UIGraphicsImageRenderer(size: image.size, format: format)
        let upright = renderer.image { _ in
            image.draw(in: CGRect(origin: .zero, size: image.size))
        }
        return upright.cgImage
    }

    /// Resizes (stretching) to `width` x `height`. Matches the Hugging Face ViT preprocessing.
    static func pixelBuffer(from cgImage: CGImage, width: Int, height: Int) -> CVPixelBuffer? {
        render(cgImage, width: width, height: height,
               in: CGRect(x: 0, y: 0, width: width, height: height), fillGray: nil)
    }

    /// Fits the image inside a `side` x `side` square, padding with gray 114 like Ultralytics does
    /// during training, so the detector sees undistorted proportions.
    static func letterboxedPixelBuffer(from cgImage: CGImage, side: Int) -> (CVPixelBuffer, LetterboxTransform)? {
        let sourceSize = CGSize(width: cgImage.width, height: cgImage.height)
        let scale = min(CGFloat(side) / sourceSize.width, CGFloat(side) / sourceSize.height)
        let drawSize = CGSize(width: (sourceSize.width * scale).rounded(), height: (sourceSize.height * scale).rounded())
        let padX = (CGFloat(side) - drawSize.width) / 2
        let padY = (CGFloat(side) - drawSize.height) / 2

        // Padding is symmetric, so the bottom-left Core Graphics origin does not change the offsets.
        let drawRect = CGRect(origin: CGPoint(x: padX, y: padY), size: drawSize)
        guard let buffer = render(cgImage, width: side, height: side, in: drawRect, fillGray: 114.0 / 255.0) else {
            return nil
        }
        let transform = LetterboxTransform(scale: scale, padX: padX, padY: padY, sourceSize: sourceSize)
        return (buffer, transform)
    }

    private static func render(_ cgImage: CGImage, width: Int, height: Int, in rect: CGRect, fillGray: CGFloat?) -> CVPixelBuffer? {
        var pixelBuffer: CVPixelBuffer?
        let attributes = [
            kCVPixelBufferCGImageCompatibilityKey: true,
            kCVPixelBufferCGBitmapContextCompatibilityKey: true
        ] as CFDictionary
        guard CVPixelBufferCreate(kCFAllocatorDefault, width, height, kCVPixelFormatType_32BGRA, attributes, &pixelBuffer) == kCVReturnSuccess,
              let buffer = pixelBuffer else {
            return nil
        }

        CVPixelBufferLockBaseAddress(buffer, [])
        defer { CVPixelBufferUnlockBaseAddress(buffer, []) }

        guard let context = CGContext(
            data: CVPixelBufferGetBaseAddress(buffer),
            width: width,
            height: height,
            bitsPerComponent: 8,
            bytesPerRow: CVPixelBufferGetBytesPerRow(buffer),
            space: CGColorSpaceCreateDeviceRGB(),
            bitmapInfo: CGImageAlphaInfo.premultipliedFirst.rawValue | CGBitmapInfo.byteOrder32Little.rawValue
        ) else {
            return nil
        }

        if let gray = fillGray {
            context.setFillColor(CGColor(red: gray, green: gray, blue: gray, alpha: 1))
            context.fill(CGRect(x: 0, y: 0, width: width, height: height))
        }
        context.interpolationQuality = .high
        context.draw(cgImage, in: rect)
        return buffer
    }
}
