import CoreGraphics
import CoreVideo
import Foundation
import ImageIO
import simd

/// The face as ARKit sees it in one camera frame: 1220 points that always sit on the same spots of a face.
nonisolated struct FaceReading: Sendable {
    /// Metres, seen from the middle of the head, with the expression taken out.
    let points: [SIMD3<Float>]
    /// The same points in ARKit's world, exactly as they are in the image.
    let worldPoints: [SIMD3<Float>]
    /// Degrees the head is turned away from the phone, sideways. The two sides have opposite signs.
    let turn: Double
    /// Degrees away from looking straight at the phone, in any direction.
    let offAxis: Double
    /// Degrees the nose points above (positive) or below the phone.
    let nod: Double
    /// Mouth closed and eyes open.
    let isCalm: Bool
    let areEyesClosed: Bool
    /// Where the head is in ARKit's world.
    let transform: simd_float4x4
}

/// One look at the head: the whole photo, with hair, ears and neck.
nonisolated struct FaceShot: @unchecked Sendable {
    let image: CGImage
    /// Where every point is in `image`, 0...1 from the top left. Empty when ARKit had lost the face.
    let imagePoints: [CGPoint]
    let points: [SIMD3<Float>]
    /// Degrees, see `FaceReading.turn`; the last known turn when ARKit had lost the face.
    let turn: Double
    /// Where the head was; the last known place when ARKit had lost the face.
    let transform: simd_float4x4
    /// Distances from the TrueDepth sensor: the real shape of the head, not only of the face.
    let depth: DepthPicture?

    init?(photo: BodyPhoto, pose: FacePose, lastSeen: FaceReading?) {
        guard let known = photo.frame.face ?? lastSeen else { return nil }
        image = photo.image
        imagePoints = photo.facePoints ?? []
        points = photo.frame.face?.points ?? []
        turn = pose == .behind ? pose.turn : known.turn
        transform = known.transform
        depth = photo.depthPicture()
    }

    /// The back of the head, from the body photo taken a few steps away. No face, so ARKit does not know where it is.
    init(back photo: BodyPhoto) {
        image = photo.image
        imagePoints = []
        points = []
        turn = 180
        transform = matrix_identity_float4x4
        depth = photo.depthPicture()
    }
}

/// The head from the front and from both sides. Lives in memory only and is never saved.
nonisolated struct FaceScan: Sendable {
    let shots: [FacePose: FaceShot]
    /// The shape of the face in metres; the average of a few looks is steadier than one.
    let points: [SIMD3<Float>]
    /// Taken later than the rest, during the body scan.
    var back: FaceShot?

    init?(shots: [FacePose: FaceShot]) {
        guard let front = shots[.front], !front.points.isEmpty else { return nil }
        // Turned far away, ARKit guesses half of the face.
        let all = shots.filter { !$0.key.isBlind }.values.map { $0.points }.filter { $0.count == front.points.count }
        self.shots = shots
        points = front.points.indices.map { index in
            all.reduce(SIMD3<Float>()) { $0 + $1[index] } / Float(all.count)
        }
    }
}

/// An upright picture of distances along the lens.
nonisolated struct DepthPicture: Sendable {
    let width: Int
    let height: Int
    /// Row by row from the top left, in tenths of a millimetre; 0 means unknown.
    let values: [UInt16]
    /// Where the lens is in ARKit's world.
    let camera: SIMD3<Double>
    /// Line of sight through the top left, top right and bottom left corner of the picture, for one metre of depth.
    let rays: [SIMD3<Double>]
}

extension BodyPhoto {
    /// Every point of the face in the upright image, 0...1. `nil` without a face.
    nonisolated var facePoints: [CGPoint]? {
        guard let face = frame.face else { return nil }
        let places = face.worldPoints.compactMap { imagePoint(of: $0) }
        return places.count == face.worldPoints.count && !places.isEmpty ? places : nil
    }

    nonisolated var faceBox: CGRect? {
        guard let places = facePoints, let first = places.first else { return nil }
        var (low, high) = (first, first)
        for place in places {
            low = CGPoint(x: min(low.x, place.x), y: min(low.y, place.y))
            high = CGPoint(x: max(high.x, place.x), y: max(high.y, place.y))
        }
        return CGRect(x: low.x, y: low.y, width: high.x - low.x, height: high.y - low.y)
    }

    /// Where a point of ARKit's world is in the upright image, 0...1 from the top left. The reverse of `direction(to:)`.
    nonisolated func imagePoint(of world: SIMD3<Float>) -> CGPoint? {
        let seen = frame.transform.inverse * SIMD4<Float>(world.x, world.y, world.z, 1)
        guard seen.z < 0 else { return nil }
        let lens = frame.intrinsics
        let x = lens.columns.2.x + lens.columns.0.x * seen.x / -seen.z
        let y = lens.columns.2.y - lens.columns.1.y * seen.y / -seen.z
        let sensor = CGPoint(
            x: CGFloat(x) / CGFloat(CVPixelBufferGetWidth(frame.pixelBuffer)),
            y: CGFloat(y) / CGFloat(CVPixelBufferGetHeight(frame.pixelBuffer))
        )
        return switch frame.orientation {
        case .right: CGPoint(x: 1 - sensor.y, y: sensor.x)
        case .left: CGPoint(x: sensor.y, y: 1 - sensor.x)
        case .down: CGPoint(x: 1 - sensor.x, y: 1 - sensor.y)
        default: sensor
        }
    }
}
