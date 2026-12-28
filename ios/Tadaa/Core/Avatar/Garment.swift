import Foundation

/// One piece of the default wardrobe. `id` is the file name in `Resources/Avatar/Baju`,
/// made by `ml/notebooks/avatar/14_pasang_baju.ipynb`.
nonisolated struct Garment: Identifiable, Hashable, Sendable {

    nonisolated enum Slot: Sendable {
        case top, bottom
    }

    let id: String
    let slot: Slot
    let title: String

    static let tops = [
        Garment(id: "tshirt_regular", slot: .top, title: "Kaos"),
        Garment(id: "tshirt_slim", slot: .top, title: "Kaos slim"),
        Garment(id: "tshirt_boxy", slot: .top, title: "Kaos boxy"),
        Garment(id: "tshirt_oversized", slot: .top, title: "Kaos oversized"),
        Garment(id: "polo_regular", slot: .top, title: "Polo"),
        Garment(id: "kemeja_regular", slot: .top, title: "Kemeja"),
        Garment(id: "sweater_regular", slot: .top, title: "Sweater"),
    ]

    static let bottoms = [
        Garment(id: "jeans_regular_pendek", slot: .bottom, title: "Jeans pendek"),
        Garment(id: "jeans_regular_3-4", slot: .bottom, title: "Jeans 3/4"),
        Garment(id: "jeans_regular_full", slot: .bottom, title: "Jeans"),
        Garment(id: "jeans_slim_full", slot: .bottom, title: "Jeans slim"),
        Garment(id: "jeans_baggy_full", slot: .bottom, title: "Jeans baggy"),
        Garment(id: "jeans_barrel_full", slot: .bottom, title: "Jeans barrel"),
        Garment(id: "bahan_regular_full", slot: .bottom, title: "Celana bahan"),
        Garment(id: "jogger_regular_full", slot: .bottom, title: "Jogger"),
        Garment(id: "cargo_regular_full", slot: .bottom, title: "Cargo"),
    ]

    /// Worn underneath, and visible while something else is missing.
    static let innerwearFile = "dalaman"
}

/// What the avatar wears.
nonisolated struct Outfit: Codable, Equatable, Sendable {
    var topID = Garment.tops[0].id
    var bottomID = Garment.bottoms[0].id

    /// Falls back to the first one when a saved garment no longer exists.
    var top: Garment { Garment.tops.first { $0.id == topID } ?? Garment.tops[0] }
    var bottom: Garment { Garment.bottoms.first { $0.id == bottomID } ?? Garment.bottoms[0] }
}
