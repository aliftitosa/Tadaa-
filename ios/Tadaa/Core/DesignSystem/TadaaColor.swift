import SwiftUI
import UIKit

/// Tadaa color tokens. Values come from the SDD ("Design token ke SwiftUI").
/// Views use these names only, never hex literals.
///
/// Two kinds of token:
/// - **Adaptive** (background, surfaces, text, accent): change with light/dark mode.
/// - **Brand fills** (lilac, lime, on-accent, paper): the same in both modes, because text on them
///   is always `tdOnAccent`, so contrast never changes.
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

    /// A color that follows the current appearance (system setting or the in-app override).
    init(light: UInt32, dark: UInt32, lightOpacity: CGFloat = 1, darkOpacity: CGFloat = 1) {
        self.init(uiColor: UIColor { traits in
            traits.userInterfaceStyle == .dark
                ? UIColor(tadaaHex: dark, alpha: darkOpacity)
                : UIColor(tadaaHex: light, alpha: lightOpacity)
        })
    }

    // MARK: Adaptive

    /// Main background.
    static let tdBackground = Color(light: 0xFBF8FF, dark: 0x141116)
    /// Cards, panels, tab bar.
    static let tdSurface = Color(light: 0xFFFFFF, dark: 0x211C25)
    /// Photo slots and cards placed on a surface.
    static let tdSurfaceRaised = Color(light: 0xF1EBFA, dark: 0x2C2632)
    /// Body text: 17:1 on light background, 16:1 on dark.
    static let tdText = Color(light: 0x141116, dark: 0xF7F3FA)
    /// Secondary text: 6.7:1 on light background, 8:1 on dark.
    static let tdTextMuted = Color(light: 0x5E5566, dark: 0xB7ADC0)
    /// Lilac for text, icons, rings, sliders and the app tint. Deeper in light mode (5.3:1 on the
    /// light background) because brand lilac is too pale to read on white.
    static let tdAccent = Color(light: 0x6B4FD8, dark: 0xC7B3FF)
    /// Thin borders.
    static let tdHairline = Color(light: 0x141116, dark: 0xF7F3FA, lightOpacity: 0.12, darkOpacity: 0.12)
    /// Drop shadows: softer in light mode.
    static let tdShadow = Color(light: 0x141116, dark: 0x000000, lightOpacity: 0.18, darkOpacity: 0.45)

    // MARK: Brand fills (same in both modes)

    /// Primary actions, selected tab, big cards. Put `tdOnAccent` text on it.
    static let tdLilac = Color(hex: 0xC7B3FF)
    /// Reserved for Tadaa! moments, stickers and acne highlights. Put `tdOnAccent` text on it.
    static let tdLime = Color(hex: 0xD9F56B)
    /// Text and icons on lilac, lime and paper.
    static let tdOnAccent = Color(hex: 0x1B1420)
    /// Instant-photo frames: always paper white, like a real print.
    static let tdPaper = Color(hex: 0xF7F3FA)
    /// Always-dark ink, for camera surroundings that must stay dark in light mode too.
    static let tdInk = Color(hex: 0x141116)

    // MARK: Brand moments

    /// Splash and launch screen background, same as the app icon. Keep it equal to the
    /// `LaunchBackground` colour asset, or the hand-off from launch screen to splash will flash.
    static let tdSplash = Color(light: 0xC7B3FF, dark: 0x141116)
}

private extension UIColor {
    convenience init(tadaaHex hex: UInt32, alpha: CGFloat) {
        self.init(
            red: CGFloat((hex >> 16) & 0xFF) / 255,
            green: CGFloat((hex >> 8) & 0xFF) / 255,
            blue: CGFloat(hex & 0xFF) / 255,
            alpha: alpha
        )
    }
}
