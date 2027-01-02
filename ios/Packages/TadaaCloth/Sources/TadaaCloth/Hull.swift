import Foundation

/// The outline of a cloud of points as a string around them would show it, against the clock.
func convexHull(_ points: [Point2]) -> [Point2] {
    let sorted = points.sorted { $0.x != $1.x ? $0.x < $1.x : $0.y < $1.y }
    guard sorted.count > 2 else { return sorted }
    func half(_ line: some Sequence<Point2>) -> [Point2] {
        var hull: [Point2] = []
        for p in line {
            while hull.count > 1, (hull[hull.count - 1] - hull[hull.count - 2]).cross(p - hull[hull.count - 1]) <= 0 { hull.removeLast() }
            hull.append(p)
        }
        return hull.dropLast()
    }
    return half(sorted) + half(sorted.reversed())
}

/// How far the skin reaches in every direction, per height, as if a string were tied around it. Used to put clothes on.
struct Hull {
    private static let rows = 48, turns = 73
    let high: [Double]
    private var middle: [Point2] = []
    private var reach: [[Double]] = []
    private var evenFront: [[Double]] = []
    private var evenBack: [[Double]] = []

    init(_ skin: [Point3], low: Double, high top: Double, band: Double = 0.018) {
        high = steps(low, top, Self.rows)
        let angles = steps(-.pi, .pi, Self.turns)
        var known: [Int] = []
        for (row, y) in high.enumerated() {
            let ring = skin.filter { abs($0.y - y) < band }.map { Point2($0.x, $0.z) }
            guard ring.count >= 12 else { continue }
            let (a, b) = ring.reduce((ring[0], ring[0])) { (pointwiseMin($0.0, $1), pointwiseMax($0.1, $1)) }
            let centre = (a + b) / 2
            let hull = convexHull(ring.map { $0 - centre })
            known.append(row)
            middle.append(centre)
            reach.append(angles.map { angle in              // 0 is the front, positive to the left
                let way = Point2(sin(angle), cos(angle))
                return hull.indices.reduce(Double.infinity) { best, k in
                    let (p, q) = (hull[k], hull[(k + 1) % hull.count])
                    let out = Point2(q.y - p.y, p.x - q.x) / max((q - p).length, 1e-12)
                    let along = way.dot(out)
                    return along > 1e-6 ? min(best, p.dot(out) / along) : best
                }
            })
        }
        if known.isEmpty { (known, middle, reach) = ([0], [.zero], [[Double](repeating: 0.1, count: Self.turns)]) }
        let at = known.map(Double.init)
        let (foundMiddle, foundReach) = (middle, reach)
        middle = (0..<Self.rows).map { Point2(interpolate(Double($0), at, foundMiddle.map(\.x)), interpolate(Double($0), at, foundMiddle.map(\.y))) }
        let columns = (0..<Self.turns).map { k in foundReach.map { $0[k] } }
        reach = (0..<Self.rows).map { row in columns.map { interpolate(Double(row), at, $0) } }
        evenFront = evenAngles(isBehind: false)
        evenBack = evenAngles(isBehind: true)
    }

    func at(_ y: Double, _ angle: Double, room: Double) -> Point3 {
        let angle = Self.wrapped(angle)
        let far = Self.look(reach, interpolate(y, high, Self.rowNumbers), (angle + .pi) / (2 * .pi) * 72) + room
        let c = Point2(interpolate(y, high, middle.map(\.x)), interpolate(y, high, middle.map(\.y)))
        return Point3(c.x + sin(angle) * far, y, c.y + cos(angle) * far)
    }

    /// The angle at which `share` (-1 right side, 0, 1 left side) of the front or back is used up, measured along the skin:
    /// so nothing starts out stretched over a belly and folded at the sides.
    func turn(_ y: Double, _ share: Double, isBehind: Bool) -> Double {
        let found = Self.look(isBehind ? evenBack : evenFront, interpolate(y, high, Self.rowNumbers), (clamp(share, -1, 1) + 1) * 30)
        return isBehind ? .pi - found : found
    }

    /// The height one reaches after going `way` metres down along the skin, starting at the height `top`.
    func descent(from top: Double, longest: Double) -> (_ way: Double, _ angle: Double) -> Double {
        let kernel = (-4...4).map { exp(-Double($0 * $0) / 2) }
        let total = kernel.reduce(0, +)
        let step = high[1] - high[0]
        let even = steps(0, longest + 0.01, 80)
        let table = (0..<Self.turns).map { k -> [Double] in
            let smooth = (0..<Self.rows).map { row in
                (-4...4).reduce(0.0) { sum, d in
                    var r = row + d                             // the ends are mirrored
                    if r < 0 { r = -r - 1 }
                    if r >= Self.rows { r = 2 * Self.rows - 1 - r }
                    return sum + kernel[d + 4] * reach[r][k]
                } / total
            }
            let length = smooth.indices.map { row -> Double in
                let (a, b) = (max(row - 1, 0), min(row + 1, Self.rows - 1))
                let slope = (smooth[b] - smooth[a]) / (step * Double(b - a))
                return (1 + min(slope * slope, 1)).squareRoot() * step
            }
            var long: [Double] = []
            for value in length.reversed() { long.append((long.last ?? 0) + value) }
            let down = Array(high.reversed())
            let first = interpolate(high[Self.rows - 1] - top, down.map { high[Self.rows - 1] - $0 }, long)
            return even.map { interpolate($0, long.map { $0 - first }, down) }
        }
        let rows = (0..<80).map { row in table.map { $0[row] } }
        let last = even[79]
        return { way, angle in Self.look(rows, max(way, 0) / last * 79, (Self.wrapped(angle) + .pi) / (2 * .pi) * 72) }
    }

    private func evenAngles(isBehind: Bool) -> [[Double]] {
        let side = steps(-.pi / 2, .pi / 2, 61)
        return high.map { y in
            let spots = side.map { angle -> Point2 in
                let p = at(y, isBehind ? .pi - angle : angle, room: 0)
                return Point2(p.x, p.z)
            }
            var way = [0.0]
            for (a, b) in zip(spots, spots.dropFirst()) { way.append(way[way.count - 1] + (b - a).length) }
            let whole = max(way[60], 1e-9)
            return steps(-1, 1, 61).map { interpolate($0, way.map { 2 * $0 / whole - 1 }, side) }
        }
    }

    private static let rowNumbers = (0..<rows).map(Double.init)

    private static func wrapped(_ angle: Double) -> Double {
        let turned = (angle + .pi).truncatingRemainder(dividingBy: 2 * .pi)
        return (turned < 0 ? turned + 2 * .pi : turned) - .pi
    }

    /// Between four values of a table; outside it the edge counts.
    private static func look(_ table: [[Double]], _ row: Double, _ column: Double) -> Double {
        let (r, c) = (clamp(row, 0, Double(table.count - 1)), clamp(column, 0, Double(table[0].count - 1)))
        let (i, j) = (min(Int(r), table.count - 2), min(Int(c), table[0].count - 2))
        let (s, t) = (r - Double(i), c - Double(j))
        return (table[i][j] * (1 - t) + table[i][j + 1] * t) * (1 - s) + (table[i + 1][j] * (1 - t) + table[i + 1][j + 1] * t) * s
    }
}
