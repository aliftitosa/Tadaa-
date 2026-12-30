import Foundation

/// One piece of the default wardrobe. `id` is the file name in `Resources/Avatar/Baju`,
/// made by `ml/notebooks/avatar/11_pasang_baju.ipynb`.
nonisolated struct Garment: Identifiable, Hashable, Sendable {

    let id: String
    let title: String

    static let tops = [
        Garment(id: "tshirt_regular", title: "Kaos"),
        Garment(id: "tshirt_slim", title: "Kaos slim"),
        Garment(id: "tshirt_boxy", title: "Kaos boxy"),
        Garment(id: "tshirt_oversized", title: "Kaos oversized"),
        Garment(id: "polo_regular", title: "Polo"),
        Garment(id: "kemeja_regular", title: "Kemeja"),
        Garment(id: "sweater_regular", title: "Sweater"),
    ]

    static let bottoms = [
        Garment(id: "jeans_regular_pendek", title: "Jeans pendek"),
        Garment(id: "jeans_regular_3-4", title: "Jeans 3/4"),
        Garment(id: "jeans_regular_full", title: "Jeans"),
        Garment(id: "jeans_slim_full", title: "Jeans slim"),
        Garment(id: "jeans_baggy_full", title: "Jeans baggy"),
        Garment(id: "jeans_barrel_full", title: "Jeans barrel"),
        Garment(id: "bahan_regular_full", title: "Celana bahan"),
        Garment(id: "jogger_regular_full", title: "Jogger"),
        Garment(id: "cargo_regular_full", title: "Cargo"),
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
