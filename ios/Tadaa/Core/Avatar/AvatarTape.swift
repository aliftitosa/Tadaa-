import Foundation
import simd

/// Measures the avatar without its full mesh: only the skin points a measuring tape would touch.
/// `avatar_ukuran.json` is written by `ml/notebooks/avatar/10_kirim_postur.ipynb`.
nonisolated struct AvatarTape: Sendable {

    typealias Point = SIMD3<Double>

    /// In the order the measurements are returned.
    var measures: [BodyMeasure] { rules.map(\.measure) }
    var axisCount: Int { down.count }

    private let rules: [Rule]
    private let base: [Point]
    private let down: [[Point]]     // per axis: where each point moves at value -1
    private let up: [[Point]]       // per axis: where each point moves at value 1
    private let front: [Int]        // points down the front of the body, from hip to head
    private let back: [Int]

    static func load(from bundle: Bundle = .main) throws -> AvatarTape {
        guard let url = bundle.url(forResource: "avatar_ukuran", withExtension: "json") else {
            throw AvatarError.missingMeasurements
        }
        return try AvatarTape(data: Data(contentsOf: url))
    }

    init(data: Data) throws {
        let file = try JSONDecoder().decode(File.self, from: data)

        // Each row holds x, y, z on the base body, then the movement for every shape.
        func column(_ index: Int) throws -> [Point] {
            try file.titik.map { row in
                guard row.count == (file.bentuk.count + 1) * 3 else { throw AvatarError.missingMeasurements }
                return Point(row[index * 3], row[index * 3 + 1], row[index * 3 + 2])
            }
        }
        func shape(_ name: String) throws -> [Point] {
            guard let index = file.bentuk.firstIndex(of: name) else { throw AvatarError.missingBlendShapes }
            return try column(index + 1)
        }

        base = try column(0)
        down = try BodyShape.axes.map { try shape($0.down) }
        up = try BodyShape.axes.map { try shape($0.up) }
        rules = try file.ukuran.map { entry in
            guard let measure = BodyMeasure(rawValue: entry.nama), let kind = Kind(rawValue: entry.jenis),
                  entry.titik.count >= 2, entry.titik.allSatisfy(file.titik.indices.contains)
            else { throw AvatarError.missingMeasurements }
            return Rule(measure: measure, kind: kind, points: entry.titik)
        }
        guard (file.garis.depan + file.garis.belakang).allSatisfy(file.titik.indices.contains),
              rules.contains(where: { $0.measure == .height })
        else { throw AvatarError.missingMeasurements }
        front = file.garis.depan
        back = file.garis.belakang
    }

    func measure(_ shape: BodyShape) -> BodyMeasurements {
        Dictionary(uniqueKeysWithValues: zip(measures, measure(points(for: shape.values))))
    }

    func points(for values: [Double]) -> [Point] {
        var points = base
        for (axis, value) in values.enumerated() where value != 0 {
            move(&points, axis: axis, value: value, amount: abs(value))
        }
        return points
    }

    /// Moves the points along one axis, towards the end that `value` is on.
    func move(_ points: inout [Point], axis: Int, value: Double, amount: Double) {
        let movement = value < 0 ? down[axis] : up[axis]
        for index in points.indices {
            points[index] += movement[index] * amount
        }
    }

    /// How far the avatar's front and back are from the outline in the photo, in centimetres.
    /// Where the person stood does not matter, so the average difference is taken out.
    func misses(of points: [Point], from outline: BodyOutline, bodyHeight: Double) -> [Double] {
        guard let tall = rules.first(where: { $0.measure == .height }) else { return [] }
        let floor = points[tall.points[0]].y
        let height = max(0.5, points[tall.points[1]].y - floor)
        func share(_ index: Int) -> Double { (points[index].y - floor) / height }

        let misses = front.map { points[$0].z * 100 - outline.front(at: share($0)) * bodyHeight }
            + back.map { points[$0].z * 100 - outline.back(at: share($0)) * bodyHeight }
        let average = misses.reduce(0, +) / Double(max(1, misses.count))
        return misses.map { $0 - average }
    }

    /// Centimetres, in the order of `measures`.
    func measure(_ points: [Point]) -> [Double] {
        rules.map { rule in
            let path = rule.points
            var length = 0.0
            switch rule.kind {
            case .around, .straight:
                for step in 1..<path.count {
                    length += simd_distance(points[path[step - 1]], points[path[step]])
                }
                if rule.kind == .around {
                    length += simd_distance(points[path[path.count - 1]], points[path[0]])
                }
            case .vertical:
                length = points[path[1]].y - points[path[0]].y
            }
            return length * 100
        }
    }
}

nonisolated private enum Kind: String, Sendable {
    case around = "lingkar"
    case vertical = "tegak"
    case straight = "jarak"
}

nonisolated private struct Rule: Sendable {
    let measure: BodyMeasure
    let kind: Kind
    let points: [Int]
}

nonisolated private struct File: Decodable {
    nonisolated struct Entry: Decodable {
        let nama: String
        let jenis: String
        let titik: [Int]
    }

    nonisolated struct Outline: Decodable {
        let depan: [Int]
        let belakang: [Int]
    }

    let bentuk: [String]
    let ukuran: [Entry]
    let garis: Outline
    let titik: [[Double]]
}
