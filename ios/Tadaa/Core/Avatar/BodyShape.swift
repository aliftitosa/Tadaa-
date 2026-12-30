import Foundation

/// Adjustments for one body part. Raw values match the shape names in `avatar.usdz` (`pinggang_turun`, `pinggang_naik`).
nonisolated enum BodyDetail: String, CaseIterable, Codable, Sendable {
    case waist = "pinggang"
    case hip = "pinggul"
    case chest = "dada"
    case thigh = "paha"
    case calf = "betis"
    case ankle = "pergelangan_kaki"
    case upperArm = "lengan_atas"
    case forearm = "lengan_bawah"
    case wrist = "pergelangan_tangan"
    case shoulder = "bahu"
    case upperLegLength = "panjang_paha"
    case lowerLegLength = "panjang_betis"
    case upperArmLength = "panjang_lengan_atas"
    case lowerArmLength = "panjang_lengan_bawah"
    case torsoLength = "panjang_badan"
    case belly = "perut"
    case seat = "bokong"
    case upperBack = "punggung"
    case neck = "leher"
    case lean = "badan"

    /// How somebody stands and carries their body. Only a photo from the side can tell; a measuring tape cannot.
    var isPosture: Bool {
        switch self {
        case .belly, .seat, .upperBack, .neck, .lean: true
        default: false
        }
    }
}

/// The body of the avatar. Each value runs from -1 to 1; 0 is the base body.
/// The avatar file has one blend shape per end, so a value only ever drives one of its two shapes.
nonisolated struct BodyShape: Codable, Equatable, Sendable {
    var height = 0.0
    var girth = 0.0
    var silhouette = 0.0
    var details: [BodyDetail: Double] = [:]

    nonisolated private enum CodingKeys: String, CodingKey {
        case height, girth, silhouette, details
    }

    /// The two blend shapes one value moves between.
    nonisolated struct Axis: Sendable {
        let down: String
        let up: String
    }

    /// One axis per value, in the order of `values`. Names come from notebook 10.
    static let axes: [Axis] = [
        Axis(down: "pendek", up: "tinggi"),
        Axis(down: "kurus", up: "berisi"),
        Axis(down: "feminin", up: "maskulin"),
    ] + BodyDetail.allCases.map { Axis(down: "\($0.rawValue)_turun", up: "\($0.rawValue)_naik") }

    /// Positions in `values` that belong to posture.
    static let postureAxes = Set(BodyDetail.allCases.indices.filter { BodyDetail.allCases[$0].isPosture }.map { $0 + 3 })

    var values: [Double] {
        [height, girth, silhouette] + BodyDetail.allCases.map { details[$0] ?? 0 }
    }

    /// Blend shape name in `avatar.usdz` → weight 0...1.
    var weights: [String: Float] {
        var weights: [String: Float] = [:]
        for (axis, value) in zip(Self.axes, values) {
            weights[axis.down] = Float(min(1, max(0, -value)))
            weights[axis.up] = Float(min(1, max(0, value)))
        }
        return weights
    }
}

extension BodyShape {

    /// `values` in the order of `axes`.
    nonisolated init(values: [Double]) {
        self.init()
        height = values[0]
        girth = values[1]
        silhouette = values[2]
        details = Dictionary(uniqueKeysWithValues: zip(BodyDetail.allCases, values.dropFirst(3)))
    }

    /// Shapes saved before the avatar had body details still open.
    nonisolated init(from decoder: any Decoder) throws {
        let container = try decoder.container(keyedBy: CodingKeys.self)
        self.init()
        height = try container.decode(Double.self, forKey: .height)
        girth = try container.decode(Double.self, forKey: .girth)
        silhouette = try container.decode(Double.self, forKey: .silhouette)
        details = try container.decodeIfPresent([BodyDetail: Double].self, forKey: .details) ?? [:]
    }
}
