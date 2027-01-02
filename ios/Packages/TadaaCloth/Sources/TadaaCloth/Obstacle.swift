import Foundation

/// Something that cloth cannot go through.
protocol Obstacle {
    /// Goes to a moment between the first pose (0) and the last (1).
    mutating func go(to time: Double)
    /// Tells for every point that is closer than `room` how far it has to move out, which way, and how the skin below moves.
    mutating func meet(_ points: [Point3], room: Double, _ found: (_ point: Int, _ lack: Double, _ way: Point3, _ carried: Point3) -> Void)
}

extension Obstacle {
    /// Between which two of `count` poses a moment lies.
    static func between(_ time: Double, _ count: Int) -> (first: Int, second: Int, share: Double) {
        guard count > 1 else { return (0, 0, 0) }
        let k = min(Int(time * Double(count - 1)), count - 2)
        return (k, k + 1, time * Double(count - 1) - Double(k))
    }
}

/// Skin, or skin with clothes on. A left trouser leg never meets the right thigh; without that knowledge it can end up on
/// the wrong side of it. So every part of the cloth knows which points of the skin it can touch.
struct SkinObstacle: Obstacle {
    struct Part {
        let cloth: [Int32]
        let mine: [Int32]
        var tree: NearestPoints
        /// What was found for a point, where it was then, and how far it can go before one has to look again.
        var near: [SIMD3<Int32>]
        var seen: [Point3]
        var leash: [Double]
    }
    let faces: [SIMD3<Int32>]
    let poses: [[Point3]]
    private(set) var points: [Point3]
    private(set) var normal: [Point3]
    private var moved: [Point3]
    private(set) var parts: [Part]
    private var time = 0.0

    /// `rules`: points of the cloth and points of the skin that can touch.
    init(faces: [SIMD3<Int32>], poses: [[Point3]], rules: [(cloth: [Bool], skin: [Bool])]) {
        (self.faces, self.poses, points) = (faces, poses, poses[0])
        normal = normals(poses[0], faces)
        moved = [Point3](repeating: .zero, count: poses[0].count)
        parts = rules.map { rule in
            let mine = rule.skin.indices.filter { rule.skin[$0] }
            return Part(cloth: rule.cloth.indices.filter { rule.cloth[$0] }.map(Int32.init), mine: mine.map(Int32.init), tree: NearestPoints(mine.map { poses[0][$0] }),
                        near: [], seen: [], leash: [])
        }
    }

    /// The same rules for a finer skin in the last pose.
    func finer(_ skin: [Point3], _ faces: [SIMD3<Int32>]) -> SkinObstacle {
        let tree = NearestPoints(points)
        let same = skin.map { tree.closest(to: $0) }
        return SkinObstacle(faces: faces, poses: [skin], rules: parts.map { part in
            var (cloth, mine) = ([Bool](repeating: false, count: Int(part.cloth.max() ?? -1) + 1), [Bool](repeating: false, count: points.count))
            for k in part.cloth { cloth[Int(k)] = true }
            for k in part.mine { mine[Int(k)] = true }
            return (cloth, same.map { mine[$0] })
        })
    }

    mutating func go(to time: Double) {
        guard time != self.time else {
            for k in moved.indices { moved[k] = .zero }
            return
        }
        self.time = time
        let (a, b, t) = Self.between(time, poses.count)
        let last = points
        points = zip(poses[a], poses[b]).map { $0 * (1 - t) + $1 * t }
        moved = zip(points, last).map { $0 - $1 }
        normal = normals(points, faces)
        for k in parts.indices {
            parts[k].tree = NearestPoints(parts[k].mine.map { points[Int($0)] })
            parts[k].leash = []
        }
    }

    mutating func meet(_ cloth: [Point3], room: Double, _ found: (Int, Double, Point3, Point3) -> Void) {
        for number in parts.indices { parts[number].meet(cloth, points, normal, moved, room: room, found) }
    }
}

private extension SkinObstacle.Part {
    mutating func meet(_ cloth: [Point3], _ points: [Point3], _ normal: [Point3], _ moved: [Point3], room: Double, _ found: (Int, Double, Point3, Point3) -> Void) {
        if leash.count != self.cloth.count {
            leash = [Double](repeating: -1, count: self.cloth.count)
            seen = [Point3](repeating: .zero, count: self.cloth.count)
            near = [SIMD3<Int32>](repeating: SIMD3(repeating: -1), count: self.cloth.count)
        }
        for number in self.cloth.indices {
            let k = Int(self.cloth[number])
            let p = cloth[k]
            let gone = p - seen[number]
            let isNew = gone.dot(gone) > leash[number] * leash[number] || leash[number] < 0
            if isNew {
                near[number] = tree.three(to: p, reach: 0.12).index
                seen[number] = p
                leash[number] = 0.0015
            }
            guard near[number].x >= 0 else { continue }
            var (way, along, away, total) = (Point3.zero, Point3.zero, 0.0, 0.0)
            for i in 0..<3 where near[number][i] >= 0 {
                let index = Int(mine[Int(near[number][i])])
                let off = p - points[index]
                let share = 1 / max(off.dot(off), 1e-8)
                total += share
                way += share * normal[index]
                away += share * off.dot(normal[index])
                along += share * moved[index]
            }
            away /= total
            if isNew, away > 0.012 { leash[number] = (away - 0.009) / 2 }
            let lack = min(room - away, 0.12)
            if lack > 0 { found(k, lack, way.normalized, along / total) }
        }
    }
}

/// The wall between two legs: each trouser leg stays on its own side. It stands where the legs of the body leave room.
struct LegWall: Obstacle {
    private let left: [Bool]
    private let right: [Bool]
    private let poses: [[Point3]]
    private let legs: ([Int], [Int])
    private let crotch: Double
    private let high: [Double]
    private var middle: [Double] = []

    init(left: [Bool], right: [Bool], poses: [[Point3]], legs: ([Int], [Int]), crotch: Double) {
        (self.left, self.right, self.poses, self.legs, self.crotch) = (left, right, poses, legs, crotch)
        high = steps(0.02, crotch, 24)
        go(to: 0)
    }

    mutating func go(to time: Double) {
        let (a, b, t) = Self.between(time, poses.count)
        func place(_ k: Int) -> Point3 { poses[a][k] * (1 - t) + poses[b][k] * t }
        let (one, two) = (legs.0.map(place), legs.1.map(place))
        var rows: [Double] = [], found: [Double] = []
        for y in high {
            guard let inner = one.filter({ abs($0.y - y) < 0.03 }).map(\.x).min(), let outer = two.filter({ abs($0.y - y) < 0.03 }).map(\.x).max() else { continue }
            rows.append(y)
            found.append((inner + outer) / 2)
        }
        middle = high.map { interpolate($0, rows, found) }
    }

    mutating func meet(_ cloth: [Point3], room: Double, _ found: (Int, Double, Point3, Point3) -> Void) {
        for k in cloth.indices where left[k] != right[k] && cloth[k].y < crotch - 0.01 {
            let wall = interpolate(cloth[k].y, high, middle)
            let lack = left[k] ? wall + 0.002 - cloth[k].x : cloth[k].x - wall + 0.002
            if lack > 0 { found(k, min(lack, 0.12), Point3(left[k] ? 1 : -1, 0, 0), .zero) }
        }
    }
}

extension SewnGarment {
    /// What this garment meets on somebody.
    func obstacles(on who: Wearer) -> [any Obstacle] {
        let arms = who.arms
        if isTop {
            let trunk = on("depan", "belakang", "kerahdepan", "kerahbelakang")
            var rules = [(cloth: trunk, skin: arms.map { $0 < 0.95 })]
            for s in ["l", "r"] where names.contains("lengan_\(s)") {
                rules.append((zip(on("lengan_\(s)"), trunk).map { $0 && !$1 }, (who.share["arm_\(s)"] ?? []).map { $0 > 0.02 }))
            }
            return [SkinObstacle(faces: who.faces, poses: who.poses, rules: rules)]
        }
        let (legLeft, legRight) = (who.share["leg_l"] ?? [], who.share["leg_r"] ?? [])
        let (left, right) = (on("depan_l", "belakang_l"), on("depan_r", "belakang_r"))
        let first = who.poses[0]
        let skin = SkinObstacle(faces: who.faces, poses: who.poses, rules: [
            (left, first.indices.map { arms[$0] < 0.2 && first[$0].x > -0.012 && legRight[$0] < 0.6 }),
            (right, first.indices.map { arms[$0] < 0.2 && first[$0].x < 0.012 && legLeft[$0] < 0.6 }),
        ])
        let crotch = 0.5 * (who.joint("l_upleg").y + who.joint("r_upleg").y) - 0.085
        let legs = (legLeft.indices.filter { legLeft[$0] > 0.9 }, legRight.indices.filter { legRight[$0] > 0.9 })
        let shoes = [("l", left), ("r", right)].compactMap { side, leg in
            who.shoes[side].map { SkinObstacle(faces: $0.faces, poses: [$0.points, $0.points], rules: [(leg, [Bool](repeating: true, count: $0.points.count))]) }
        }
        return [skin, LegWall(left: left, right: right, poses: who.poses, legs: legs, crotch: crotch)] + shoes
    }
}
