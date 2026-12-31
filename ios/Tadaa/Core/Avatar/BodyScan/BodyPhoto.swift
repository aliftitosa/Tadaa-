import AVFoundation
import CoreGraphics
import CoreImage
import CoreVideo
import Foundation
import ImageIO
import simd

/// One frame as ARKit delivers it. The buffer is only read, so sending it is safe.
nonisolated struct BodyCameraFrame: @unchecked Sendable {
    let pixelBuffer: CVPixelBuffer
    let timestamp: Double
    let transform: simd_float4x4
    let intrinsics: simd_float3x3
    let eyeDistance: Double?
    /// Left and right eye in ARKit's world, in metres.
    let eyes: [SIMD3<Float>]
    /// Distances measured by the TrueDepth sensor, for the same view as the image. `nil` on phones without one.
    let depth: AVDepthData?
    /// Only while the face is being scanned.
    let face: FaceReading?

    /// The sensor image can lie on its side. Gravity tells which way is up, whatever the iPhone model.
    var orientation: CGImagePropertyOrientation {
        let sensorRight = transform.columns.0.y
        let sensorUp = transform.columns.1.y
        if abs(sensorRight) > abs(sensorUp) { return sensorRight < 0 ? .right : .left }
        return sensorUp > 0 ? .up : .down
    }
}

/// The same frame, turned upright. Lives in memory only and is never saved.
nonisolated struct BodyPhoto: @unchecked Sendable {
    let image: CGImage
    let frame: BodyCameraFrame

    /// From the upright image to the sensor image, both 0...1 from the top left.
    private func sensorPoint(_ point: CGPoint) -> CGPoint {
        switch frame.orientation {
        case .right: CGPoint(x: point.y, y: 1 - point.x)
        case .left: CGPoint(x: 1 - point.y, y: point.x)
        case .down: CGPoint(x: 1 - point.x, y: 1 - point.y)
        default: point
        }
    }

    /// Metres along the ground to whatever is visible at each point, measured by the TrueDepth sensor.
    /// Takes the middle of a small patch, because single readings are noisy at this range.
    func measuredDistances(at points: [CGPoint]) -> [Double?] {
        guard let depth = frame.depth else { return points.map { _ in nil } }
        let map = depth.converting(toDepthDataType: kCVPixelFormatType_DepthFloat32).depthDataMap
        CVPixelBufferLockBaseAddress(map, .readOnly)
        defer { CVPixelBufferUnlockBaseAddress(map, .readOnly) }
        guard let base = CVPixelBufferGetBaseAddress(map) else { return points.map { _ in nil } }
        let width = CVPixelBufferGetWidth(map)
        let height = CVPixelBufferGetHeight(map)
        let bytesPerRow = CVPixelBufferGetBytesPerRow(map)

        return points.map { point in
            let sensor = sensorPoint(point)
            let centerX = Int(Double(sensor.x) * Double(width))
            let centerY = Int(Double(sensor.y) * Double(height))
            var readings: [Float] = []
            for y in max(0, centerY - 4)...max(0, min(height - 1, centerY + 4)) {
                let row = (base + y * bytesPerRow).assumingMemoryBound(to: Float.self)
                for x in max(0, centerX - 4)...max(0, min(width - 1, centerX + 4)) {
                    let reading = row[x]
                    if reading.isFinite, reading > 0.2, reading < 6 { readings.append(reading) }
                }
            }
            guard readings.count >= 20 else { return nil }
            // Depth runs along the lens; `direction` is scaled so that one unit of depth is its length.
            let ray = direction(to: point)
            return Self.straight(Double(readings.sorted()[readings.count / 2])) * hypot(ray.x, ray.z)
        }
    }

    /// The TrueDepth sensor is made for faces nearby and reads too short further away: a fixed amount is missing in one
    /// divided by the distance, so 2 % at arm's length becomes 13 % at two metres. Found with an object of known size and
    /// a person of known height on one iPhone; check it again on other models (`straighten` in `ml/scripts/shape.py`).
    private static let missing = 0.067

    private static func straight(_ metres: Double) -> Double {
        1 / max(1 / metres - missing, 0.05)
    }

    /// The whole depth image, turned upright like the photo.
    func depthPicture() -> DepthPicture? {
        guard let depth = frame.depth else { return nil }
        let map = depth.converting(toDepthDataType: kCVPixelFormatType_DepthFloat32).depthDataMap
        CVPixelBufferLockBaseAddress(map, .readOnly)
        defer { CVPixelBufferUnlockBaseAddress(map, .readOnly) }
        guard let base = CVPixelBufferGetBaseAddress(map) else { return nil }
        let (across, down) = (CVPixelBufferGetWidth(map), CVPixelBufferGetHeight(map))
        let bytesPerRow = CVPixelBufferGetBytesPerRow(map)
        let isTurned = frame.orientation == .right || frame.orientation == .left
        let (width, height) = isTurned ? (down, across) : (across, down)

        var values = [UInt16](repeating: 0, count: width * height)
        for y in 0..<height {
            for x in 0..<width {
                let sensor = sensorPoint(CGPoint(
                    x: (CGFloat(x) + 0.5) / CGFloat(width), y: (CGFloat(y) + 0.5) / CGFloat(height)
                ))
                let column = min(across - 1, max(0, Int(sensor.x * CGFloat(across))))
                let row = min(down - 1, max(0, Int(sensor.y * CGFloat(down))))
                let metres = (base + row * bytesPerRow).assumingMemoryBound(to: Float.self)[column]
                if metres.isFinite, metres > 0.1, metres < 6 { values[y * width + x] = UInt16(metres * 10_000) }
            }
        }
        let place = frame.transform.columns.3
        return DepthPicture(
            width: width, height: height, values: values,
            camera: SIMD3(Double(place.x), Double(place.y), Double(place.z)),
            rays: [CGPoint(x: 0, y: 0), CGPoint(x: 1, y: 0), CGPoint(x: 0, y: 1)].map { direction(to: $0) }
        )
    }

    #if DEBUG
    /// How much the lens bends the picture between its middle and its edge. Numbers near zero mean: a straight picture.
    var lensReport: String {
        func table(_ data: Data?) -> [Float] {
            data?.withUnsafeBytes { Array($0.bindMemory(to: Float.self)) } ?? []
        }
        func text(_ values: [Float]) -> String {
            guard values.count > 4 else { return "none" }
            return [0.25, 0.5, 0.75, 1].map { share in
                values[Int(share * Double(values.count - 1))].formatted(.number.precision(.fractionLength(4)))
            }.joined(separator: " ")
        }
        let lens = frame.depth?.cameraCalibrationData
        return "bend \(text(table(lens?.lensDistortionLookupTable))) | inverse \(text(table(lens?.inverseLensDistortionLookupTable)))"
    }
    #endif

    /// Line of sight through a point of the upright image (0...1 from the top left), with y pointing up.
    func direction(to point: CGPoint) -> SIMD3<Double> {
        let sensor = sensorPoint(point)
        let x = Float(sensor.x) * Float(CVPixelBufferGetWidth(frame.pixelBuffer))
        let y = Float(sensor.y) * Float(CVPixelBufferGetHeight(frame.pixelBuffer))
        let lens = frame.intrinsics
        let ray = SIMD4<Float>(
            (x - lens.columns.2.x) / lens.columns.0.x,
            -(y - lens.columns.2.y) / lens.columns.1.y,
            -1,
            0
        )
        let world = frame.transform * ray
        return SIMD3(Double(world.x), Double(world.y), Double(world.z))
    }
}

/// Turns frames upright, off the main actor.
actor BodyPhotoMaker {

    private let context = CIContext()

    func photo(from frame: BodyCameraFrame) -> BodyPhoto? {
        let upright = CIImage(cvPixelBuffer: frame.pixelBuffer).oriented(frame.orientation)
        return context.createCGImage(upright, from: upright.extent).map { BodyPhoto(image: $0, frame: frame) }
    }
}
