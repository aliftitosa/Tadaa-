import SwiftUI

/// Tadaa color tokens. Values come from the SDD ("Design token ke SwiftUI").
/// Views use these names only, never hex literals.
extension Color {
    init(hex: UInt32, opacity: Double = 1) {
        self.init(
            .sRGB,
            red: Double((hex >> 16) & 0xFF) / 255,
            green: Double((hex >> 8) & 0xFF) / 255,
            blue: Double(hex & 0xFF) / 255,
            opacity: opacity
        )
    }

    /// Main background.
    static let tdInk = Color(hex: 0x141116)
    /// Cards, panels, tab bar.
    static let tdSurface = Color(hex: 0x211C25)
    /// Photo slots and cards placed on a surface.
    static let tdSurfaceRaised = Color(hex: 0x2C2632)
    static let tdText = Color(hex: 0xF7F3FA)
    /// Secondary text, 8:1 contrast on ink.
    static let tdTextMuted = Color(hex: 0xB7ADC0)
    /// Primary actions, selected tab, selected shade ring.
    static let tdLilac = Color(hex: 0xC7B3FF)
    /// Reserved for Tadaa! moments, stickers and acne highlights.
    static let tdLime = Color(hex: 0xD9F56B)
    /// Text on lilac and lime.
    static let tdOnAccent = Color(hex: 0x1B1420)
    /// Thin borders on dark surfaces.
    static let tdHairline = Color(hex: 0xF7F3FA, opacity: 0.12)
}
