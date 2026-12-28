import Foundation

/// Everything the avatar can be measured for, in centimetres. Raw values match `avatar_ukuran.json`.
nonisolated enum BodyMeasure: String, CaseIterable, Identifiable, Sendable {
    case height
    case chest
    case waist
    case hip
    case shoulderBreadth = "shoulder-breadth"
    case armLength = "arm-length"
    case bicep
    case forearm
    case wrist
    case legLength = "leg-length"
    case thigh
    case calf
    case ankle

    var id: String { rawValue }

    var title: LocalizedStringResource {
        switch self {
        case .height: "Tinggi"
        case .chest: "Lingkar dada"
        case .waist: "Lingkar pinggang"
        case .hip: "Lingkar pinggul"
        case .shoulderBreadth: "Lebar bahu"
        case .armLength: "Panjang lengan"
        case .bicep: "Lingkar lengan atas"
        case .forearm: "Lingkar lengan bawah"
        case .wrist: "Lingkar pergelangan tangan"
        case .legLength: "Panjang kaki"
        case .thigh: "Lingkar paha"
        case .calf: "Lingkar betis"
        case .ankle: "Lingkar pergelangan kaki"
        }
    }

    /// How far the correction slider goes.
    var range: ClosedRange<Double> {
        switch self {
        case .height: 140...195
        case .chest: 70...130
        case .waist: 55...130
        case .hip: 75...135
        case .shoulderBreadth: 27...44
        case .armLength: 40...60
        case .bicep: 19...42
        case .forearm: 17...32
        case .wrist: 12...20
        case .legLength: 60...95
        case .thigh: 38...72
        case .calf: 26...50
        case .ankle: 17...29
        }
    }

    /// Lengths that grow along with the body height.
    static let followsHeight: [BodyMeasure] = [.shoulderBreadth, .armLength, .legLength]
}

typealias BodyMeasurements = [BodyMeasure: Double]
