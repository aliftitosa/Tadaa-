import Foundation

/// A colour as people see it on screen (sRGB, 0...1).
nonisolated struct AvatarColor: Codable, Hashable, Sendable {
    var red: Double
    var green: Double
    var blue: Double

    /// Scales the light, not the numbers, so dark and light colours keep their character.
    func brightened(by factor: Double) -> AvatarColor {
        func scale(_ value: Double) -> Double { pow(min(1, pow(value, 2.2) * factor), 1 / 2.2) }
        return AvatarColor(red: scale(red), green: scale(green), blue: scale(blue))
    }
}

nonisolated struct NamedAvatarColor: Identifiable, Sendable {
    let name: String
    let color: AvatarColor

    var id: String { name }

    init(_ name: String, _ hex: UInt32) {
        self.name = name
        color = AvatarColor(
            red: Double(hex >> 16 & 0xFF) / 255, green: Double(hex >> 8 & 0xFF) / 255, blue: Double(hex & 0xFF) / 255
        )
    }

    static let skins = [
        NamedAvatarColor("Porselen", 0xF1D3BD), NamedAvatarColor("Gading", 0xE3BC9C),
        NamedAvatarColor("Langsat", 0xD2A27D), NamedAvatarColor("Sawo muda", 0xBC8860),
        NamedAvatarColor("Sawo matang", 0x9F6E49), NamedAvatarColor("Cokelat", 0x7F5436),
        NamedAvatarColor("Cokelat tua", 0x5C3B27), NamedAvatarColor("Gelap", 0x3E281C),
    ]

    static let hairs = [
        NamedAvatarColor("Hitam", 0x1E1816), NamedAvatarColor("Cokelat tua", 0x3A2A22),
        NamedAvatarColor("Cokelat", 0x5D4030), NamedAvatarColor("Karamel", 0x8A5F3C),
        NamedAvatarColor("Pirang", 0xC29B62), NamedAvatarColor("Merah bata", 0x7A3426),
        NamedAvatarColor("Abu-abu", 0x8E8B88), NamedAvatarColor("Putih", 0xDAD7D2),
    ]
}

/// One hairstyle. `id` is the file name in `Resources/Avatar/Tampilan`, made by
/// `ml/notebooks/avatar/15_kulit_dan_rambut.ipynb` from the MakeHuman system assets (CC0).
nonisolated struct Hairstyle: Identifiable, Hashable, Sendable {
    let id: String
    let title: String

    static let all = [
        Hairstyle(id: "rambut_short01", title: "Pendek"),
        Hairstyle(id: "rambut_short02", title: "Pendek berponi"),
        Hairstyle(id: "rambut_short04", title: "Klimis"),
        Hairstyle(id: "rambut_short03", title: "Pixie"),
        Hairstyle(id: "rambut_afro01", title: "Kribo"),
        Hairstyle(id: "rambut_bob02", title: "Bob"),
        Hairstyle(id: "rambut_bob01", title: "Bob miring"),
        Hairstyle(id: "rambut_ponytail01", title: "Kuncir kuda"),
        Hairstyle(id: "rambut_braid01", title: "Kepang"),
        Hairstyle(id: "rambut_long01", title: "Panjang"),
    ]
}

/// What makes the avatar look like somebody, apart from the shape of the body.
nonisolated struct Appearance: Codable, Equatable, Sendable {
    /// `nil` means no hair.
    var hairstyleID: String? = Hairstyle.all[0].id
    var skin = NamedAvatarColor.skins[3].color
    var hair = NamedAvatarColor.hairs[0].color
}
