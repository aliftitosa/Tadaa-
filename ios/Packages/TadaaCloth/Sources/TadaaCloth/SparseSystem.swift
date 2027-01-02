import Foundation

/// A symmetric table of numbers with mostly zeros, row after row; the diagonal can change without rebuilding it.
struct SparseSystem {
    let start: [Int32]
    let column: [Int32]
    let value: [Double]
    let diagonal: [Int32]
    var count: Int { start.count - 1 }

    /// Adds up everything that is said about the same place.
    init(count: Int, entries: [(row: Int32, column: Int32, value: Double)]) {
        var rows = [Int](repeating: 0, count: count + 1)
        for e in entries { rows[Int(e.row) + 1] += 1 }
        for k in 0..<count { rows[k + 1] += rows[k] }
        var next = rows
        var sorted = [(Int32, Double)](repeating: (0, 0), count: entries.count)
        for e in entries {
            sorted[next[Int(e.row)]] = (e.column, e.value)
            next[Int(e.row)] += 1
        }
        var start: [Int32] = [0], column: [Int32] = [], value: [Double] = [], diagonal: [Int32] = []
        column.reserveCapacity(entries.count / 3)
        value.reserveCapacity(entries.count / 3)
        for k in 0..<count {
            var last: Int32 = -1
            diagonal.append(-1)
            for (c, v) in sorted[rows[k]..<rows[k + 1]].sorted(by: { $0.0 < $1.0 }) {
                if c == last {
                    value[value.count - 1] += v
                } else {
                    if c == Int32(k) { diagonal[k] = Int32(column.count) }
                    column.append(c)
                    value.append(v)
                    last = c
                }
            }
            start.append(Int32(column.count))
        }
        (self.start, self.column, self.value, self.diagonal) = (start, column, value, diagonal)
    }
}

/// Solves `(system + extra) x = b` for x, y and z at once. `x` starts as a good guess.
protocol Solver {
    init(_ system: SparseSystem)
    mutating func prepare(extra: [Double])
    func solve(_ b: [Point3], _ x: inout [Point3])
}

/// Conjugate gradients. It starts from the last answer, so it is quick to find the next.
struct GradientSolver: Solver {
    private let system: SparseSystem
    private var extra: [Double] = []
    private var inverse: [Double] = []
    private let most = 120

    init(_ system: SparseSystem) { self.system = system }

    mutating func prepare(extra: [Double]) {
        self.extra = extra
        inverse = extra.indices.map { 1 / (system.value[Int(system.diagonal[$0])] + extra[$0]) }
    }

    func solve(_ b: [Point3], _ x: inout [Point3]) {
        let n = system.count
        var (r, p, q) = ([Point3](repeating: .zero, count: n), [Point3](repeating: .zero, count: n), [Point3](repeating: .zero, count: n))
        b.withUnsafeBufferPointer { b in
            inverse.withUnsafeBufferPointer { inverse in
                x.withUnsafeMutableBufferPointer { x in
                    r.withUnsafeMutableBufferPointer { r in
                        p.withUnsafeMutableBufferPointer { p in
                            q.withUnsafeMutableBufferPointer { q in
                                descend(b, inverse, x, r, p, q)
                            }
                        }
                    }
                }
            }
        }
    }

    private typealias Line = UnsafeMutableBufferPointer<Point3>

    private func descend(_ b: UnsafeBufferPointer<Point3>, _ inverse: UnsafeBufferPointer<Double>, _ x: Line, _ r: Line, _ p: Line, _ q: Line) {
        let n = b.count
        multiply(x, into: r)
        var (rz, goal) = (Point3.zero, Point3.zero)
        for k in 0..<n {
            r[k] = b[k] - r[k]
            p[k] = r[k] * inverse[k]
            rz += r[k] * p[k]
            goal += b[k] * b[k] * inverse[k]
        }
        for _ in 0..<most where rz.x > goal.x * 1e-9 || rz.y > goal.y * 1e-9 || rz.z > goal.z * 1e-9 {
            multiply(p, into: q)
            var pq = Point3.zero
            for k in 0..<n { pq += p[k] * q[k] }
            let a = rz / pointwiseMax(pq, Point3(repeating: 1e-300))
            var next = Point3.zero
            for k in 0..<n {
                x[k] += a * p[k]
                r[k] -= a * q[k]
                next += r[k] * r[k] * inverse[k]
            }
            let b = next / pointwiseMax(rz, Point3(repeating: 1e-300))
            for k in 0..<n { p[k] = r[k] * inverse[k] + b * p[k] }
            rz = next
        }
    }

    private func multiply(_ x: Line, into y: Line) {
        extra.withUnsafeBufferPointer { extra in
            system.start.withUnsafeBufferPointer { start in
                system.column.withUnsafeBufferPointer { column in
                    system.value.withUnsafeBufferPointer { value in
                        for k in 0..<x.count {
                            var sum = extra[k] * x[k]
                            for i in Int(start[k])..<Int(start[k + 1]) { sum += value[i] * x[Int(column[i])] }
                            y[k] = sum
                        }
                    }
                }
            }
        }
    }
}
