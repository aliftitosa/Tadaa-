import Foundation

public enum GarmentPhotoError: Error {
    /// The sleeves lie against the body of the garment.
    case sleevesTooClose
    case legsTooClose
    case unreadable
}

/// One photo of a garment that lies flat, taken from straight above. Finds the corners a tailor would mark, and from those the
/// sizes. The Swift side of `Flat`, `mark` and `measure` in `ml/scripts/item.py`.
public struct GarmentPhoto: Sendable {
    /// Red, green, blue, unused; the first row is the top.
    private let pixels: [UInt8]
    private let width: Int
    private let height: Int
    /// Metres per pixel.
    let scale: Double
    /// The garment, upright.
    let mask: Mask
    /// From a place in `mask` to the same place in the photo.
    private let turn: (along: Point2, start: Point2)
    let outline: Outline
    private(set) var index: [String: Int] = [:]
    /// For every pixel of `mask` the closest one that is surely garment.
    private let inside: [Int32]

    /// `pixels`: four bytes per pixel. `isGarment`: one value per pixel.
    public init(pixels: [UInt8], isGarment: [Bool], width: Int, height: Int, scale: Double, isTop: Bool) throws {
        guard pixels.count == width * height * 4, isGarment.count == width * height, scale > 0 else { throw GarmentPhotoError.unreadable }
        (self.pixels, self.width, self.height, self.scale) = (pixels, width, height, scale)
        let whole = Mask(width: width, height: height, isOn: isGarment).onlyGarment()
        guard let (upright, turn) = Self.upright(whole) else { throw GarmentPhotoError.unreadable }
        (mask, self.turn) = (upright, turn)
        outline = Outline(upright)
        guard outline.count > 200 else { throw GarmentPhotoError.unreadable }
        let core = upright.eroded(max(4, Int((0.005 / scale).rounded())))
        guard core.isOn.contains(true) else { throw GarmentPhotoError.unreadable }
        inside = core.nearest()
        index = try isTop ? markedTop() : markedTrousers()
    }

    func mark(_ name: String) -> Point2 { index[name].map { outline.line[$0] } ?? .zero }

    /// The colour at a place in the upright picture, 0...255. At the edge the colour of the garment runs outwards, so no floor
    /// gets onto a seam.
    func colour(at place: Point2) -> SIMD3<Float> {
        let (x, y) = (Int(clamp(place.x.rounded(), 0, Double(mask.width - 1))), Int(clamp(place.y.rounded(), 0, Double(mask.height - 1))))
        let near = Int(inside[y * mask.width + x])
        let p = near == y * mask.width + x ? place : Point2(Double(near % mask.width), Double(near / mask.width))
        let q = turn.start + Point2(turn.along.x * p.x - turn.along.y * p.y, turn.along.y * p.x + turn.along.x * p.y)
        let (u, v) = (clamp(q.x, 0, Double(width) - 1.001), clamp(q.y, 0, Double(height) - 1.001))
        let (i, j) = (Int(u), Int(v))
        let (s, t) = (Float(u - Double(i)), Float(v - Double(j)))
        func at(_ x: Int, _ y: Int) -> SIMD3<Float> {
            let k = (y * width + x) * 4
            return SIMD3(Float(pixels[k]), Float(pixels[k + 1]), Float(pixels[k + 2]))
        }
        return (at(i, j) * (1 - s) + at(i + 1, j) * s) * (1 - t) + (at(i, j + 1) * (1 - s) + at(i + 1, j + 1) * s) * t
    }

    /// The colour half of the garment is darker than, and half lighter; per channel.
    var middleColour: SIMD3<Float> {
        var counts = [[Int]](repeating: [Int](repeating: 0, count: 256), count: 3)
        var total = 0
        for k in stride(from: 0, to: mask.isOn.count, by: 7) where mask.isOn[k] {
            let c = colour(at: Point2(Double(k % mask.width), Double(k / mask.width)))
            for i in 0..<3 { counts[i][Int(c[i])] += 1 }
            total += 1
        }
        func middle(_ count: [Int]) -> Float {
            var sum = 0
            return Float(count.firstIndex { sum += $0; return sum * 2 >= total } ?? 128)
        }
        return SIMD3(middle(counts[0]), middle(counts[1]), middle(counts[2]))
    }

    // MARK: - Upright

    /// Turns until left and right mirror each other best, and cuts off the floor around it.
    private static func upright(_ mask: Mask) -> (Mask, (along: Point2, start: Point2))? {
        var (low, high) = (SIMD2(Int.max, Int.max), SIMD2(-1, -1))
        for k in mask.isOn.indices where mask.isOn[k] {
            let p = SIMD2(k % mask.width, k / mask.width)
            low = pointwiseMin(low, p)
            high = pointwiseMax(high, p)
        }
        guard high.x > low.x + 50, high.y > low.y + 50 else { return nil }
        let middle = Point2(Double(low.x + high.x) / 2, Double(low.y + high.y) / 2)
        let pace = Double(max(high.x - low.x, high.y - low.y)) / 200
        var some: [Point2] = []
        for y in stride(from: Double(low.y), through: Double(high.y), by: pace) {
            for x in stride(from: Double(low.x), through: Double(high.x), by: pace) where mask[Int(x), Int(y)] { some.append((Point2(x, y) - middle) / pace) }
        }
        /// How many places have no partner on the other side.
        func lonely(_ degrees: Double) -> Double {
            let (c, s) = (cos(degrees * .pi / 180), sin(degrees * .pi / 180))
            let turned = some.map { Point2(c * $0.x + s * $0.y, -s * $0.x + c * $0.y) }
            let centre = turned.reduce(0) { $0 + $1.x } / Double(turned.count)
            var grid = [Double](repeating: 0, count: 360 * 360)
            for p in turned {                                                           // spread over four cells, so small turns count too
                let (x, y) = (clamp(p.x - centre + 179.5, 0, 358), clamp(p.y + 179.5, 0, 358))
                let (i, j) = (Int(x), Int(y))
                let (u, v) = (x - Double(i), y - Double(j))
                grid[j * 360 + i] += (1 - u) * (1 - v)
                grid[j * 360 + i + 1] += u * (1 - v)
                grid[(j + 1) * 360 + i] += (1 - u) * v
                grid[(j + 1) * 360 + i + 1] += u * v
            }
            var sum = 0.0
            for j in 0..<360 { for i in 0..<180 { sum += abs(grid[j * 360 + i] - grid[j * 360 + 359 - i]) } }
            return sum
        }
        func best(_ tries: [Double]) -> Double {
            var found = (angle: 0.0, value: Double.infinity)
            for angle in tries {
                let value = lonely(angle)
                if value < found.value { found = (angle, value) }
            }
            return found.angle
        }
        let rough = best((-14...14).map(Double.init))
        let angle = best((-4...4).map { rough + Double($0) * 0.25 })
        let along = Point2(cos(angle * .pi / 180), sin(angle * .pi / 180))
        func there(_ p: Point2) -> Point2 { Point2(along.x * p.x + along.y * p.y, -along.y * p.x + along.x * p.y) }
        var (least, most) = (Point2(repeating: .infinity), Point2(repeating: -.infinity))
        for p in some {
            least = pointwiseMin(least, there(p * pace))
            most = pointwiseMax(most, there(p * pace))
        }
        least -= Point2(repeating: 12 + 2 * pace)
        most += Point2(repeating: 12 + 2 * pace)
        let start = middle + Point2(along.x * least.x - along.y * least.y, along.y * least.x + along.x * least.y)
        let (w, h) = (Int(most.x - least.x) + 1, Int(most.y - least.y) + 1)
        var isOn = [Bool](repeating: false, count: w * h)
        for y in 0..<h {
            for x in 0..<w {
                let p = start + Point2(along.x * Double(x) - along.y * Double(y), along.y * Double(x) + along.x * Double(y))
                isOn[y * w + x] = mask[Int(p.x.rounded()), Int(p.y.rounded())]
            }
        }
        return (Mask(width: w, height: h, isOn: isOn), (along, start))
    }

    // MARK: - Corners

    private static let sides = [("l", 1.0), ("r", -1.0)]

    /// The rows and columns that the garment itself takes, without the space around it.
    private var box: (top: Double, left: Double, width: Double, height: Double) {
        let (xs, ys) = (outline.line.map(\.x), outline.line.map(\.y))
        let (left, right, top, low) = (xs.min() ?? 0, xs.max() ?? 0, ys.min() ?? 0, ys.max() ?? 0)
        return (top - 12, left - 12, right - left + 24, low - top + 24)
    }

    /// "_l" is the left side of who wears it: on the right in the photo of the front.
    private func markedTop() throws -> [String: Int] {
        let (line, (top, _, w, h)) = (outline.line, box)
        var across: [Double] = []
        for y in Int(top + 0.6 * h)..<Int(top + 0.9 * h) { for x in 0..<mask.width where mask[x, y] { across.append(Double(x)) } }
        across.sort()
        guard !across.isEmpty else { throw GarmentPhotoError.unreadable }
        let middle = across[across.count / 2]
        let notches = outline.notches(deeperThan: 0.015 * h).filter { line[$0.deepest].y > top + 0.12 * h }
        var at: [String: Int] = [:]
        for (side, sign) in Self.sides {
            let mine = notches.filter { (line[$0.deepest].x - middle) * sign > 0.08 * w && max(line[$0.start].y, line[$0.end].y) > top + 0.6 * h }
            guard let gap = mine.max(by: { $0.depth < $1.depth }) else { throw GarmentPhotoError.sleevesTooClose }
            // Of the two ends of the gap the low one is the hem; with long sleeves the one closest to the middle.
            let isFar = abs(line[gap.start].y - line[gap.end].y) > 0.25 * h
            func order(_ k: Int) -> Double { isFar ? -line[k].y : abs(line[k].x - middle) }
            let isStart = order(gap.start) <= order(gap.end)
            at["ketiak_\(side)"] = gap.deepest
            at["bawah_\(side)"] = isStart ? gap.start : gap.end
            at["lengan_dalam_\(side)"] = isStart ? gap.end : gap.start
        }
        guard let pitLeft = at["ketiak_l"], let pitRight = at["ketiak_r"] else { throw GarmentPhotoError.unreadable }
        let chest = abs(line[pitLeft].x - line[pitRight].x)
        for (side, sign) in Self.sides {
            func out(_ k: Int) -> Double { (line[k].x - middle) * sign }
            let near = line.indices.filter { line[$0].y < line[pitLeft].y && out($0) > 0.10 * chest && out($0) < 0.30 * chest }
            func value(_ k: Int) -> Double { -line[k].y + 0.25 * abs(line[k].x - middle) }
            guard let neck = near.max(by: { value($0) < value($1) }) else { throw GarmentPhotoError.unreadable }
            at["leher_\(side)"] = neck
        }
        for (side, sign) in Self.sides {
            guard let pit = at["ketiak_\(side)"], var neck = at["leher_\(side)"], let cuff = at["lengan_dalam_\(side)"], let hem = at["bawah_\(side == "r" ? "l" : "r")"] else { continue }
            let way = outline.way(pit, neck, over: cuff)
            let x = line[pit].x - sign * 0.035 * chest
            guard let shoulder = way.filter({ line[$0].y < line[pit].y }).min(by: { abs(line[$0].x - x) < abs(line[$1].x - x) }) else { throw GarmentPhotoError.unreadable }
            at["bahu_\(side)"] = shoulder
            if line[shoulder].y - line[neck].y > 0.28 * chest {                         // a hood on top: the neck is where it begins
                neck = outline.way(shoulder, neck).first { abs(line[$0].x - middle) < 0.18 * chest } ?? neck
                at["leher_\(side)"] = neck
            }
            // The two corners of the cuff: farthest along the sleeve, and to either side.
            let root = (line[pit] + line[shoulder]) / 2
            var along = line[cuff] - root
            var (inner, outer) = (cuff, cuff)
            for _ in 0..<3 {
                along /= max(along.length, 1e-9)
                let aside = Point2(along.y, -along.x) * sign                            // to the outside of the arm
                func farthest(_ side: Double) -> Int {
                    way.max { (line[$0] - root).dot(along + 1.2 * side * aside) < (line[$1] - root).dot(along + 1.2 * side * aside) } ?? cuff
                }
                (inner, outer) = (farthest(-1), farthest(1))
                along = (line[inner] + line[outer]) / 2 - root
            }
            (at["lengan_dalam_\(side)"], at["lengan_luar_\(side)"]) = (inner, outer)
            // The gap ends on a straight line around the garment; the corner of the hem is where the edge really turns.
            at["bawah_\(side)"] = outline.bend(outline.way(pit, hem, isLow: true))
        }
        return at
    }

    private func markedTrousers() throws -> [String: Int] {
        let (line, (top, left, w, h)) = (outline.line, box)
        let gaps = outline.notches(deeperThan: 0.02 * h).filter {
            abs(line[$0.deepest].x - left - w / 2) < 0.2 * w && min(line[$0.start].y, line[$0.end].y) > top + 0.6 * h
        }
        guard let gap = gaps.max(by: { $0.depth < $1.depth }) else { throw GarmentPhotoError.legsTooClose }
        let crotch = gap.deepest
        let isStart = line[gap.start].x < line[gap.end].x
        var at = ["pesak": crotch, "bawah_dalam_r": isStart ? gap.start : gap.end, "bawah_dalam_l": isStart ? gap.end : gap.start]
        for (side, sign) in Self.sides {
            let near = line.indices.filter { line[$0].y < top + 0.12 * h && (line[$0].x - line[crotch].x) * sign > 0 }
            func value(_ k: Int) -> Double { (line[k].x - line[crotch].x) * sign - 1.5 * line[k].y }
            guard let waist = near.max(by: { value($0) < value($1) }), let first = at["bawah_dalam_\(side)"] else { throw GarmentPhotoError.unreadable }
            let outer = outline.corner(outline.way(first, waist), along: Point2(0, 1), aside: Point2(sign, 0), most: 0.5 * w)
            at["pinggang_\(side)"] = waist
            at["bawah_luar_\(side)"] = outer
            at["bawah_dalam_\(side)"] = outline.corner(outline.way(outer, crotch, over: first), along: Point2(0, 1), aside: Point2(-sign, 0), most: 0.5 * w)
        }
        return at
    }

    // MARK: - Centimetres

    /// The sizes that `SewnGarment.top` or `.trousers` needs.
    public func sizes(isTop: Bool) -> [String: Double] {
        let cm = 100 * scale
        func far(_ a: String, _ b: String) -> Double { (mark(a) - mark(b)).length * cm }
        func both(_ value: (String) -> Double) -> Double { (value("l") + value("r")) / 2 }
        guard isTop else {
            let middle = (mark("pinggang_l") + mark("pinggang_r")) / 2
            let crotch = mark("pesak")
            let row = Int(middle.y + 0.68 * (crotch.y - middle.y))
            let low = Int(crotch.y + 0.02 / scale)
            func thigh(_ s: String) -> Double {
                let filled = (0..<mask.width).filter { mask[$0, low] }.map(Double.init)
                return abs(((s == "l" ? filled.filter { $0 > crotch.x }.max() : filled.filter { $0 < crotch.x }.min()) ?? crotch.x) - crotch.x) * cm
            }
            return [
                "lebar_pinggang": far("pinggang_l", "pinggang_r"), "lebar_pinggul": Double((0..<mask.width).count { mask[$0, row] }) * cm,
                "panjang": both { far("pinggang_\($0)", "bawah_luar_\($0)") }, "pesak": (crotch.y - middle.y) * cm,
                "lebar_paha": both(thigh), "lebar_bawah": both { far("bawah_dalam_\($0)", "bawah_luar_\($0)") },
            ]
        }
        let hem = (mark("bawah_l").y + mark("bawah_r").y) / 2
        func sleeve(_ s: String) -> Double {                                            // straight across at the armpit
            guard let shoulder = index["bahu_\(s)"], let cuff = index["lengan_luar_\(s)"] else { return 0 }
            let (way, pit) = ((mark("lengan_luar_\(s)") - mark("bahu_\(s)")), mark("ketiak_\(s)"))
            let path = outline.way(shoulder, cuff).map { outline.line[$0] - pit }
            return (path.min { abs($0.dot(way)) < abs($1.dot(way)) } ?? .zero).length * cm
        }
        let wide = both(sleeve)                                                         // a crumpled cuff is easily misread
        return [
            "lebar_dada": far("ketiak_l", "ketiak_r"), "panjang": both { (hem - mark("leher_\($0)").y) * cm }, "lebar_bahu": far("bahu_l", "bahu_r"),
            "panjang_lengan": both { far("bahu_\($0)", "lengan_luar_\($0)") }, "lebar_lengan": wide,
            "bukaan_lengan": clamp(both { far("lengan_dalam_\($0)", "lengan_luar_\($0)") }, 0.45 * wide, 1.05 * wide),
            "lebar_bawah": far("bawah_l", "bawah_r"), "lebar_kerah": far("leher_l", "leher_r"),
            "dalam_ketiak": both { (mark("ketiak_\($0)").y - mark("bahu_\($0)").y) * cm },
        ]
    }
}
