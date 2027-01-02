import Foundation

/// What is drawn of a garment: thick cloth with an outside, an inside and turned edges.
public struct ClothSurface: Sendable {
    public var positions: [SIMD3<Float>]
    public var normals: [SIMD3<Float>]
    public var places: [SIMD2<Float>]
    public var triangles: [UInt32]

    /// Leaves out what nobody can see.
    mutating func keep(_ isVisible: [Bool]) {
        triangles = stride(from: 0, to: triangles.count, by: 3).flatMap { isVisible[$0 / 3] ? triangles[$0..<$0 + 3] : [] }
    }
}

extension SewnGarment {
    /// A finer surface. `lift`: metres kept free for what is worn below.
    func finished(against obstacles: [any Obstacle], lift: Double, print: Print) -> ClothSurface {
        let links = Neighbours(faces, count: points.count)
        var points = points
        for _ in 0..<3 {                                                                // evens out the last trembling
            for much in [0.5, -0.52] {
                let around = links.average(points)
                for k in points.indices { points[k] += much * (around[k] - points[k]) }
            }
        }
        var (flat, piece, sewn, corner, faces) = (flat, piece, sewn, corner, faces)

        // Four triangles for every one, along the curve of the surface.
        let normal = TadaaCloth.normals(points, faces)
        var (flatMiddle, sewnMiddle): ([UInt64: Int32], [UInt64: Int32]) = ([:], [:])
        flatMiddle.reserveCapacity(corner.count * 2)
        sewnMiddle.reserveCapacity(corner.count * 2)
        func key(_ a: Int32, _ b: Int32) -> UInt64 { UInt64(min(a, b)) << 32 | UInt64(max(a, b)) }
        func middle(_ a: Int32, _ b: Int32) -> Int32 {
            if let known = flatMiddle[key(a, b)] { return known }
            let (s, t) = (sewn[Int(a)], sewn[Int(b)])
            var place = sewnMiddle[key(s, t)] ?? -1
            if place < 0 {
                place = Int32(points.count)
                sewnMiddle[key(s, t)] = place
                let (p, q) = (points[Int(s)], points[Int(t)])
                let (m, n) = (normal[Int(s)], normal[Int(t)])
                points.append((p + q) / 2 - ((q - p).dot(m) * m - (q - p).dot(n) * n) / 8)
            }
            let new = Int32(flat.count)
            flatMiddle[key(a, b)] = new
            flat.append((flat[Int(a)] + flat[Int(b)]) / 2)
            piece.append(piece[Int(a)])
            sewn.append(place)
            return new
        }
        corner = corner.flatMap { c in
            let (x, y, z) = (middle(c.x, c.y), middle(c.y, c.z), middle(c.z, c.x))
            return [SIMD3(c.x, x, z), SIMD3(x, c.y, y), SIMD3(z, y, c.z), SIMD3(x, y, z)]
        }
        faces = corner.map { SIMD3(sewn[Int($0.x)], sewn[Int($0.y)], sewn[Int($0.z)]) }

        // Collar and hems run smoothly, also where the triangles are coarse.
        var uses: [UInt64: Int] = [:]
        uses.reserveCapacity(faces.count * 2)
        for f in faces { for (a, b) in [(f.x, f.y), (f.y, f.z), (f.z, f.x)] { uses[key(a, b), default: 0] += 1 } }
        var beside: [Int32: [Int32]] = [:]
        for (edge, count) in uses where count == 1 {
            let (a, b) = (Int32(edge >> 32), Int32(edge & 0xffff_ffff))
            beside[a, default: []].append(b)
            beside[b, default: []].append(a)
        }
        let rim = beside.filter { $0.value.count == 2 }
        for _ in 0..<20 {
            for much in [0.6, -0.61] {
                let moved = rim.map { k, two in (Int(k), much * ((points[Int(two[0])] + points[Int(two[1])]) / 2 - points[Int(k)])) }
                for (k, move) in moved { points[k] += move }
            }
        }

        // The new points know where they lie from their pieces.
        for skin in obstacles.compactMap({ $0 as? SkinObstacle }) {
            for part in skin.parts {
                let names = Set(part.cloth.lazy.compactMap { ownPiece[Int($0)] })
                var isMine = [Bool](repeating: false, count: points.count)
                for k in flat.indices where names.contains(piece[k]) { isMine[Int(sewn[k])] = true }
                for k in points.indices where isMine[k] {
                    let (near, far) = part.tree.three(to: points[k], reach: 0.05)
                    guard near.x >= 0 else { continue }
                    var (way, away, total) = (Point3.zero, 0.0, 0.0)
                    for i in 0..<3 where near[i] >= 0 {
                        let index = Int(part.mine[Int(near[i])])
                        let share = 1 / max(far[i] * far[i], 1e-8)
                        total += share
                        way += share * skin.normal[index]
                        away += share * (points[k] - skin.points[index]).dot(skin.normal[index])
                    }
                    points[k] += clamp(fabric.thick + 0.0015 + lift - away / total, 0, 0.02) * way.normalized
                }
            }
        }

        let out = TadaaCloth.normals(points, faces)
        let count = flat.count
        func small(_ p: Point3) -> SIMD3<Float> { SIMD3(Float(p.x), Float(p.y), Float(p.z)) }
        let places = flat.indices.map { print.place(flat[$0], piece: Int(piece[$0])) }
        var triangles: [UInt32] = []
        triangles.reserveCapacity(corner.count * 7)
        for c in corner { triangles += [UInt32(c.x), UInt32(c.y), UInt32(c.z)] }
        for c in corner { triangles += [UInt32(c.z) + UInt32(count), UInt32(c.y) + UInt32(count), UInt32(c.x) + UInt32(count)] }
        for c in corner {
            for (a, b) in [(c.x, c.y), (c.y, c.z), (c.z, c.x)] where uses[key(sewn[Int(a)], sewn[Int(b)])] == 1 {
                let (a, b, n) = (UInt32(a), UInt32(b), UInt32(count))
                triangles += [b, a, a + n, b, a + n, b + n]
            }
        }
        return ClothSurface(
            positions: sewn.map { small(points[Int($0)]) } + sewn.map { small(points[Int($0)] - fabric.thick * out[Int($0)]) },
            normals: sewn.map { small(out[Int($0)]) } + sewn.map { small(-out[Int($0)]) },
            places: places + places, triangles: triangles)
    }

    /// Sewn point -> the pieces it belongs to, one of them.
    private var ownPiece: [Int32] {
        var result = [Int32](repeating: 0, count: sewnCount)
        for k in flat.indices { result[Int(sewn[k])] = piece[k] }
        return result
    }

    /// The same garment, pressed in where `over` lies on it, and with a soft change below the hem of `over`.
    func tucked(under over: SewnGarment, away: Double = 0.04) -> SewnGarment {
        let trunk = over.isTop ? over.on("depan", "belakang") : [Bool](repeating: true, count: over.points.count)
        let mine = trunk.indices.filter { trunk[$0] }
        let outside = normals(over.points, over.faces)
        let tree = NearestPoints(mine.map { over.points[$0] })
        var move = [Point3](repeating: .zero, count: points.count)
        for k in points.indices {
            let (near, far) = tree.three(to: points[k], reach: away)
            guard near.x >= 0, far.x < away else { continue }
            let index = mine[Int(near.x)]
            let lack = (points[k] - over.points[index]).dot(outside[index]) + fabric.thick + 0.005
            move[k] = -clamp(lack, 0, away) * outside[index]
        }
        let links = Neighbours(faces, count: points.count)
        var push = move
        for _ in 0..<25 {
            push = links.average(push)
            for k in push.indices { push[k] = move[k] == .zero ? push[k] * 0.98 : move[k] }
        }
        var result = self
        for k in points.indices { result.points[k] += push[k] }
        return result
    }
}

/// What lies under a garment. What nobody can see cannot poke through either.
struct Cover: Sendable {
    private let rim: NearestPoints
    private let groups: [(all: NearestPoints, inner: NearestPoints, isSleeve: Bool?)]
    private let body: NearestPoints
    private let arms: [Double]
    private static let edge = 0.025, near = 0.04

    init(_ over: SewnGarment, who: Wearer) {
        rim = NearestPoints(Set(over.hems.values.joined().map { over.sewn[Int($0)] }).sorted().map { over.points[Int($0)] })
        let collar = over.on("kerahdepan", "kerahbelakang")                              // one looks into a collar from above
        let sleeves = over.on("lengan")
        let rim = rim
        let isInner = over.points.indices.map { !collar[$0] && rim.distance(to: over.points[$0], reach: 0.05) > Self.edge }
        func group(_ isSleeve: Bool?) -> (all: NearestPoints, inner: NearestPoints, isSleeve: Bool?)? {
            let mine = over.points.indices.filter { isSleeve == nil || sleeves[$0] == isSleeve }
            let inner = mine.filter { isInner[$0] }
            return inner.isEmpty ? nil : (NearestPoints(mine.map { over.points[$0] }), NearestPoints(inner.map { over.points[$0] }), isSleeve)
        }
        groups = [group(nil), group(true), group(false)].compactMap(\.self)
        body = NearestPoints(who.poses[who.poses.count - 1])
        arms = who.arms
    }

    /// For every triangle whether it is still to be seen. `isSkin`: then a hand next to the hip is not covered by the shirt.
    func visible(_ positions: [SIMD3<Float>], _ triangles: [UInt32], isSkin: Bool) -> [Bool] {
        let hasSleeves = groups.contains { $0.isSleeve == true }
        let isHidden = positions.map { q -> Bool in
            let p = Point3(Double(q.x), Double(q.y), Double(q.z))
            guard rim.distance(to: p, reach: 0.05) > 0.8 * Self.edge else { return false }
            let arm = isSkin ? arms[body.closest(to: p)] : 0
            return groups.contains { group in
                switch group.isSleeve {
                case nil: if isSkin { return false }
                case true?: if !isSkin || arm <= 0.05 { return false }
                case false?: if !isSkin || arm >= (hasSleeves ? 0.9 : 0.1) { return false }
                }
                let inner = group.inner.distance(to: p, reach: 0.05)
                return inner < Self.near && inner < group.all.distance(to: p, reach: 0.05) + 0.004
            }
        }
        return stride(from: 0, to: triangles.count, by: 3).map { k in !(isHidden[Int(triangles[k])] && isHidden[Int(triangles[k + 1])] && isHidden[Int(triangles[k + 2])]) }
    }
}
