import CoreGraphics
import Foundation
import Vision

/// Skin and hair colour, read from the front photo.
nonisolated struct BodyColors: Sendable {
    let skin: AvatarColor?
    let hair: AvatarColor?

    init(skin: AvatarColor?, hair: AvatarColor?) {
        self.skin = skin
        self.hair = hair
    }

    /// `headTop` runs from 0 at the top of the image to 1 at the bottom.
    init(image: CGImage, headTop: Double) {
        let request = VNDetectFaceLandmarksRequest()
        try? VNImageRequestHandler(cgImage: image, orientation: .up).perform([request])
        let size = CGSize(width: image.width, height: image.height)
        guard let face = request.results?.max(by: { $0.boundingBox.width < $1.boundingBox.width }),
              let left = face.landmarks?.leftPupil?.pointsInImage(imageSize: size).first,
              let right = face.landmarks?.rightPupil?.pointsInImage(imageSize: size).first,
              let lips = face.landmarks?.outerLips?.pointsInImage(imageSize: size), !lips.isEmpty
        else {
            skin = nil
            hair = nil
            return
        }
        // Vision counts from the bottom, images from the top.
        func flipped(_ point: CGPoint) -> CGPoint { CGPoint(x: point.x, y: size.height - point.y) }
        let (first, second) = (flipped(left), flipped(right))
        let count = CGFloat(lips.count)
        let mouth = flipped(CGPoint(
            x: lips.reduce(0) { $0 + $1.x } / count, y: lips.reduce(0) { $0 + $1.y } / count
        ))
        let middle = CGPoint(x: (first.x + second.x) / 2, y: (first.y + second.y) / 2)
        let gap = hypot(first.x - second.x, first.y - second.y)

        // Cheeks: below each eye, a bit further out than the pupil.
        let cheeks = [first, second].flatMap { eye in
            Self.pixels(
                around: CGPoint(x: eye.x + (eye.x - middle.x) * 0.15, y: eye.y + (mouth.y - middle.y) * 0.55),
                radius: gap * 0.12, in: image
            )
        }
        // Hair: between the top of the head and the forehead.
        let top = headTop * size.height
        let crown = Self.pixels(around: CGPoint(x: middle.x, y: top + (middle.y - top) * 0.18), radius: gap * 0.25, in: image)

        skin = Self.typical(cheeks, brightness: 0.12...0.97)
        hair = Self.typical(crown, brightness: 0...0.95)
    }

    /// The middle value of each channel, so a few shiny or shaded pixels do not matter.
    private static func typical(_ pixels: [SIMD3<Double>], brightness: ClosedRange<Double>) -> AvatarColor? {
        guard pixels.count >= 9 else { return nil }
        func middle(_ channel: (SIMD3<Double>) -> Double) -> Double {
            pixels.map(channel).sorted()[pixels.count / 2]
        }
        let color = AvatarColor(red: middle { $0.x }, green: middle { $0.y }, blue: middle { $0.z })
        let light = 0.3 * color.red + 0.59 * color.green + 0.11 * color.blue
        return brightness.contains(light) ? color : nil
    }

    private static func pixels(around center: CGPoint, radius: Double, in image: CGImage) -> [SIMD3<Double>] {
        let side = max(3, Int(radius * 2))
        let area = CGRect(x: Int(center.x) - side / 2, y: Int(center.y) - side / 2, width: side, height: side)
            .intersection(CGRect(x: 0, y: 0, width: image.width, height: image.height))
        guard !area.isEmpty, let crop = image.cropping(to: area), let space = CGColorSpace(name: CGColorSpace.sRGB) else { return [] }

        var bytes = [UInt8](repeating: 0, count: crop.width * crop.height * 4)
        let isDrawn = bytes.withUnsafeMutableBytes { buffer in
            guard let context = CGContext(
                data: buffer.baseAddress, width: crop.width, height: crop.height, bitsPerComponent: 8,
                bytesPerRow: crop.width * 4, space: space, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue
            ) else { return false }
            context.draw(crop, in: CGRect(x: 0, y: 0, width: crop.width, height: crop.height))
            return true
        }
        guard isDrawn else { return [] }
        return stride(from: 0, to: bytes.count, by: 4).map {
            SIMD3(Double(bytes[$0]), Double(bytes[$0 + 1]), Double(bytes[$0 + 2])) / 255
        }
    }
}
