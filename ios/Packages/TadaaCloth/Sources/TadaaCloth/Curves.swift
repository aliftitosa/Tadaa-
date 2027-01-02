import Foundation

/// Lines of points on the cutting table. Metres.
enum Curves {

    static func length(_ line: [Point2]) -> Double {
        zip(line, line.dropFirst()).reduce(0) { $0 + ($1.1 - $1.0).length }
    }

    /// The same line with `count` even steps.
    static func even(_ line: [Point2], _ count: Int) -> [Point2] {
        var way = [0.0]
        for (a, b) in zip(line, line.dropFirst()) { way.append(way[way.count - 1] + (b - a).length) }
        let (xs, ys) = (line.map(\.x), line.map(\.y))
        return (0...count).map { k in
            let at = way[way.count - 1] * Double(k) / Double(count)
            return Point2(interpolate(at, way, xs), interpolate(at, way, ys))
        }
    }

    /// A Bezier curve.
    static func bezier(_ points: [Point2], count: Int = 60) -> [Point2] {
        steps(0, 1, count).map { t in
            var line = points
            while line.count > 1 { line = zip(line, line.dropFirst()).map { $0 * (1 - t) + $1 * t } }
            return line[0]
        }
    }

    /// The other half of something symmetric.
    static func mirrored(_ line: [Point2]) -> [Point2] { line.reversed().map(\.mirrored) }
}
