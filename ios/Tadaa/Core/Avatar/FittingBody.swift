import Foundation
import TadaaCloth

/// F8 – the user's body as clothes feel it, from the same file as the avatar.
nonisolated struct FittingBody: Sendable {
    let wearer: Wearer
    /// Centimetres around the chest, hips and so on, with the names of `ml/scripts/shape.py`.
    let sizes: [String: Double]
    /// Metres between the floor and the bare feet: the soles of the shoes.
    let sole: Float
    /// Changes with every new avatar.
    let stamp: String

    init(_ archive: Archive, stamp: String) throws {
        wearer = try Wearer(archive)
        sizes = try JSONDecoder().decode([String: Double].self, from: archive.data("badan/ukuran.json"))
        sole = Float(sizes["alas"] ?? 0)
        self.stamp = stamp
    }
}
