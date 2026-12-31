import Foundation

/// F9 – what somebody can scan. The raw values are the names of `KINDS` in `ml/scripts/item.py`, because the cut and the
/// fabric depend on it.
nonisolated enum ItemKind: String, Codable, CaseIterable, Identifiable, Sendable {
    case tshirt = "kaos"
    case sweater
    case shirt = "kemeja"
    case jacket = "jaket"
    case vest = "rompi"
    case trousers = "celana"
    case jeans
    case sportswear = "celana_olahraga"
    case shoes = "sepatu"
    case glasses = "kacamata"
    case watch = "jam"
    case hat = "topi"
    case bag = "tas"

    var id: String { rawValue }

    var title: String {
        switch self {
        case .tshirt: "Kaos"
        case .sweater: "Sweater"
        case .shirt: "Kemeja"
        case .jacket: "Jaket"
        case .vest: "Rompi"
        case .trousers: "Celana"
        case .jeans: "Jeans"
        case .sportswear: "Celana olahraga"
        case .shoes: "Sepatu"
        case .glasses: "Kacamata"
        case .watch: "Jam tangan"
        case .hat: "Topi"
        case .bag: "Tas"
        }
    }

    /// Fabric is photographed from above and sewn again; stiff things are scanned all around.
    var isFabric: Bool {
        switch self {
        case .tshirt, .sweater, .shirt, .jacket, .vest, .trousers, .jeans, .sportswear: true
        case .shoes, .glasses, .watch, .hat, .bag: false
        }
    }

    /// How to lay it down, or how to put it down.
    var advice: String {
        switch self {
        case .tshirt, .sweater, .shirt:
            "Gelar di lantai polos, ratain kusutnya. Lengannya agak buka, jangan nempel ke badan baju."
        case .jacket, .vest:
            "Gelar di lantai polos, resletingnya dirapetin. Lengannya agak buka."
        case .trousers, .jeans, .sportswear:
            "Gelar di lantai polos, ratain kusutnya. Kaki kirinya sama kanannya agak dibuka."
        case .shoes:
            "Taruh sepatu KANAN aja di meja yang terang. Yang kiri nanti dicerminin."
        case .glasses, .watch, .hat, .bag:
            "Taruh di meja yang terang dan nggak mengilap, jauh dari barang lain."
        }
    }
}
