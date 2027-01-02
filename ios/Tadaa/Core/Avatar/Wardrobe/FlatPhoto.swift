import CoreGraphics
import CoreImage
import CoreVideo
import Foundation
import ImageIO
import UniformTypeIdentifiers
import Vision

/// F9 – one side of a garment, seen from exactly above and with a known size, plus what is garment in it.
nonisolated struct FlatPhoto: Sendable {
    /// Metres per pixel, the same for every photo. Half a millimetre: a seam is still visible.
    static let scale = 0.0005

    let photo: Data
    let mask: Data
    /// The garment without the floor, for the wardrobe.
    let picture: Data
    let white: [Double]?
    /// Where the garment is in the photo, with some floor around it; pixels from the top left.
    let place: CGRect

    /// `image` is already straightened to `scale`.
    @concurrent
    static func make(from image: CGImage) async throws -> FlatPhoto {
        let handler = VNImageRequestHandler(cgImage: image, orientation: .up)
        let request = VNGenerateForegroundInstanceMaskRequest()
        try handler.perform([request])
        guard let found = request.results?.first, let garment = largest(in: found.instanceMask) else { throw ItemScanError.nothingThere }
        guard !garment.touchesEdge else { throw ItemScanError.cutOff }

        let only = IndexSet(integer: garment.label)
        let soft = CIImage(cvPixelBuffer: try found.generateScaledMaskForImage(forInstances: only, from: handler))
        let cut = CIImage(cvPixelBuffer: try found.generateMaskedImage(ofInstances: only, from: handler, croppedToInstancesExtent: true))
        let context = CIContext()
        let small = cut.transformed(by: CGAffineTransform(scaleX: 0.25, y: 0.25))
        guard let maskImage = context.createCGImage(soft, from: soft.extent, format: .L8, colorSpace: CGColorSpaceCreateDeviceGray()),
              let pictureImage = context.createCGImage(small, from: small.extent),
              let photo = data(of: image, as: .jpeg, quality: 0.92), let mask = data(of: maskImage, as: .png),
              let picture = data(of: pictureImage, as: .png)
        else { throw ItemScanError.camera }
        return FlatPhoto(photo: photo, mask: mask, picture: picture, white: PaperFinder.white(in: image), place: place(of: garment.box, in: image))
    }

    /// `box` counts in shares of the picture, 0...1.
    private static func place(of box: CGRect, in image: CGImage) -> CGRect {
        let (width, height) = (CGFloat(image.width), CGFloat(image.height))
        let tight = CGRect(x: box.minX * width, y: box.minY * height, width: box.width * width, height: box.height * height)
        let margin = -0.06 * max(tight.width, tight.height)
        return tight.insetBy(dx: margin, dy: margin).intersection(CGRect(x: 0, y: 0, width: width, height: height)).integral
    }

    /// Other things on the floor are objects too; the garment is the largest one.
    private static func largest(in mask: CVPixelBuffer) -> (label: Int, touchesEdge: Bool, box: CGRect)? {
        CVPixelBufferLockBaseAddress(mask, .readOnly)
        defer { CVPixelBufferUnlockBaseAddress(mask, .readOnly) }
        guard let base = CVPixelBufferGetBaseAddress(mask)?.assumingMemoryBound(to: UInt8.self) else { return nil }
        let (width, height, row) = (CVPixelBufferGetWidth(mask), CVPixelBufferGetHeight(mask), CVPixelBufferGetBytesPerRow(mask))
        var count = [Int](repeating: 0, count: 256)
        var edge = [Int](repeating: 0, count: 256)
        for y in 0..<height {
            for x in 0..<width {
                let label = Int(base[y * row + x])
                count[label] += 1
                if x < 2 || y < 2 || x >= width - 2 || y >= height - 2 { edge[label] += 1 }
            }
        }
        guard let label = (1..<256).max(by: { count[$0] < count[$1] }), count[label] > width * height / 50 else { return nil }
        var (left, right, top, low) = (width, 0, height, 0)
        for y in 0..<height {
            for x in 0..<width where Int(base[y * row + x]) == label {
                (left, right, top, low) = (min(left, x), max(right, x + 1), min(top, y), max(low, y + 1))
            }
        }
        let box = CGRect(
            x: CGFloat(left) / CGFloat(width), y: CGFloat(top) / CGFloat(height),
            width: CGFloat(right - left) / CGFloat(width), height: CGFloat(low - top) / CGFloat(height)
        )
        return (label, edge[label] > (width + height) / 50, box)
    }

    private static func data(of image: CGImage, as type: UTType, quality: Double = 1) -> Data? {
        let data = NSMutableData()
        guard let destination = CGImageDestinationCreateWithData(data, type.identifier as CFString, 1, nil) else { return nil }
        CGImageDestinationAddImage(destination, image, [kCGImageDestinationLossyCompressionQuality: quality] as CFDictionary)
        return CGImageDestinationFinalize(destination) ? data as Data : nil
    }
}
