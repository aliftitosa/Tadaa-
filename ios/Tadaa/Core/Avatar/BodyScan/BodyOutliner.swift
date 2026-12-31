import CoreGraphics
import CoreVideo
import Vision

/// Which way somebody looks, as seen in the image.
nonisolated enum BodyFacing: Sendable {
    case left, right, camera
}

/// Finds the person in a camera frame with Apple Vision.
nonisolated enum BodyOutliner {

    static func silhouette(in image: CGImage, isPreview: Bool) throws -> BodySilhouette {
        let request = VNGeneratePersonSegmentationRequest()
        request.qualityLevel = isPreview ? .balanced : .accurate
        request.outputPixelFormat = kCVPixelFormatType_OneComponent8
        try VNImageRequestHandler(cgImage: image, orientation: .up).perform([request])
        guard let mask = request.results?.first?.pixelBuffer else { throw BodyScanError.hint(.noPerson) }

        return try BodySilhouette(
            mask: mask, aspectRatio: Double(image.width) / Double(image.height), gridHeight: isPreview ? 256 : 640
        )
    }

    /// Both eyes in the image, 0...1 from the top left.
    static func eyes(in image: CGImage) -> [CGPoint] {
        let request = VNDetectFaceLandmarksRequest()
        try? VNImageRequestHandler(cgImage: image, orientation: .up).perform([request])
        guard let face = request.results?.max(by: { $0.boundingBox.width < $1.boundingBox.width }),
              let left = face.landmarks?.leftPupil?.normalizedPoints.first,
              let right = face.landmarks?.rightPupil?.normalizedPoints.first
        else { return [] }
        return [left, right].map {
            CGPoint(
                x: face.boundingBox.minX + $0.x * face.boundingBox.width,
                y: 1 - (face.boundingBox.minY + $0.y * face.boundingBox.height)
            )
        }
    }

    /// The nose lies in front of the ears, or else of the neck, when somebody stands sideways. `nil` if Vision is not sure.
    static func facing(in image: CGImage, bodyShare: Double) -> BodyFacing? {
        let request = VNDetectHumanBodyPoseRequest()
        try? VNImageRequestHandler(cgImage: image, orientation: .up).perform([request])
        guard let body = request.results?.first,
              let nose = try? body.recognizedPoint(.nose), nose.confidence > 0.3
        else { return nil }
        // From the front both ears are seen, on either side of the nose. From the side only one, and it is the surest sign.
        let ears = [VNHumanBodyPoseObservation.JointName.leftEar, .rightEar]
            .compactMap { try? body.recognizedPoint($0) }.filter { $0.confidence > 0.3 }
        let neck = (try? body.recognizedPoint(.neck)).flatMap { $0.confidence > 0.3 ? $0 : nil }
        guard let behind = ears.count == 1 ? ears[0] : neck ?? ears.first else { return nil }
        let offset = Double(nose.x - behind.x) * Double(image.width) / (Double(image.height) * max(bodyShare, 0.1))
        if abs(offset) < 0.03 { return .camera }
        return offset > 0 ? .right : .left
    }
}
