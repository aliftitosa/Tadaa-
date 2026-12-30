import ARKit
import AVFoundation
import simd

/// Front camera through ARKit. It knows how far away the face is, which gives every photo a real-world scale:
/// a small person nearby and a tall person further away no longer look the same.
final class BodyCamera: NSObject {

    private let session = ARSession()
    /// Depth arrives less often than images; the last one still fits somebody who stands still.
    private var lastDepth: AVDepthData?
    /// The face mesh is only worked out while the face is being scanned.
    var readsFace = false
    /// Whether the place of the phone is known while it moves, not only the way it points.
    private(set) var followsPhone = false

    static var isSupported: Bool { ARFaceTrackingConfiguration.isSupported }

    /// `followsPhone` is for the head, where the phone is carried around it. For the body the phone stands still, often
    /// with its back against a wall, and the back camera would see nothing.
    func start(followsPhone wanted: Bool) {
        let configuration = ARFaceTrackingConfiguration()
        followsPhone = wanted && ARFaceTrackingConfiguration.supportsWorldTracking
        configuration.isWorldTrackingEnabled = followsPhone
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
            depth: lastDepth,
            face: readsFace ? face(in: frame) : nil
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

    private func trackedFace(in frame: ARFrame) -> ARFaceAnchor? {
        frame.anchors.lazy.compactMap { $0 as? ARFaceAnchor }.first { $0.isTracked }
    }

    private func eyes(in frame: ARFrame) -> [SIMD3<Float>] {
        guard let face = trackedFace(in: frame) else { return [] }
        return [face.leftEyeTransform, face.rightEyeTransform].map { eye in
            let position = (face.transform * eye).columns.3
            return SIMD3(position.x, position.y, position.z)
        }
    }

    private func face(in frame: ARFrame) -> FaceReading? {
        guard let face = trackedFace(in: frame), let calm = Self.calmFace,
              // The average face with this expression; what differs from the calm one is the expression.
              let posed = ARFaceGeometry(blendShapes: face.blendShapes)?.vertices
        else { return nil }
        let vertices = face.geometry.vertices
        guard vertices.count == posed.count, vertices.count == calm.count else { return nil }

        let nose = face.transform.columns.2         // out of the face
        let toPhone = simd_normalize(frame.camera.transform.columns.3 - face.transform.columns.3)
        // Seen from above: how far the nose is turned away from the phone.
        let turn = atan2(toPhone.z * nose.x - toPhone.x * nose.z, toPhone.x * nose.x + toPhone.z * nose.z)
        let offAxis = acos(min(1, max(-1, simd_dot(nose, toPhone))))

        let nod = asin(min(1, max(-1, nose.y))) - asin(min(1, max(-1, toPhone.y)))

        func strength(_ part: ARFaceAnchor.BlendShapeLocation) -> Float { face.blendShapes[part]?.floatValue ?? 0 }
        return FaceReading(
            points: vertices.indices.map { vertices[$0] - (posed[$0] - calm[$0]) },
            worldPoints: vertices.map { vertex in
                let place = face.transform * SIMD4<Float>(vertex.x, vertex.y, vertex.z, 1)
                return SIMD3<Float>(place.x, place.y, place.z)
            },
            turn: Double(turn) * 180 / .pi,
            offAxis: Double(offAxis) * 180 / .pi,
            nod: Double(nod) * 180 / .pi,
            isCalm: strength(.jawOpen) < 0.2 && strength(.eyeBlinkLeft) < 0.4 && strength(.eyeBlinkRight) < 0.4,
            areEyesClosed: strength(.eyeBlinkLeft) > 0.55 && strength(.eyeBlinkRight) > 0.55,
            transform: face.transform
        )
    }

    private static let calmFace = ARFaceGeometry(blendShapes: [:])?.vertices
}

extension BodyCamera: ARSessionDelegate {
    nonisolated func session(_ session: ARSession, didFailWithError error: any Error) {
        print("Body camera failed: \(error)")
    }

    nonisolated func sessionWasInterrupted(_ session: ARSession) {
        print("Body camera interrupted: another camera session may be running")
    }
}
