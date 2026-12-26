import SwiftUI

/// Shown once each time the app opens, right after the system launch screen (same background colour,
/// so there is no flash). The peacock fans its tail open: the "Tadaa!" moment. About 1.7 s, then
/// `onFinished` runs. With Reduce Motion on, the open mark shows briefly with no movement.
struct SplashView: View {
    var onFinished: () -> Void

    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @State private var isPlaying = false

    var body: some View {
        ZStack {
            Color.tdSplash.ignoresSafeArea()

            Group {
                if reduceMotion {
                    TadaaMark(pose: .icon)
                } else {
                    KeyframeAnimator(initialValue: TadaaMarkPose.folded, trigger: isPlaying) { pose in
                        TadaaMark(pose: pose)
                            .scaleEffect(0.6 + 0.4 * pose.grow)
                            .opacity(min(1, pose.grow * 1.5))
                    } keyframes: { _ in
                        KeyframeTrack(\.grow) {
                            SpringKeyframe(1, duration: 0.3, spring: .snappy)
                        }
                        KeyframeTrack(\.openness) {
                            LinearKeyframe(0, duration: 0.2)
                            SpringKeyframe(1, duration: 0.7, spring: .bouncy(duration: 0.6, extraBounce: 0.15))
                        }
                        KeyframeTrack(\.head) {
                            LinearKeyframe(0, duration: 0.5)
                            SpringKeyframe(1, duration: 0.45, spring: .bouncy(duration: 0.4, extraBounce: 0.25))
                        }
                        KeyframeTrack(\.sparkle) {
                            LinearKeyframe(0, duration: 0.7)
                            SpringKeyframe(1, duration: 0.5, spring: .bouncy(duration: 0.4, extraBounce: 0.2))
                        }
                    }
                }
            }
            .frame(width: 260, height: 260)
        }
        .accessibilityElement(children: .ignore)
        .accessibilityLabel("Tadaa!")
        .task {
            isPlaying = true
            try? await Task.sleep(for: reduceMotion ? .milliseconds(500) : .milliseconds(1700))
            onFinished()
        }
    }
}

#Preview {
    SplashView {}
}
