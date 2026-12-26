import SwiftUI

/// Light/dark choice in Profile. `system` follows the iPhone's own setting.
enum AppearanceMode: String, CaseIterable, Identifiable {
    case system, light, dark

    var id: String { rawValue }

    var title: LocalizedStringKey {
        switch self {
        case .system: "Ikuti iPhone"
        case .light: "Terang"
        case .dark: "Gelap"
        }
    }

    /// `nil` lets the system decide.
    var colorScheme: ColorScheme? {
        switch self {
        case .system: nil
        case .light: .light
        case .dark: .dark
        }
    }
}
