import Foundation

/// The body as the cloth meets it, from arms a little away from it to the pose of the avatar.
public struct Wearer: Sendable {
    let faces: [SIMD3<Int32>]
    var poses: [[Point3]]
    /// Name -> place in the first pose.
    let joints: [String: Point3]
    /// "arm_l", "arm_r", "leg_l", "leg_r" -> how much a point belongs to it.
    let share: [String: [Double]]
    /// What trouser legs fall on: "l" and "r", without openings.
    var shoes: [String: (points: [Point3], faces: [SIMD3<Int32>])] = [:]

    var arms: [Double] { zip(share["arm_l"] ?? [], share["arm_r"] ?? []).map(+) }
    func joint(_ name: String) -> Point3 { joints[name] ?? .zero }

    /// From the file that `ml/scripts/phone.py` writes.
    public init(_ archive: Archive) throws {
        faces = try archive.numbers("badan/segitiga", as: Int32.self).triples()
        joints = try JSONDecoder().decode([String: [Double]].self, from: archive.data("badan/sendi.json")).compactMapValues { $0.count == 3 ? Point3($0[0], $0[1], $0[2]) : nil }
        let points = try archive.numbers("badan/pose", as: Float.self).triples().map { Point3(Double($0.x), Double($0.y), Double($0.z)) }
        let parts = try archive.numbers("badan/bagian", as: Float.self).map(Double.init)
        let count = parts.count / 4
        guard count > 0, points.count % count == 0, points.count >= count * 2, joints["c_neck"] != nil else { throw ArchiveError.damaged }
        poses = stride(from: 0, to: points.count, by: count).map { Array(points[$0..<$0 + count]) }
        share = Dictionary(uniqueKeysWithValues: ["arm_l", "arm_r", "leg_l", "leg_r"].enumerated().map { ($1, Array(parts[$0 * count..<($0 + 1) * count])) })
        for side in ["l", "r"] where archive.names.contains("sepatu/\(side)/titik") {
            let points = try archive.numbers("sepatu/\(side)/titik", as: Float.self).triples().map { Point3(Double($0.x), Double($0.y), Double($0.z)) }
            shoes[side] = (points, try archive.numbers("sepatu/\(side)/segitiga", as: Int32.self).triples())
        }
    }

    init(faces: [SIMD3<Int32>], poses: [[Point3]], joints: [String: Point3], share: [String: [Double]]) {
        (self.faces, self.poses, self.joints, self.share) = (faces, poses, joints, share)
    }

    /// The body with clothes on, as something worn on top of them feels it: a little thicker, without their folds, because
    /// what lies on top presses those flat.
    func dressed(in g: SewnGarment) -> Wearer {
        let (links, limb, sleeves) = (Neighbours(faces, count: poses[0].count), arms, g.on("lengan"))
        var result = self
        for k in poses.indices {
            let (skin, normal) = (poses[k], normals(poses[k], faces))
            let cloth = NearestPoints(g.path.isEmpty ? g.points : g.path[min(k, g.path.count - 1)])
            var thick = skin.indices.map { i -> Point3 in
                let (near, far) = cloth.three(to: skin[i], reach: 0.07)
                guard near.x >= 0, far.x < 0.07, limb[i] < 0.3 || sleeves[Int(near.x)] else { return .zero }
                let found = [near.x, near.y, near.z].filter { $0 >= 0 }
                let air = found.reduce(0) { $0 + (cloth.points[Int($1)] - skin[i]).dot(normal[i]) } / Double(found.count)
                return Point3(g.fabric.thick + 0.3 * clamp(air, 0, 0.06), 0, 0)
            }
            for _ in 0..<4 {
                let around = links.average(thick)
                for i in thick.indices { thick[i] = 0.5 * thick[i] + 0.5 * around[i] }
            }
            result.poses[k] = skin.indices.map { skin[$0] + thick[$0].x * normal[$0] }
        }
        return result
    }
}
