import Foundation
import simd

/// Measures the avatar without its full mesh: only the skin points a measuring tape would touch.
/// `avatar_ukuran.json` is written by `ml/notebooks/avatar/10_kirim_ke_iphone.ipynb`.
nonisolated struct AvatarTape: Sendable {

    typealias Point = SIMD3<Double>

    /// In the order the measurements are returned.
    var measures: [BodyMeasure] { rules.map(\.measure) }
    var axisCount: Int { down.count }

    private let rules: [Rule]
    private let base: [Point]
    private let down: [[Point]]     // per axis: where each point moves at value -1
    private let up: [[Point]]       // per axis: where each point moves at value 1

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

    let bentuk: [String]
    let ukuran: [Entry]
    let titik: [[Double]]
}
