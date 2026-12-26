import Foundation

/// How far along the Tadaa! mark is. All values run 0...1 (springs may overshoot a little).
nonisolated struct TadaaMarkPose: Equatable, Sendable {
    /// Whole mark size and opacity.
    var grow: Double = 1
    /// 0 = every feather folded behind the middle one, 1 = tail fanned open.
    var openness: Double = 1
    /// The dot under the middle feather (the peacock's head, and the dot of "!").
    var head: Double = 1
    /// Lime sparkles around the tail. The app icon has none.
    var sparkle: Double = 0

    /// Matches the app icon.
    static let icon = TadaaMarkPose()
    /// First frame of the splash: one folded feather, nothing else.
    static let folded = TadaaMarkPose(grow: 0, openness: 0, head: 0, sparkle: 0)
    /// Last frame of the splash.
    static let celebrating = TadaaMarkPose(sparkle: 1)
}
