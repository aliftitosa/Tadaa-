#if DEBUG
import ARKit
import CoreGraphics
import Foundation
import ImageIO
import UniformTypeIdentifiers

/// Development only: the developer's own face as a file for `ml/notebooks/avatar/13_kepala_utuh.ipynb`.
/// Not part of release builds; there a face never leaves memory.
struct FaceScanExport: Encodable {
    struct Side: Encodable {
        let photo: Data
        let imagePoints: [[Double]]
    }

    /// One look with everything that is needed to put it back in space.
    struct Shot: Encodable {
        let photo: Data
        let imagePoints: [[Double]]
        let turn: Double
        /// Where the head was, column by column.
        let head: [[Float]]
        let depth: Data?
        let depthSize: [Int]
        let camera: [Double]
        let rays: [[Double]]

        init?(_ shot: FaceShot) {
            guard let photo = FaceScanExport.jpeg(shot.image) else { return nil }
            self.photo = photo
            imagePoints = shot.imagePoints.map { [Double($0.x), Double($0.y)] }
            turn = shot.turn
            let place = shot.transform
            head = [place.columns.0, place.columns.1, place.columns.2, place.columns.3].map { [$0.x, $0.y, $0.z, $0.w] }
            depth = shot.depth.map { picture in picture.values.withUnsafeBytes { Data($0) } }
            depthSize = shot.depth.map { [$0.height, $0.width] } ?? []
            camera = shot.depth.map { [$0.camera.x, $0.camera.y, $0.camera.z] } ?? []
            rays = shot.depth?.rays.map { [$0.x, $0.y, $0.z] } ?? []
        }
    }

    let points: [[Float]]
    let imagePoints: [[Double]]
    let photo: Data
    /// The looks from the left and the right.
    let sides: [String: Side]
    /// All looks by the name of their `FacePose`, and `back` from the body scan.
    let shots: [String: Shot]
    /// ARKit's average face, the same for everybody.
    let averagePoints: [[Float]]
    let triangles: [Int]
    let textureCoordinates: [[Float]]

    init?(_ face: FaceScan) {
        guard let average = ARFaceGeometry(blendShapes: [:]), let front = face.shots[.front],
              let photo = Self.jpeg(front.image)
        else { return nil }
        points = face.points.map { [$0.x, $0.y, $0.z] }
        imagePoints = front.imagePoints.map { [Double($0.x), Double($0.y)] }
        var sides: [String: Side] = [:]
        for (name, pose) in [("left", FacePose.left), ("right", FacePose.right)] {
            guard let shot = face.shots[pose], let photo = Self.jpeg(shot.image) else { continue }
            sides[name] = Side(photo: photo, imagePoints: shot.imagePoints.map { [Double($0.x), Double($0.y)] })
        }
        self.sides = sides
        var shots: [String: Shot] = [:]
        for (pose, shot) in face.shots {
            shots[String(describing: pose)] = Shot(shot)
        }
        shots["back"] = face.back.flatMap { Shot($0) }
        self.shots = shots
        self.photo = photo
        averagePoints = average.vertices.map { [$0.x, $0.y, $0.z] }
        triangles = average.triangleIndices.map { Int($0) }
        textureCoordinates = average.textureCoordinates.map { [$0.x, $0.y] }
    }

    func write() -> URL? {
        let url = FileManager.default.temporaryDirectory.appending(path: "muka.json")
        guard let data = try? JSONEncoder().encode(self),
              (try? data.write(to: url, options: [.atomic, .completeFileProtection])) != nil
        else { return nil }
        return url
    }

    nonisolated static func jpeg(_ image: CGImage) -> Data? {
        let data = NSMutableData()
        guard let destination = CGImageDestinationCreateWithData(data, UTType.jpeg.identifier as CFString, 1, nil) else {
            return nil
        }
        CGImageDestinationAddImage(destination, image, [kCGImageDestinationLossyCompressionQuality: 0.95] as CFDictionary)
        return CGImageDestinationFinalize(destination) ? data as Data : nil
    }
}
#endif
