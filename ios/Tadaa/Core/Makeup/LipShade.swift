/// A lipstick shade from Tadaa's own palette (not linked to real products in the MVP).
nonisolated struct LipShade: Identifiable, Hashable, Sendable {
    let id: String
    let name: String
    let hex: UInt32
    let finish: LipFinish

    var red: Double { Double((hex >> 16) & 0xFF) / 255 }
    var green: Double { Double((hex >> 8) & 0xFF) / 255 }
    var blue: Double { Double(hex & 0xFF) / 255 }

    static let palette: [LipShade] = [
        LipShade(id: "nude-santai", name: "Nude santai", hex: 0xB9786B, finish: .matte),
        LipShade(id: "mauve-kalem", name: "Mauve kalem", hex: 0xA0616E, finish: .satin),
        LipShade(id: "rose-kondangan", name: "Rose kondangan", hex: 0xC4536A, finish: .satin),
        LipShade(id: "bata-hangat", name: "Bata hangat", hex: 0xA3472F, finish: .matte),
        LipShade(id: "merah-berani", name: "Merah berani", hex: 0xB3122E, finish: .matte),
        LipShade(id: "berry-malam", name: "Berry malam", hex: 0x6E1F3D, finish: .satin),
    ]
}
