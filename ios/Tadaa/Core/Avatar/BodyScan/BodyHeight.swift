import CoreGraphics
import CoreVideo
import simd

/// Works out body height from one photo: ARKit knows where the floor is, the outline shows feet and head.
nonisolated enum BodyHeight {

    /// Centimetres.
    static func estimate(photo: BodyPhoto, silhouette: BodySilhouette, pose: BodyPose) throws -> Double {
        let camera = SIMD3<Double>(xyz(photo.cameraTransform.columns.3))
        let floor = Double(photo.floorHeight)

        // Where the line of sight to the feet hits the floor.
        let toFeet = direction(to: silhouette.bottom, in: photo)
        guard toFeet.y < -0.001 else { throw BodyScanError.implausibleHeight }
        let feet = camera + toFeet * ((floor - camera.y) / toFeet.y)

        // How high the line of sight to the head is when it reaches the body.
        let ground = SIMD3<Double>(feet.x - camera.x, 0, feet.z - camera.z)
        let distance = simd_length(ground)
        guard distance > 0.5, distance < 10 else { throw BodyScanError.implausibleHeight }
        let toHead = direction(to: silhouette.top, in: photo)
        let forward = simd_dot(toHead, ground / distance)
        guard forward > 0.001 else { throw BodyScanError.implausibleHeight }
        let head = camera + toHead * ((distance + pose.feetToBody) / forward)

        let height = (head.y - floor) * 100
        guard (120...220).contains(height) else { throw BodyScanError.implausibleHeight }
        return height
    }

    /// Line of sight through a point of the upright photo, in ARKit's world.
    private static func direction(to point: CGPoint, in photo: BodyPhoto) -> SIMD3<Double> {
        // Upright → sensor: the phone is held upright, the sensor image lies on its side.
        let sensorWidth = Double(CVPixelBufferGetWidth(photo.pixelBuffer))
        let sensorHeight = Double(CVPixelBufferGetHeight(photo.pixelBuffer))
        let x = point.y * sensorWidth
        let y = (1 - point.x) * sensorHeight

        let lens = photo.intrinsics
        let ray = SIMD3<Double>(
            (x - Double(lens.columns.2.x)) / Double(lens.columns.0.x),
            -(y - Double(lens.columns.2.y)) / Double(lens.columns.1.y),
            -1
        )
        let world = photo.cameraTransform.columns
        return SIMD3<Double>(xyz(world.0)) * ray.x
            + SIMD3<Double>(xyz(world.1)) * ray.y
            + SIMD3<Double>(xyz(world.2)) * ray.z
    }

    private static func xyz(_ column: SIMD4<Float>) -> SIMD3<Float> {
        SIMD3(column.x, column.y, column.z)
    }
}
