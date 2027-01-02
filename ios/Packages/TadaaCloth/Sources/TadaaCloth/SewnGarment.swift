import Foundation

/// A garment made the way a tailor makes it: flat pieces with their real size, sewn together.
/// The Swift side of `Garment` in `ml/scripts/cloth.py`; the two are tested against each other.
public struct SewnGarment: Sendable {
    /// Sewn points, metres. First where the simulation starts, later where it ended.
    public var points: [Point3] = []
    /// Triangles on the sewn points.
    let faces: [SIMD3<Int32>]
    /// The same triangles on the points of the flat pieces.
    let corner: [SIMD3<Int32>]
    let flat: [Point2]
    /// Which piece a flat point belongs to.
    let piece: [Int32]
    /// Flat point -> sewn point.
    let sewn: [Int32]
    let names: [String]
    let fabric: Fabric
    let sizes: [String: Double]
    /// Per triangle: 1, more in a collar or waistband.
    let stiff: [Double]
    /// Flat points along open edges.
    let hems: [String: [Int32]]
    /// Sewn points of a waistband.
    let hold: [Int32]
    let edges: [EdgeName: [Int32]]
    /// Nine moments while the body goes to its pose, for whatever is worn on top.
    var path: [[Point3]] = []

    var sewnCount: Int { Int(sewn.max() ?? -1) + 1 }
    var isTop: Bool { names.contains("belakang") }

    /// Which sewn points belong to these pieces; "depan" also means both halves of an open front.
    func on(_ wanted: String...) -> [Bool] {
        let mine = Set(names.indices.filter { k in wanted.contains { names[k] == $0 || names[k] == "\($0)_l" || names[k] == "\($0)_r" } })
        var result = [Bool](repeating: false, count: sewnCount)
        for k in flat.indices where mine.contains(Int(piece[k])) { result[Int(sewn[k])] = true }
        return result
    }

    /// Sews pieces together: edges that belong together become one line of points.
    init(pieces: [Piece], seams: [Seam], size: Double, fabric: Fabric, sizes: [String: Double],
         stiffness: (_ flat: [Point2], _ piece: [Int32], _ edges: [EdgeName: [Int32]]) -> (near: [Double], within: Double, much: Double),
         hems: (_ edges: [EdgeName: [Int32]]) -> [String: [Int32]], holds: Bool) {
        let find = Dictionary(uniqueKeysWithValues: pieces.map { ($0.name, $0) })
        func long(_ name: EdgeName) -> Double { Curves.length(find[name.piece]?.edge(name.edge) ?? []) }
        var counts: [EdgeName: Int] = [:]
        for seam in seams {
            let count = max(2, Int(((long(seam.one) + long(seam.two)) / 2 / size).rounded()))
            counts[seam.one] = count
            counts[seam.two] = count
        }
        var flat: [Point2] = [], faces: [SIMD3<Int32>] = [], owner: [Int32] = [], edges: [EdgeName: [Int32]] = [:]
        for (number, piece) in pieces.enumerated() {
            var outline: [Point2] = []
            var places: [(EdgeName, Int, Int)] = []
            for (name, line) in piece.edges {
                let key = EdgeName(piece.name, name)
                let count = counts[key] ?? max(2, Int((Curves.length(line) / size).rounded()))
                places.append((key, outline.count, count))
                outline += Curves.even(line, count).dropLast()
            }
            let start = Int32(flat.count)
            for (key, first, count) in places {
                edges[key] = (0...count).map { start + Int32((first + $0) % outline.count) }
            }
            let (points, triangles) = Triangulation.fill(outline, size: size)
            // Pieces are drawn as seen from the front; those behind and around the arm are turned to face outwards.
            let isFacing = piece.name.hasPrefix("depan") || piece.name.hasPrefix("kerahdepan")
            faces += triangles.map { isFacing ? SIMD3($0.x + start, $0.y + start, $0.z + start) : SIMD3($0.z + start, $0.y + start, $0.x + start) }
            flat += points
            owner += [Int32](repeating: Int32(number), count: points.count)
        }
        var parent = flat.indices.map { Int32($0) }
        func root(_ k: Int32) -> Int32 {
            var k = k
            while parent[Int(k)] != k {
                parent[Int(k)] = parent[Int(parent[Int(k)])]
                k = parent[Int(k)]
            }
            return k
        }
        for seam in seams {
            let (a, b) = (edges[seam.one] ?? [], edges[seam.two] ?? [])
            for (i, j) in zip(a, seam.isTurned ? b.reversed() : b) { parent[Int(root(i))] = root(j) }
        }
        var numbers: [Int32: Int32] = [:]
        let sewn = flat.indices.map { k -> Int32 in
            let r = root(Int32(k))
            if let known = numbers[r] { return known }
            numbers[r] = Int32(numbers.count)
            return Int32(numbers.count - 1)
        }
        let (near, within, much) = stiffness(flat, owner, edges)
        self.flat = flat
        corner = faces
        self.faces = faces.map { SIMD3(sewn[Int($0.x)], sewn[Int($0.y)], sewn[Int($0.z)]) }
        piece = owner
        self.sewn = sewn
        names = pieces.map(\.name)
        self.fabric = fabric
        self.sizes = sizes
        stiff = faces.map { near[Int($0.x)] < within && near[Int($0.y)] < within && near[Int($0.z)] < within ? much : 1 }
        self.edges = edges
        self.hems = hems(edges)
        hold = holds ? Array(Set(flat.indices.filter { near[$0] < within }.map { sewn[$0] })).sorted() : []
    }

    /// How far every flat point lies from an edge of its own piece.
    static func distances(_ flat: [Point2], _ piece: [Int32], to edges: [Int: [Int32]]) -> [Double] {
        let trees = edges.mapValues { NearestPoints($0.map { Point3(flat[Int($0)].x, flat[Int($0)].y, 0) }) }
        return flat.indices.map { k in trees[Int(piece[k])]?.distance(to: Point3(flat[k].x, flat[k].y, 0), reach: 0.05) ?? 9 }
    }
}
