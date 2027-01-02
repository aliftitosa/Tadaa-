import SwiftUI

/// App-wide navigation state. Features switch tabs through this instead of owning navigation.
@Observable
final class AppRouter {
    var selectedTab: AppTab = .home
}

nonisolated enum AppStorageKey {
    static let hasCompletedOnboarding = "hasCompletedOnboarding"
    static let appearance = "appearance"
    static let hasAvatar = "hasAvatar"
    static let bodyShape = "bodyShape"
    static let bodyHeight = "bodyHeight"
    static let outfit = "outfit"
    static let avatarAppearance = "avatarAppearance"
    static let wornItems = "wornItems"
}
