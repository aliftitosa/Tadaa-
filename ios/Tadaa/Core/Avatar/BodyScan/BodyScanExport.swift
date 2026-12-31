#if DEBUG
import CoreGraphics
import CoreVideo
import Foundation
import ImageIO
import UniformTypeIdentifiers
import Vision

/// One body photo with everything the small outline leaves out: the full mask, the distances and the joints.
nonisolated struct BodyShot: @unchecked Sendable {
    let image: CGImage
    /// A grey PNG: how surely every pixel is the person.
    let mask: Data
    let depth: DepthPicture
    /// By the names of `ml/scripts/shape.py`: x and y in the upright photo, 0...1 from the top left, and how sure Vision is.
    let joints: [String: [Double]]

    init?(_ photo: BodyPhoto) {
        guard let depth = photo.depthPicture(), let mask = Self.mask(of: photo.image) else { return nil }
        image = photo.image
        self.depth = depth
        self.mask = mask
        joints = Self.joints(in: photo.image)
    }

    private static func mask(of image: CGImage) -> Data? {
        let request = VNGeneratePersonSegmentationRequest()
        request.qualityLevel = .accurate
        request.outputPixelFormat = kCVPixelFormatType_OneComponent8
        try? VNImageRequestHandler(cgImage: image, orientation: .up).perform([request])
        guard let buffer = request.results?.first?.pixelBuffer else { return nil }
        CVPixelBufferLockBaseAddress(buffer, .readOnly)
        defer { CVPixelBufferUnlockBaseAddress(buffer, .readOnly) }
        guard let base = CVPixelBufferGetBaseAddress(buffer) else { return nil }
        let (width, height) = (CVPixelBufferGetWidth(buffer), CVPixelBufferGetHeight(buffer))
        let bytesPerRow = CVPixelBufferGetBytesPerRow(buffer)
        guard let provider = CGDataProvider(data: Data(bytes: base, count: bytesPerRow * height) as CFData),
              let picture = CGImage(
                  width: width, height: height, bitsPerComponent: 8, bitsPerPixel: 8, bytesPerRow: bytesPerRow,
                  space: CGColorSpaceCreateDeviceGray(), bitmapInfo: CGBitmapInfo(rawValue: CGImageAlphaInfo.none.rawValue),
                  provider: provider, decode: nil, shouldInterpolate: false, intent: .defaultIntent
              )
        else { return nil }
        let data = NSMutableData()
        guard let destination = CGImageDestinationCreateWithData(data, UTType.png.identifier as CFString, 1, nil) else { return nil }
        CGImageDestinationAddImage(destination, picture, nil)
        return CGImageDestinationFinalize(destination) ? data as Data : nil
    }

    private static func joints(in image: CGImage) -> [String: [Double]] {
        let request = VNDetectHumanBodyPoseRequest()
        try? VNImageRequestHandler(cgImage: image, orientation: .up).perform([request])
        guard let person = request.results?.first else { return [:] }
        let names: [(String, VNHumanBodyPoseObservation.JointName)] = [
            ("leftShoulder", .leftShoulder), ("leftElbow", .leftElbow), ("leftWrist", .leftWrist),
            ("leftHip", .leftHip), ("leftKnee", .leftKnee), ("leftAnkle", .leftAnkle),
            ("rightShoulder", .rightShoulder), ("rightElbow", .rightElbow), ("rightWrist", .rightWrist),
            ("rightHip", .rightHip), ("rightKnee", .rightKnee), ("rightAnkle", .rightAnkle),
            ("leftEar", .leftEar), ("rightEar", .rightEar), ("nose", .nose),
        ]
        var found: [String: [Double]] = [:]
        for (name, joint) in names {
            guard let point = try? person.recognizedPoint(joint), point.confidence > 0 else { continue }
            found[name] = [Double(point.x), 1 - Double(point.y), Double(point.confidence)]      // Vision counts from the bottom
        }
        return found
    }
}

/// Development only: the developer's own body photos as a file for `ml/notebooks/avatar/22_bentuk_badan.ipynb`.
/// Not part of release builds; there a body photo never leaves memory.
nonisolated struct BodyScanExport: Encodable, Sendable {
    nonisolated struct Shot: Encodable, Sendable {
        let photo: Data
        let mask: Data
        let depth: Data
        let depthSize: [Int]
        let camera: [Double]
        let rays: [[Double]]
        let joints: [String: [Double]]
    }

    /// Centimetres.
    let height: Double
    let shots: [String: Shot]

    init(shots: [BodyPose: BodyShot], height: Double) {
        self.height = height
        var all: [String: Shot] = [:]
        for (pose, shot) in shots {
            guard let photo = FaceScanExport.jpeg(shot.image) else { continue }
            all[String(describing: pose)] = Shot(
                photo: photo, mask: shot.mask, depth: shot.depth.values.withUnsafeBytes { Data($0) },
                depthSize: [shot.depth.height, shot.depth.width],
                camera: [shot.depth.camera.x, shot.depth.camera.y, shot.depth.camera.z],
                rays: shot.depth.rays.map { [$0.x, $0.y, $0.z] }, joints: shot.joints
            )
        }
        self.shots = all
    }

    /// Off the main actor: turning four photos into text takes a moment.
    @concurrent
    static func write(_ shots: [BodyPose: BodyShot], height: Double) async -> URL? {
        guard shots.count == BodyPose.allCases.count else { return nil }
        let url = FileManager.default.temporaryDirectory.appending(path: "badan.json")
        guard let data = try? JSONEncoder().encode(BodyScanExport(shots: shots, height: height)),
              (try? data.write(to: url, options: [.atomic, .completeFileProtection])) != nil
        else { return nil }
        return url
    }
}
#endif
