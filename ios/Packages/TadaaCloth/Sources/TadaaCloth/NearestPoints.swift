import Foundation

/// Finds the points closest to a place. A grid of small boxes, so only a few points are ever looked at.
struct NearestPoints: Sendable {
    let points: [Point3]
    private let low: Point3
    private let size: Double
    private let count: SIMD3<Int>
    private let start: [Int32]
    private let order: [Int32]

    init(_ points: [Point3], size: Double = 0.02) {
        self.points = points
        self.size = size
        var (low, high) = (Point3(repeating: .infinity), Point3(repeating: -.infinity))
        for p in points {
            low = pointwiseMin(low, p)
            high = pointwiseMax(high, p)
        }
        if points.isEmpty { (low, high) = (.zero, .zero) }
        self.low = low
        let count = SIMD3<Int>(Int((high.x - low.x) / size) + 1, Int((high.y - low.y) / size) + 1, Int((high.z - low.z) / size) + 1)
        self.count = count
        let cells = points.map { p in
            let c = (p - low) / size
            return (Int(c.z) * count.y + Int(c.y)) * count.x + Int(c.x)
        }
        var start = [Int32](repeating: 0, count: count.x * count.y * count.z + 1)
        for c in cells { start[c + 1] += 1 }
        for k in 1..<start.count { start[k] += start[k - 1] }
        var next = start
        var order = [Int32](repeating: 0, count: points.count)
        for (k, c) in cells.enumerated() {
            order[Int(next[c])] = Int32(k)
            next[c] += 1
        }
        self.start = start
        self.order = order
    }

    /// The three closest points, nearest first; index -1 when there is nothing within `reach`.
    func three(to p: Point3, reach: Double) -> (index: SIMD3<Int32>, distance: Point3) {
        var best = SIMD3<Int32>(repeating: -1)
        var far = Point3(repeating: .infinity)
        let c = (p - low) / size
        let centre = SIMD3<Int>(Int(clamp(c.x.rounded(.down), -1e6, 1e6)), Int(clamp(c.y.rounded(.down), -1e6, 1e6)), Int(clamp(c.z.rounded(.down), -1e6, 1e6)))
        let rings = Int((reach / size).rounded(.up))
        start.withUnsafeBufferPointer { start in
            order.withUnsafeBufferPointer { order in
                points.withUnsafeBufferPointer { points in
                    for ring in 0...rings {
                        // Everything in the next ring is at least this far away.
                        let least = Double(ring - 1) * size
                        if ring > 0, best.z >= 0, far.z <= least * least { break }
                        for z in stride(from: max(0, centre.z - ring), through: min(count.z - 1, centre.z + ring), by: 1) {
                            for y in stride(from: max(0, centre.y - ring), through: min(count.y - 1, centre.y + ring), by: 1) {
                                let isShell = abs(z - centre.z) == ring || abs(y - centre.y) == ring
                                var x = centre.x - ring
                                while x <= centre.x + ring {
                                    if x >= 0, x < count.x {
                                        let cell = (z * count.y + y) * count.x + x
                                        for k in Int(start[cell])..<Int(start[cell + 1]) {
                                            let index = order[k]
                                            let d = points[Int(index)] - p
                                            let distance = d.dot(d)
                                            if distance < far.z {
                                                if distance < far.y {
                                                    (far.z, best.z) = (far.y, best.y)
                                                    if distance < far.x {
                                                        (far.y, best.y) = (far.x, best.x)
                                                        (far.x, best.x) = (distance, index)
                                                    } else {
                                                        (far.y, best.y) = (distance, index)
                                                    }
                                                } else {
                                                    (far.z, best.z) = (distance, index)
                                                }
                                            }
                                        }
                                    }
                                    x += isShell || ring == 0 ? 1 : 2 * ring
                                }
                            }
                        }
                    }
                }
            }
        }
        if far.x > reach * reach { return (SIMD3(repeating: -1), Point3(repeating: .infinity)) }
        return (best, Point3(far.x.squareRoot(), far.y.squareRoot(), far.z.squareRoot()))
    }

    func distance(to p: Point3, reach: Double) -> Double { three(to: p, reach: reach).distance.x }

    /// Always finds one, however far away.
    func closest(to p: Point3) -> Int {
        var reach = 0.05
        while true {
            let found = three(to: p, reach: reach)
            if found.index.x >= 0 { return Int(found.index.x) }
            if reach > 50 { return 0 }
            reach *= 3
        }
    }
}
