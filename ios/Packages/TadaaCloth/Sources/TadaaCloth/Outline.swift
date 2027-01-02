import Foundation

/// Black and white, row after row.
struct Mask: Sendable {
    let width: Int
    let height: Int
    var isOn: [Bool]

    subscript(x: Int, y: Int) -> Bool { x >= 0 && y >= 0 && x < width && y < height && isOn[y * width + x] }

    /// The largest part, without holes and without threads or straps that stick out.
    func onlyGarment() -> Mask {
        let reach = max(1, max(width, height) / 180)
        let opened = eroded(reach).grown(reach)
        var label = [Int32](repeating: 0, count: isOn.count)
        var (best, most, count) = (Int32(0), 0, Int32(0))
        for start in isOn.indices where opened.isOn[start] && label[start] == 0 {
            count += 1
            let size = opened.flood(from: [start], label: &label, with: count, over: true)
            if size > most { (best, most) = (count, size) }
        }
        let part = Mask(width: width, height: height, isOn: label.map { $0 == best && best > 0 })
        var outside = [Int32](repeating: 0, count: isOn.count)
        var rim: [Int] = []
        for x in 0..<width { rim += [x, (height - 1) * width + x] }
        for y in 0..<height { rim += [y * width, y * width + width - 1] }
        _ = part.flood(from: rim.filter { !part.isOn[$0] }, label: &outside, with: 1, over: false)
        return Mask(width: width, height: height, isOn: outside.map { $0 == 0 })
    }

    private func flood(from start: [Int], label: inout [Int32], with number: Int32, over kind: Bool) -> Int {
        var (stack, size) = (start, 0)
        for k in start { label[k] = number }
        while let k = stack.popLast() {
            size += 1
            let x = k % width
            for next in [x > 0 ? k - 1 : -1, x < width - 1 ? k + 1 : -1, k - width, k + width] where next >= 0 && next < isOn.count && isOn[next] == kind && label[next] == 0 {
                label[next] = number
                stack.append(next)
            }
        }
        return size
    }

    func eroded(_ reach: Int) -> Mask { Mask(width: width, height: height, isOn: distance(to: false).map { $0 > Double(reach) }) }
    func grown(_ reach: Int) -> Mask { Mask(width: width, height: height, isOn: distance(to: true).map { $0 <= Double(reach) }) }

    private func distance(to kind: Bool) -> [Double] {
        let near = nearest(kind)
        return near.indices.map { k in
            guard near[k] >= 0 else { return .infinity }
            return hypot(Double(k % width - Int(near[k]) % width), Double(k / width - Int(near[k]) / width))
        }
    }

    /// For every pixel the closest one that is on (or off): two sweeps that pass the news on.
    func nearest(_ kind: Bool = true) -> [Int32] {
        var near = isOn.indices.map { isOn[$0] == kind ? Int32($0) : -1 }
        func far(_ k: Int, _ target: Int32) -> Int {
            guard target >= 0 else { return .max }
            let (dx, dy) = (k % width - Int(target) % width, k / width - Int(target) / width)
            return dx * dx + dy * dy
        }
        func ask(_ k: Int, _ dx: Int, _ dy: Int) {
            let (x, y) = (k % width + dx, k / width + dy)
            guard x >= 0, y >= 0, x < width, y < height else { return }
            let other = near[y * width + x]
            if far(k, other) < far(k, near[k]) { near[k] = other }
        }
        for _ in 0..<2 {
            for k in near.indices {
                ask(k, -1, 0)
                ask(k, 0, -1)
                ask(k, -1, -1)
                ask(k, 1, -1)
            }
            for k in near.indices.reversed() {
                ask(k, 1, 0)
                ask(k, 0, 1)
                ask(k, 1, 1)
                ask(k, -1, 1)
            }
        }
        return near
    }
}

/// The edge of a garment as a closed line, and ways along it.
struct Outline: Sendable {
    let line: [Point2]
    var count: Int { line.count }

    /// Follows the edge pixel by pixel, then takes the steps out.
    init(_ mask: Mask) {
        guard let first = mask.isOn.firstIndex(of: true) else { line = []; return }
        let around = [(1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1)]
        let start = (first % mask.width, first / mask.width)
        var (here, came, raw) = (start, 4, [Point2]())
        repeat {
            raw.append(Point2(Double(here.0), Double(here.1)))
            guard let turn = (1...8).first(where: { mask[here.0 + around[(came + $0) % 8].0, here.1 + around[(came + $0) % 8].1] }) else { break }
            let way = (came + turn) % 8
            here = (here.0 + around[way].0, here.1 + around[way].1)
            came = (way + 4) % 8
        } while here != start && raw.count < mask.isOn.count
        let sigma = max(1, Double(raw.count) / 900)
        let reach = Int((4 * sigma).rounded(.up))
        let kernel = (-reach...reach).map { exp(-Double($0 * $0) / (2 * sigma * sigma)) }
        let total = kernel.reduce(0, +)
        let n = raw.count
        line = raw.indices.map { k in
            kernel.indices.reduce(Point2.zero) { $0 + kernel[$1] * raw[((k + $1 - reach) % n + n) % n] } / total
        }
    }

    /// From a to b: over the point `over`, the lowest way, or else the shortest.
    func way(_ a: Int, _ b: Int, over: Int? = nil, isLow: Bool = false) -> [Int] {
        let n = count
        let one = (0...((b - a) % n + n) % n).map { (a + $0) % n }
        let two = (0...((a - b) % n + n) % n).map { ((a - $0) % n + n) % n }
        if let over { return one.contains(over) ? one : two }
        func height(_ way: [Int]) -> Double { way.reduce(0) { $0 + line[$1].y } / Double(way.count) }
        if isLow { return height(one) > height(two) ? one : two }
        return one.count <= two.count ? one : two
    }

    /// The point that lies farthest from the straight line between the ends of a way.
    func bend(_ way: [Int]) -> Int {
        let (a, b) = (line[way[0]], line[way[way.count - 1]])
        let d = (b - a) / max((b - a).length, 1e-9)
        return way.max { abs((line[$0] - a).cross(d)) < abs((line[$1] - a).cross(d)) } ?? way[0]
    }

    /// The other corner of a trouser leg: from its first corner across, still far along the leg.
    func corner(_ way: [Int], along: Point2, aside: Point2, most: Double) -> Int {
        let along = along / along.length
        let across = aside - along * aside.dot(along)
        let start = line[way[0]]
        return way.filter { (line[$0] - start).length <= most }.max { one, two in
            func value(_ k: Int) -> Double { (line[k] - start).dot(across / across.length) + 1.2 * min((line[k] - start).dot(along), 0.25 * most) }
            return value(one) < value(two)
        } ?? way[0]
    }

    struct Notch {
        let start: Int
        let end: Int
        let deepest: Int
        let depth: Double
    }

    /// Where the edge goes inwards, measured from a string around the garment.
    func notches(deeperThan least: Double) -> [Notch] {
        let places = Dictionary(line.enumerated().map { ([$1.x, $1.y], $0) }, uniquingKeysWith: { a, _ in a })
        let hull = convexHull(line).compactMap { places[[$0.x, $0.y]] }.sorted()
        return hull.indices.compactMap { k in
            let (a, b) = (hull[k], hull[(k + 1) % hull.count])
            let long = ((b - a) % count + count) % count
            guard long > 2 else { return nil }
            let d = (line[b] - line[a]) / max((line[b] - line[a]).length, 1e-9)
            let way = (0..<long).map { (a + $0) % count }
            func depth(_ i: Int) -> Double { abs((line[i] - line[a]).cross(d)) }
            guard let deepest = way.max(by: { depth($0) < depth($1) }), depth(deepest) > least else { return nil }
            return Notch(start: a, end: b, deepest: deepest, depth: depth(deepest))
        }
    }
}
