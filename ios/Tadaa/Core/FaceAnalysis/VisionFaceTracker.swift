import CoreGraphics
import CoreVideo
import Vision

/// Apple Vision face landmarks (revision 3, 76 points with pupils). Runs on the Neural Engine/GPU,
/// no third-party dependency. Only ever used from `StudioPipeline`, one frame at a time.
nonisolated final class VisionFaceTracker: FaceTracking, @unchecked Sendable {

    private let request: VNDetectFaceLandmarksRequest = {
        let request = VNDetectFaceLandmarksRequest()
        request.revision = VNDetectFaceLandmarksRequestRevision3
        return request
    }()

    func landmarks(in frame: CameraFrame) throws -> FaceLandmarks? {
        // Frames are already portrait and mirrored by the capture connection, so orientation is `.up`.
        let handler = VNImageRequestHandler(cvPixelBuffer: frame.pixelBuffer, orientation: .up)
        try handler.perform([request])

        guard let face = request.results?.first,
              let landmarks = face.landmarks,
              let all = landmarks.allPoints,
              let leftPupil = landmarks.leftPupil,
              let rightPupil = landmarks.rightPupil else { return nil }

        let size = CGSize(width: CVPixelBufferGetWidth(frame.pixelBuffer), height: CVPixelBufferGetHeight(frame.pixelBuffer))
        // Vision uses a bottom-left origin; the rest of the app uses top-left like Python.
        func topLeft(_ point: CGPoint) -> CGPoint { CGPoint(x: point.x, y: size.height - point.y) }

        guard let left = leftPupil.pointsInImage(imageSize: size).first,
              let right = rightPupil.pointsInImage(imageSize: size).first else { return nil }

        return FaceLandmarks(
            points: all.pointsInImage(imageSize: size).map(topLeft),
            leftEye: topLeft(left),
            rightEye: topLeft(right),
            imageSize: size
        )
    }
}
