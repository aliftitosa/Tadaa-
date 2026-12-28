import ARKit
import AVFoundation

/// Front camera through ARKit. It knows how far away the face is, which gives every photo a real-world scale:
/// a small person nearby and a tall person further away no longer look the same.
final class BodyCamera: NSObject {

    private let session = ARSession()
    /// Depth arrives less often than images; the last one still fits somebody who stands still.
    private var lastDepth: AVDepthData?

    static var isSupported: Bool { ARFaceTrackingConfiguration.isSupported }

    func start() {
        let configuration = ARFaceTrackingConfiguration()
        configuration.worldAlignment = .gravity
        configuration.isLightEstimationEnabled = false
        lastDepth = nil
        session.delegate = self
        session.run(configuration, options: [.resetTracking, .removeExistingAnchors])
    }

    func stop() {
        session.pause()
    }

    var frame: BodyCameraFrame? {
        guard let frame = session.currentFrame else { return nil }
        if let depth = frame.capturedDepthData { lastDepth = depth }
        return BodyCameraFrame(
            pixelBuffer: frame.capturedImage,
            timestamp: frame.timestamp,
            transform: frame.camera.transform,
            intrinsics: frame.camera.intrinsics,
            eyeDistance: eyeDistance(in: frame),
            eyes: eyes(in: frame),
            depth: lastDepth
        )
    }

    /// Metres between the phone and the eyes, measured along the ground. `nil` while no face is in view.
    private func eyeDistance(in frame: ARFrame) -> Double? {
        let eyes = self.eyes(in: frame)
        guard eyes.count == 2 else { return nil }
        let (left, right) = (eyes[0], eyes[1])
        let camera = frame.camera.transform.columns.3
        return Double(hypot((left.x + right.x) / 2 - camera.x, (left.z + right.z) / 2 - camera.z))
    }

    private func eyes(in frame: ARFrame) -> [SIMD3<Float>] {
        guard let face = frame.anchors.lazy.compactMap({ $0 as? ARFaceAnchor }).first(where: { $0.isTracked }) else {
            return []
        }
        return [face.leftEyeTransform, face.rightEyeTransform].map { eye in
            let position = (face.transform * eye).columns.3
            return SIMD3(position.x, position.y, position.z)
        }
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
