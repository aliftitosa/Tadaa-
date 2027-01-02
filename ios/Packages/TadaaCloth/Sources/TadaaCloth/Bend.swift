import Foundation

/// A smooth bend of the plane that takes points to other points (thin plate spline): how a photo is pulled into the shape of
/// a pattern piece.
struct Bend {
    private var from: [Point2] = []
    private var weight: [Point2] = []
    private var flat = (Point2.zero, Point2.zero, Point2.zero)

    init(from given: [Point2], to target: [Point2], smoothing: Double = 1e-5) {
        var (known, to) = (Set<SIMD2<Int>>(), [Point2]())
        for (a, b) in zip(given, target) where known.insert(SIMD2(Int((a.x * 2000).rounded()), Int((a.y * 2000).rounded()))).inserted {
            from.append(a)
            to.append(b)
        }
        let n = from.count
        var rows = [[Double]](repeating: [Double](repeating: 0, count: n + 5), count: n + 3)
        for i in 0..<n {
            for j in 0..<n { rows[i][j] = Self.pull((from[i] - from[j]).length) }
            rows[i][i] += smoothing
            for (k, value) in [1, from[i].x, from[i].y].enumerated() { (rows[i][n + k], rows[n + k][i]) = (value, value) }
            (rows[i][n + 3], rows[i][n + 4]) = (to[i].x, to[i].y)
        }
        let found = Self.solved(rows)
        weight = Array(found[0..<n])
        flat = (found[n], found[n + 1], found[n + 2])
    }

    func callAsFunction(_ p: Point2) -> Point2 {
        var sum = flat.0 + p.x * flat.1 + p.y * flat.2
        for k in from.indices { sum += Self.pull((p - from[k]).length) * weight[k] }
        return sum
    }

    private static func pull(_ far: Double) -> Double { far > 0 ? far * far * log(far) : 0 }

    /// Elimination with the largest number first; the last two columns are the right hand side.
    private static func solved(_ given: [[Double]]) -> [Point2] {
        var (rows, n) = (given, given.count)
        for k in 0..<n {
            let best = (k..<n).max { abs(rows[$0][k]) < abs(rows[$1][k]) } ?? k
            rows.swapAt(k, best)
            let pivot = rows[k]
            guard abs(pivot[k]) > 1e-14 else { continue }
            for i in k + 1..<n where rows[i][k] != 0 {
                let much = rows[i][k] / pivot[k]
                for j in k..<n + 2 { rows[i][j] -= much * pivot[j] }
            }
        }
        var x = [Point2](repeating: .zero, count: n)
        while n > 0 {
            n -= 1
            var sum = Point2(rows[n][given.count], rows[n][given.count + 1])
            for j in n + 1..<given.count { sum -= rows[n][j] * x[j] }
            x[n] = abs(rows[n][n]) > 1e-14 ? sum / rows[n][n] : .zero
        }
        return x
    }
}
