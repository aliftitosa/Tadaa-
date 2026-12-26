import SwiftUI

/// Shown each time the app opens, right after the system launch screen (same background colour,
/// so there is no flash). The peacock fans its tail open, then "Tadaa!" pops up out of the water
/// with a splash. About 2.3 s, then `onFinished` runs. With Reduce Motion on, the finished scene
/// shows briefly with no movement.
struct SplashView: View {
    var onFinished: () -> Void

    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @State private var isPlaying = false

    var body: some View {
        ZStack {
            Color.tdSplash.ignoresSafeArea()

            if reduceMotion {
                scene(.finished)
            } else {
                KeyframeAnimator(initialValue: SplashPose.start, trigger: isPlaying) { pose in
                    scene(pose)
                } keyframes: { _ in
                    KeyframeTrack(\.mark.grow) {
                        SpringKeyframe(1, duration: 0.3, spring: .snappy)
                    }
                    KeyframeTrack(\.mark.openness) {
                        LinearKeyframe(0, duration: 0.2)
                        SpringKeyframe(1, duration: 0.7, spring: .bouncy(duration: 0.6, extraBounce: 0.15))
                    }
                    KeyframeTrack(\.mark.head) {
                        LinearKeyframe(0, duration: 0.45)
                        SpringKeyframe(1, duration: 0.45, spring: .bouncy(duration: 0.4, extraBounce: 0.25))
                    }
                    KeyframeTrack(\.mark.sparkle) {
                        LinearKeyframe(0, duration: 0.65)
                        SpringKeyframe(1, duration: 0.5, spring: .bouncy(duration: 0.4, extraBounce: 0.2))
                    }
                    // "Tadaa!" shoots up out of the water, overshoots, settles.
                    KeyframeTrack(\.wordRise) {
                        LinearKeyframe(0, duration: 0.85)
                        SpringKeyframe(1, duration: 0.6, spring: .bouncy(duration: 0.5, extraBounce: 0.3))
                    }
                    // Stretch while rising, squash on landing.
                    KeyframeTrack(\.wordStretch) {
                        LinearKeyframe(1, duration: 0.85)
                        CubicKeyframe(1.18, duration: 0.14)
                        CubicKeyframe(0.9, duration: 0.16)
                        SpringKeyframe(1, duration: 0.3, spring: .bouncy)
                    }
                    KeyframeTrack(\.splash) {
                        LinearKeyframe(0, duration: 0.95)
                        CubicKeyframe(1, duration: 0.65)
                    }
                }
            }
        }
        .accessibilityElement(children: .ignore)
        .accessibilityLabel("Tadaa!")
        .task {
            isPlaying = true
            try? await Task.sleep(for: reduceMotion ? .milliseconds(600) : .milliseconds(2300))
            onFinished()
        }
    }

    private func scene(_ pose: SplashPose) -> some View {
        VStack(spacing: 0) {
            TadaaMark(pose: pose.mark)
                .frame(width: 300, height: 300)
                .scaleEffect(0.6 + 0.4 * pose.mark.grow)
                .opacity(min(1, pose.mark.grow * 1.5))
            SplashWordmark(rise: pose.wordRise, stretch: pose.wordStretch, splash: pose.splash)
                .padding(.top, -60)
        }
    }
}

#Preview {
    SplashView {}
}
