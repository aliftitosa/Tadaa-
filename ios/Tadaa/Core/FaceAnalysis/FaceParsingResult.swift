import CoreImage
import Foundation

/// Class probabilities on the aligned crop.
nonisolated struct FaceParsingResult: Sendable {
    /// Crop side in pixels.
    let size: Int
    /// `FaceClass.allCases.count` planes of `size × size`, row 0 = top of the crop.
    let probabilities: [Float]

    /// Soft mask of one class in crop space, as a grayscale `CIImage` (values 0…1).
    func mask(_ faceClass: FaceClass) -> CIImage {
        let plane = size * size
        let start = faceClass.rawValue * plane
        let data = probabilities[start ..< start + plane].withUnsafeBufferPointer { Data(buffer: $0) }
        return CIImage(
            bitmapData: data,
            bytesPerRow: size * MemoryLayout<Float>.size,
            size: CGSize(width: size, height: size),
            format: .Lf,
            colorSpace: nil
        )
    }
}
