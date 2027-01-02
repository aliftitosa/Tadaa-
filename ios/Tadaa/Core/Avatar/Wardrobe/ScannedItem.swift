import Foundation

/// F9 – one item in the user's own wardrobe. Its folder has the photos or the 3D model; this is `barang.json` in it,
/// with the names that `ml/scripts/item.py` reads.
nonisolated struct ScannedItem: Codable, Identifiable, Hashable, Sendable {
    let id: UUID
    var name: String
    let kind: ItemKind
    let date: Date
    /// Metres per pixel of the photos; `nil` for a 3D model, which already is in metres.
    let scale: Double?
    /// What the camera saw of a sheet of white paper, 0...255. With it the lamp can be taken out of the colours.
    let white: [Double]?
    /// Centimetres, only when somebody knows them better than the photo.
    var sizes: [String: Double]?

    nonisolated enum CodingKeys: String, CodingKey {
        case id
        case name = "nama"
        case kind = "jenis"
        case date = "tanggal"
        case scale = "skala"
        case white = "putih"
        case sizes = "ukuran"
    }
}

/// The files in the folder of an item.
nonisolated enum ItemFile {
    static let about = "barang.json"
    static let front = "depan.jpg"
    static let frontMask = "depan_masker.png"
    static let back = "belakang.jpg"
    static let backMask = "belakang_masker.png"
    static let picture = "gambar.png"
    static let model = "model.usdz"
}
