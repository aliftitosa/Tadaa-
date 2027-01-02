import Foundation

/// The photo of a garment becomes its fabric: all pieces next to each other in one picture.
public struct Print: Sendable {
    public let width: Int
    public let height: Int
    /// Four bytes per pixel, the first row is the top.
    public let pixels: [UInt8]
    /// Where the pattern of every piece starts, in pixels from the left; and pixels per metre.
    let origin: [Double]
    let fine: Double

    /// Without a photo of the back the front is used there too: right for stripes and plain fabric, not for a print.
    /// `light`: how much the colours of the photo have to change to be those in white light.
    init(_ g: SewnGarment, front: GarmentPhoto, back: GarmentPhoto?, light: SIMD3<Float>, most: Int = 4096) {
        let gap = 0.004
        var boxes: [(half: Double, high: Double)] = []
        for number in g.names.indices {
            let mine = g.flat.indices.filter { g.piece[$0] == Int32(number) }.map { g.flat[$0] }
            boxes.append(((mine.map { abs($0.x) }.max() ?? 0) + gap, (mine.map(\.y).max() ?? 0) + 2 * gap))
        }
        let long = boxes.reduce(0) { $0 + 2 * $1.half }
        let fine = min(2000, Double(most) / long)                                      // the photo has 0.5 mm per pixel
        let (w, h) = (Int((long * fine).rounded(.up)), Int(((boxes.map(\.high).max() ?? 0) * fine).rounded(.up)))
        var pixels = [UInt8](repeating: 255, count: w * h * 4)
        var (origin, left) = ([Double](), 0.0)
        // Bytes are not light: the gain works on light, so it goes through a table.
        let table = (0..<3).map { channel in
            (0..<256).map { value -> UInt8 in UInt8(clamp(255 * pow(min(1, pow(Double(value) / 255, 2.2) * Double(light[channel])), 1 / 2.2), 0, 255).rounded()) }
        }
        for (number, name) in g.names.enumerated() {
            let (half, high) = boxes[number]
            let (first, last) = (Int(left * fine), min(w, Int((left + 2 * half) * fine)))
            origin.append((left + half) * fine)
            left += 2 * half
            let isBehind = name.hasPrefix("belakang")
            let photo = isBehind ? back ?? front : front
            let parts: [(photo: GarmentPhoto, bend: Bend)]
            if name.hasPrefix("kerah") {
                parts = []
            } else if name.hasPrefix("lengan") {
                parts = [(front, g.sleeve(name, isFront: true, front, isTurned: false)), (back ?? front, g.sleeve(name, isFront: false, back ?? front, isTurned: back != nil))]
            } else {
                let isTurned = isBehind && back != nil
                parts = [(photo, g.isTop ? g.trunk(name, photo, isTurned: isTurned) : g.leg(name, photo, isTurned: isTurned))]
            }
            let plain = parts.isEmpty ? photo.middleColour : .zero
            // A coarse grid is enough for a smooth bend.
            let step = 24
            let (columns, rows) = ((last - first) / step + 2, h / step + 2)
            let grids = parts.map { part in
                (0..<columns * rows).map { part.bend(Point2(Double($0 % columns * step) / fine - half, Double($0 / columns * step) / fine)) }
            }
            for row in 0..<min(h, Int(high * fine)) {
                let (j, t) = (row / step, Double(row % step) / Double(step))
                for column in 0..<last - first {
                    let (i, s) = (column / step, Double(column % step) / Double(step))
                    func colour(_ k: Int) -> SIMD3<Float> {
                        let (a, b) = (j * columns + i, (j + 1) * columns + i)
                        let one = grids[k][a] * (1 - s) + grids[k][a + 1] * s
                        let two = grids[k][b] * (1 - s) + grids[k][b + 1] * s
                        return parts[k].photo.colour(at: one * (1 - t) + two * t)
                    }
                    var c = plain
                    if parts.count == 1 {
                        c = colour(0)
                    } else if parts.count == 2 {
                        // One half of a sleeve is seen from the front, the other from behind; softly from one to the other.
                        let x = (Double(column) / fine - half) * (name.hasSuffix("_r") ? 1 : -1)
                        let front = Float(clamp(0.5 - x / 0.012, 0, 1))
                        if front > 0 { c += colour(0) * front }
                        if front < 1 { c += colour(1) * (1 - front) }
                    }
                    let place = ((h - 1 - row) * w + first + column) * 4
                    for k in 0..<3 { pixels[place + k] = table[k][Int(clamp(Double(c[k]).rounded(), 0, 255))] }
                }
            }
        }
        (width, height, self.pixels, self.origin, self.fine) = (w, h, pixels, origin, fine)
    }

    /// Texture coordinates: from the left and from the bottom, 0...1.
    func place(_ p: Point2, piece: Int) -> SIMD2<Float> {
        SIMD2(Float((p.x * fine + origin[piece]) / Double(width)), Float(p.y * fine / Double(height)))
    }
}

/// Which places of the pattern are which places in the photo.
private struct Pairs {
    var pattern: [Point2] = []
    var photo: [Point2] = []
    mutating func add(_ a: [Point2], _ b: [Point2], count: Int = 14) {
        pattern += Curves.even(a, count)
        photo += Curves.even(b, count)
    }
    var bend: Bend { Bend(from: pattern, to: photo) }
}

private extension GarmentPhoto {
    func path(_ a: String, _ b: String) -> [Point2] {
        guard let i = index[a], let j = index[b] else { return [mark(a), mark(b)] }
        return outline.way(i, j, isLow: a.hasPrefix("bawah") && b.hasPrefix("bawah")).map { outline.line[$0] }
    }

    /// The seam of the sleeve, which has no outline.
    func hole(_ s: String, _ sign: Double) -> [Point2] {
        let (a, b) = (mark("ketiak_\(s)"), mark("bahu_\(s)"))
        let inwards = Point2(-sign * 0.10 * abs(b.y - a.y), 0)
        return Curves.bezier([a, 0.35 * a + 0.65 * Point2(b.x, a.y) + 0.6 * inwards, 0.5 * (a + b) + inwards, b])
    }
}

private extension SewnGarment {
    func edge(_ piece: String, _ name: String) -> [Point2] { (edges[EdgeName(piece, name)] ?? []).map { flat[Int($0)] } }

    static func upwards(_ line: [Point2]) -> [Point2] { (line.first?.y ?? 0) < (line.last?.y ?? 0) ? line : line.reversed() }

    /// In a photo of the back, left and right have changed places.
    static func side(_ s: String, _ isTurned: Bool) -> String { isTurned ? (s == "l" ? "r" : "l") : s }

    func trunk(_ name: String, _ photo: GarmentPhoto, isTurned: Bool) -> Bend {
        var pairs = Pairs()
        let sides = name.hasSuffix("_l") ? ["l"] : name.hasSuffix("_r") ? ["r"] : ["l", "r"]
        for s in sides {
            let q = Self.side(s, isTurned)
            let sign = photo.mark("bahu_\(q)").x > photo.mark("bahu_\(q == "r" ? "l" : "r")").x ? 1.0 : -1.0
            // On the right the pattern goes the other way round.
            func line(_ e: String) -> [Point2] { s == "r" ? edge(name, "\(e)_\(s)").reversed() : edge(name, "\(e)_\(s)") }
            pairs.add(line("side"), photo.path("bawah_\(q)", "ketiak_\(q)"))
            pairs.add(line("hole"), photo.hole(q, sign))
            pairs.add(line("top"), photo.path("bahu_\(q)", "leher_\(q)"))
        }
        let top = (photo.mark("leher_l") + photo.mark("leher_r")) / 2
        let low = (photo.mark("bawah_l") + photo.mark("bawah_r")) / 2
        let ring = edge(name, "collar")
        let (highest, lowest) = (ring.map(\.y).max() ?? 0, ring.map(\.y).min() ?? 0)
        pairs.add(ring, ring.map { Point2(top.x + $0.x / photo.scale * (isTurned ? -1 : 1), top.y + (highest - $0.y) / photo.scale) })
        let hem = edge(name, "hem").sorted { $0.x < $1.x }
        let below = Curves.even(photo.path("bawah_\(Self.side("r", isTurned))", "bawah_\(Self.side("l", isTurned))"), 28)
        pairs.add(hem, sides.count == 2 ? below : sides[0] == "l" ? Array(below[14...]) : Array(below[...14]))
        // The middle front stays straight.
        let (a, b) = (Point2(0, 0), Point2(0, lowest))
        let drop = Point2(0, (highest - lowest) / photo.scale)
        for t in steps(0.08, 0.92, 9) {
            pairs.pattern.append(a * (1 - t) + b * t)
            pairs.photo.append(low * (1 - t) + (top + drop) * t)
        }
        return pairs.bend
    }

    func sleeve(_ name: String, isFront: Bool, _ photo: GarmentPhoto, isTurned: Bool) -> Bend {
        var pairs = Pairs()
        let q = Self.side(String(name.suffix(1)), isTurned)
        let kind = isFront ? "front" : "back"
        let high = flat.indices.filter { names[Int(piece[$0])] == name }.map { flat[$0].y }.max() ?? 0
        let under = Self.upwards(edge(name, "under_\(kind)"))
        let sign = photo.mark("bahu_\(q)").x > photo.mark("bahu_\(q == "r" ? "l" : "r")").x ? 1.0 : -1.0
        pairs.add(Self.upwards(edge(name, "cap_\(kind)")), photo.hole(q, sign))
        pairs.add(under, photo.path("lengan_dalam_\(q)", "ketiak_\(q)"))
        pairs.add([.zero, Point2(0, high)], photo.path("lengan_luar_\(q)", "bahu_\(q)"))
        pairs.add([.zero, under.first ?? .zero], [photo.mark("lengan_luar_\(q)"), photo.mark("lengan_dalam_\(q)")])
        return pairs.bend
    }

    func leg(_ name: String, _ photo: GarmentPhoto, isTurned: Bool) -> Bend {
        var pairs = Pairs()
        let q = Self.side(String(name.suffix(1)), isTurned)
        let waist = (photo.mark("pinggang_l") + photo.mark("pinggang_r")) / 2
        let inside = Self.upwards(edge(name, "inside"))
        pairs.add(Self.upwards(edge(name, "outside")), photo.path("bawah_luar_\(q)", "pinggang_\(q)"))
        pairs.add(inside, photo.path("bawah_dalam_\(q)", "pesak"))
        pairs.add(Self.upwards(edge(name, "middle")), [photo.mark("pesak"), waist])
        pairs.add(edge(name, "top").sorted { abs($0.x) < abs($1.x) }, [waist, photo.mark("pinggang_\(q)")])
        let low = edge(name, "low")
        if let first = low.first, let last = low.last, let start = inside.first {
            pairs.add((first - start).length < (last - start).length ? low : low.reversed(), [photo.mark("bawah_dalam_\(q)"), photo.mark("bawah_luar_\(q)")])
        }
        return pairs.bend
    }
}
