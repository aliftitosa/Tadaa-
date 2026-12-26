import Foundation

/// Every value the splash animates, so one keyframe timeline drives the whole scene.
nonisolated struct SplashPose: Equatable, Sendable {
    var mark: TadaaMarkPose = .folded
    /// 0 = "Tadaa!" fully under the water line, 1 = risen to its place (springs past 1 a little).
    var wordRise: Double = 0
    /// Vertical stretch of the word: >1 while it shoots up, <1 as it lands.
    var wordStretch: Double = 1
    /// 0...1 progress of the splash rays, droplets and ripple. 0 and 1 both draw nothing.
    var splash: Double = 0

    static let start = SplashPose()
    static let finished = SplashPose(mark: .celebrating, wordRise: 1, wordStretch: 1, splash: 0)
}
