import CoreGraphics
import Foundation

/// Body height from one photo of the front: how far the top of the head is above the floor.
nonisolated enum BodyHeight {

    /// The top of the head is a little further away than the eyes (metres).
    private static let eyesToCrown = 0.08

    /// Centimetres. `eyeDistance` is ARKit's guess, used when the TrueDepth sensor has no answer.
    static func estimate(photo: BodyPhoto, silhouette: BodySilhouette, eyeDistance: Double) throws -> Double {
        let eyes = measuredEyeDistance(in: photo, guess: eyeDistance) ?? eyeDistance
        let head = level(of: photo.direction(to: silhouette.top), at: eyes + eyesToCrown)

        // Best first: the floor itself, then the tip of the feet, then feet that are as far away as the eyes.
        let floor = floorLevel(in: photo, below: silhouette)
        let feet = photo.measuredDistances(at: [silhouette.bottom])[0]
            .map { level(of: photo.direction(to: silhouette.bottom), at: $0) }
        let guess = level(of: photo.direction(to: silhouette.bottom), at: eyes)
        let ground = floor ?? feet ?? guess

        let height = (head - ground) * 100
        #if DEBUG
        // Numbers only, and only in the Xcode console.
        func text(_ metres: Double?) -> String {
            metres.map { $0.formatted(.number.precision(.fractionLength(3))) } ?? "-"
        }
        print("[BodyHeight] eyes: ARKit \(text(eyeDistance)) m, used \(text(eyes)) m | head \(text(head)) m above the phone")
        print("[BodyHeight] phone above floor: from floor \(text(floor.map { -$0 })) m, from feet \(text(feet.map { -$0 })) m, guess \(text(-guess)) m")
        print("[BodyHeight] feet at \(silhouette.bottom.y), head at \(silhouette.top.y) | lens: \(photo.lensReport)")
        print("[BodyHeight] result \(text(height)) cm")
        #endif
        guard (120...220).contains(height) else { throw BodyScanError.implausibleHeight }
        return height
    }

    private static func measuredEyeDistance(in photo: BodyPhoto, guess: Double) -> Double? {
        let eyes = BodyOutliner.eyes(in: photo.image)
        guard eyes.count == 2 else { return nil }
        let middle = CGPoint(x: (eyes[0].x + eyes[1].x) / 2, y: (eyes[0].y + eyes[1].y) / 2)
        guard let measured = photo.measuredDistances(at: [middle])[0], abs(measured / guess - 1) < 0.2 else { return nil }
        return measured
    }

    /// Height of the floor relative to the phone, from the strip of floor in front of the feet.
    /// Many readings together are steadier than one, and it does not matter how somebody stands.
    private static func floorLevel(in photo: BodyPhoto, below silhouette: BodySilhouette) -> Double? {
        var points: [CGPoint] = []
        for y in stride(from: Double(silhouette.bottom.y) + 0.005, to: 0.985, by: 0.01) {
            for x in stride(from: 0.1, through: 0.9, by: 0.1) {
                points.append(CGPoint(x: x, y: y))
            }
        }
        let levels = zip(points, photo.measuredDistances(at: points))
            .compactMap { point, distance in distance.map { level(of: photo.direction(to: point), at: $0) } }
            .filter { $0 < -0.2 }       // closer to the phone's own height is the table it stands on
            .sorted()
        guard levels.count >= 12 else { return nil }
        let spread = levels[levels.count * 3 / 4] - levels[levels.count / 4]
        return spread < 0.06 ? levels[levels.count / 2] : nil
    }

    /// How far above the phone a line of sight is after `distance` metres along the ground.
    private static func level(of direction: SIMD3<Double>, at distance: Double) -> Double {
        direction.y * distance / hypot(direction.x, direction.z)
    }
}
