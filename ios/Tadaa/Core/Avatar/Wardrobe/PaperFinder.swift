import CoreGraphics
import Foundation
import Vision

/// F9 – a sheet of white A4 next to the garment tells what the lamp and the camera do to colours. It is optional.
nonisolated enum PaperFinder {

    /// The colour of the paper, 0...255, or `nil` without paper. `image` is straightened to `FlatPhoto.scale`,
    /// so a rectangle only counts when it also has the size of A4.
    static func white(in image: CGImage) -> [Double]? {
        let request = VNDetectRectanglesRequest()
        request.minimumAspectRatio = 0.6
        request.maximumAspectRatio = 0.8
        request.minimumSize = 0.1
        request.maximumObservations = 6
        try? VNImageRequestHandler(cgImage: image, orientation: .up).perform([request])
        let metres = (width: Double(image.width) * FlatPhoto.scale, height: Double(image.height) * FlatPhoto.scale)
        return (request.results ?? []).lazy
            .filter { paper in
                let sides = [(paper.topLeft, paper.topRight), (paper.topLeft, paper.bottomLeft)]
                    .map { hypot(Double($0.x - $1.x) * metres.width, Double($0.y - $1.y) * metres.height) }
                    .sorted()
                return abs(sides[0] - 0.210) < 0.015 && abs(sides[1] - 0.297) < 0.02
            }
            .compactMap { colour(of: $0, in: image) }
            .first { ($0.min() ?? 0) > 90 && ($0.max() ?? 0) < 252 }       // darker is no white paper, brighter is burnt out
    }

    /// The average of the middle of the paper.
    private static func colour(of paper: VNRectangleObservation, in image: CGImage) -> [Double]? {
        let box = paper.boundingBox.insetBy(dx: paper.boundingBox.width * 0.35, dy: paper.boundingBox.height * 0.35)
        let area = CGRect(
            x: box.minX * CGFloat(image.width), y: (1 - box.maxY) * CGFloat(image.height),
            width: box.width * CGFloat(image.width), height: box.height * CGFloat(image.height)
        )
        guard let middle = image.cropping(to: area), let space = CGColorSpace(name: CGColorSpace.sRGB) else { return nil }
        var pixel = [UInt8](repeating: 0, count: 4)
        let isDrawn = pixel.withUnsafeMutableBytes { bytes in
            guard let context = CGContext(
                data: bytes.baseAddress, width: 1, height: 1, bitsPerComponent: 8, bytesPerRow: 4, space: space,
                bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue
            ) else { return false }
            context.interpolationQuality = .medium
            context.draw(middle, in: CGRect(x: 0, y: 0, width: 1, height: 1))
            return true
        }
        return isDrawn ? pixel.prefix(3).map(Double.init) : nil
    }
}
