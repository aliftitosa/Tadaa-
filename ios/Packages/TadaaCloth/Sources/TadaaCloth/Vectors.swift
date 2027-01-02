import Foundation

public typealias Point2 = SIMD2<Double>
public typealias Point3 = SIMD3<Double>

/// Not the `simd` module: this package also runs where that does not exist, so it can be tested anywhere.
extension SIMD2<Double> {
    func dot(_ other: Self) -> Double { x * other.x + y * other.y }
    var length: Double { dot(self).squareRoot() }
    /// Positive when `other` lies to the left.
    func cross(_ other: Self) -> Double { x * other.y - y * other.x }
    var mirrored: Self { Self(-x, y) }
}

extension SIMD3<Double> {
    func dot(_ other: Self) -> Double { x * other.x + y * other.y + z * other.z }
    var length: Double { dot(self).squareRoot() }
    var normalized: Self { self / Swift.max(length, 1e-12) }
    func cross(_ o: Self) -> Self { Self(y * o.z - z * o.y, z * o.x - x * o.z, x * o.y - y * o.x) }
}

func clamp(_ value: Double, _ low: Double, _ high: Double) -> Double { min(high, max(low, value)) }

/// The value of a line through `(xs, ys)` at `x`; `xs` goes up. Outside it stays at the ends.
func interpolate(_ x: Double, _ xs: [Double], _ ys: [Double]) -> Double {
    guard let first = xs.first, x > first else { return ys.first ?? 0 }
    guard let last = xs.last, x < last else { return ys.last ?? 0 }
    var (low, high) = (0, xs.count - 1)
    while high - low > 1 {
        let middle = (low + high) / 2
        if xs[middle] <= x { low = middle } else { high = middle }
    }
    let step = xs[high] - xs[low]
    return step <= 0 ? ys[low] : ys[low] + (ys[high] - ys[low]) * (x - xs[low]) / step
}

func steps(_ from: Double, _ to: Double, _ count: Int) -> [Double] {
    (0..<count).map { from + (to - from) * Double($0) / Double(count - 1) }
}

/// Smooth normals, one per point.
func normals(_ points: [Point3], _ faces: [SIMD3<Int32>]) -> [Point3] {
    var result = [Point3](repeating: .zero, count: points.count)
    for f in faces {
        let (a, b, c) = (Int(f.x), Int(f.y), Int(f.z))
        let way = (points[b] - points[a]).cross(points[c] - points[a])
        result[a] += way
        result[b] += way
        result[c] += way
    }
    for k in result.indices { result[k] = result[k].normalized }
    return result
}

/// For every point the points it shares a triangle with.
struct Neighbours {
    let start: [Int]
    let index: [Int32]

    init(_ faces: [SIMD3<Int32>], count: Int) {
        var pairs = Set<UInt64>()
        pairs.reserveCapacity(faces.count * 6)
        for f in faces {
            for (a, b) in [(f.x, f.y), (f.y, f.z), (f.z, f.x)] {
                pairs.insert(UInt64(a) << 32 | UInt64(b))
                pairs.insert(UInt64(b) << 32 | UInt64(a))
            }
        }
        let sorted = pairs.sorted()
        var start = [Int](repeating: 0, count: count + 1)
        for p in sorted { start[Int(p >> 32) + 1] += 1 }
        for k in 0..<count { start[k + 1] += start[k] }
        self.start = start
        index = sorted.map { Int32(truncatingIfNeeded: $0) }
    }

    func average(_ values: [Point3]) -> [Point3] {
        values.indices.map { k in
            let range = start[k]..<start[k + 1]
            guard !range.isEmpty else { return values[k] }
            return range.reduce(Point3.zero) { $0 + values[Int(index[$1])] } / Double(range.count)
        }
    }
}
