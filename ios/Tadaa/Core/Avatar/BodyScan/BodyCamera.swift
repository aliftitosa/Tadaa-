import ARKit

/// Back camera through ARKit, because height needs to know where the floor is.
final class BodyCamera: NSObject {

    private let session = ARSession()

    static var isSupported: Bool { ARWorldTrackingConfiguration.isSupported }

    func start() {
        let configuration = ARWorldTrackingConfiguration()
        configuration.planeDetection = .horizontal
        session.delegate = self
        session.run(configuration, options: [.resetTracking, .removeExistingAnchors])
    }

    func stop() {
        session.pause()
    }

    var previewFrame: BodyPreviewFrame? {
        session.currentFrame.map { BodyPreviewFrame(pixelBuffer: $0.capturedImage, timestamp: $0.timestamp) }
    }

    /// The floor if ARKit recognises it, otherwise the lowest flat surface that is big enough to be one.
    var floorHeight: Float? {
        let planes = (session.currentFrame?.anchors ?? [])
            .compactMap { $0 as? ARPlaneAnchor }
            .filter { $0.alignment == .horizontal }
        let floors = planes.filter { $0.classification == .floor }
        let candidates = floors.isEmpty
            ? planes.filter { $0.planeExtent.width * $0.planeExtent.height > 0.5 }
            : floors
        return candidates.map { $0.transform.columns.3.y }.min()
    }

    func takePhoto() throws -> BodyPhoto {
        guard let floorHeight, let frame = session.currentFrame, case .normal = frame.camera.trackingState else {
            throw BodyScanError.noFloor
        }
        return BodyPhoto(
            pixelBuffer: frame.capturedImage,
            cameraTransform: frame.camera.transform,
            intrinsics: frame.camera.intrinsics,
            floorHeight: floorHeight
        )
    }
}

extension BodyCamera: ARSessionDelegate {
    nonisolated func session(_ session: ARSession, didFailWithError error: any Error) {
        print("Body camera failed: \(error)")
    }

    nonisolated func sessionWasInterrupted(_ session: ARSession) {
        print("Body camera interrupted: another camera session may be running")
    }
}
