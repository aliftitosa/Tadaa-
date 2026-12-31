import ARKit
import CoreImage
import Foundation
import simd

/// F9 – back camera through ARKit. It knows where the floor is, so a photo of something on the floor can be straightened
/// as if it was taken from exactly above, with a known number of metres per pixel. No ruler, no LiDAR needed.
final class FloorCamera {

    enum Aim {
        case searching, tilted, tooLow, ready
    }

    private let session = ARSession()
    private let context = CIContext()

    static var isSupported: Bool { ARWorldTrackingConfiguration.isSupported }

    func start() {
        let configuration = ARWorldTrackingConfiguration()
        configuration.planeDetection = .horizontal
        if let format = ARWorldTrackingConfiguration.recommendedVideoFormatForHighResolutionFrameCapturing {
            configuration.videoFormat = format
        }
        session.run(configuration, options: [.resetTracking, .removeExistingAnchors])
    }

    func stop() {
        session.pause()
    }

    /// The live picture, upright and small.
    var preview: CGImage? {
        guard let frame = session.currentFrame else { return nil }
        let image = CIImage(cvPixelBuffer: frame.capturedImage).oriented(.right)
        let small = image.transformed(by: CGAffineTransform(scaleX: 0.4, y: 0.4))
        return context.createCGImage(small, from: small.extent)
    }

    var aim: Aim {
        guard let frame = session.currentFrame, case .normal = frame.camera.trackingState, let patch = patch(in: frame) else { return .searching }
        // The camera looks along its -z. From exactly above that is straight down.
        let down = simd_dot(-direction(frame.camera.transform.columns.2), [0, -1, 0])
        if down < cos(14 * .pi / 180) { return .tilted }
        return min(patch.width, patch.height) < 0.75 ? .tooLow : .ready
    }

    /// A photo of the floor from exactly above, `FlatPhoto.scale` metres per pixel.
    func capture() async throws -> CGImage {
        let frame: ARFrame
        do {
            frame = try await session.captureHighResolutionFrame()
        } catch {
            guard let current = session.currentFrame else { throw ItemScanError.camera }
            frame = current
        }
        guard let patch = patch(in: frame) else { throw ItemScanError.noFloor }
        guard patch.width > 0.5, patch.height > 0.5 else { throw ItemScanError.tooSmall }

        let photo = CIImage(cvPixelBuffer: frame.capturedImage)
        func corner(_ x: Float, _ y: Float) -> CIVector {
            let across: SIMD3<Float> = patch.right * (x * patch.width / 2)
            let along: SIMD3<Float> = patch.up * (y * patch.height / 2)
            let spot = frame.camera.projectPoint(patch.centre + across + along, orientation: .landscapeRight, viewportSize: photo.extent.size)
            return CIVector(x: spot.x, y: photo.extent.height - spot.y)         // Core Image counts from the bottom
        }
        let straight = photo.applyingFilter("CIPerspectiveCorrection", parameters: [
            "inputTopLeft": corner(-1, 1), "inputTopRight": corner(1, 1),
            "inputBottomRight": corner(1, -1), "inputBottomLeft": corner(-1, -1),
        ])
        let size = CGSize(
            width: (Double(patch.width) / FlatPhoto.scale).rounded(), height: (Double(patch.height) / FlatPhoto.scale).rounded()
        )
        let scaled = straight
            .transformed(by: CGAffineTransform(translationX: -straight.extent.minX, y: -straight.extent.minY))
            .transformed(by: CGAffineTransform(scaleX: size.width / straight.extent.width, y: size.height / straight.extent.height))
        guard let image = context.createCGImage(
            scaled, from: CGRect(origin: .zero, size: size), format: .RGBA8, colorSpace: CGColorSpace(name: CGColorSpace.sRGB)
        ) else { throw ItemScanError.camera }
        return image
    }

    // MARK: The part of the floor that is in the picture

    /// A rectangle on the floor, seen by the whole camera image. Metres.
    private struct Patch {
        let centre: SIMD3<Float>
        let right: SIMD3<Float>
        let up: SIMD3<Float>
        let width: Float
        let height: Float
    }

    private func patch(in frame: ARFrame) -> Patch? {
        let camera = frame.camera.transform
        let eye = direction(camera.columns.3)
        // The largest floor below the phone: a table or a bed is a plane too, so the one in the middle of the picture counts.
        let ahead = -direction(camera.columns.2)
        let query = ARRaycastQuery(origin: eye, direction: ahead, allowing: .estimatedPlane, alignment: .horizontal)
        guard let hit = session.raycast(query).first else { return nil }
        let floor = direction(hit.worldTransform.columns.3).y

        // Portrait: the top of the screen is the camera's -x, the right side its +y.
        func flat(_ way: SIMD3<Float>) -> SIMD3<Float> { simd_normalize([way.x, 0, way.z]) }
        let up = flat(-direction(camera.columns.0))
        let right = simd_cross(up, [0, 1, 0])
        let centre = direction(hit.worldTransform.columns.3)

        let size = frame.camera.imageResolution
        let lens = frame.camera.intrinsics
        let corners: [CGPoint] = [
            .zero, CGPoint(x: size.width, y: 0), CGPoint(x: size.width, y: size.height), CGPoint(x: 0, y: size.height),
        ]
        let spots = corners.compactMap { corner -> SIMD2<Float>? in
            // Pixels count down, the camera's y counts up.
            let x = (Float(corner.x) - lens.columns.2.x) / lens.columns.0.x
            let y = (Float(corner.y) - lens.columns.2.y) / lens.columns.1.y
            let ray = SIMD4<Float>(x, -y, -1, 0)
            let way = direction(camera * ray)
            guard way.y < -0.2 else { return nil }
            let point = eye + way * ((floor - eye.y) / way.y) - centre
            return [simd_dot(point, right), simd_dot(point, up)]
        }
        guard spots.count == 4 else { return nil }
        return Patch(
            centre: centre, right: right, up: up,
            width: 2 * (spots.map { abs($0.x) }.min() ?? 0), height: 2 * (spots.map { abs($0.y) }.min() ?? 0)
        )
    }

    private func direction(_ column: SIMD4<Float>) -> SIMD3<Float> { [column.x, column.y, column.z] }
}
