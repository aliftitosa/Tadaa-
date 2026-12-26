import SwiftUI

/// "Tadaa!" rising out of an invisible water line, with a splash of rays, droplets and a ripple.
/// Ink on lilac in light mode; lilac with a lime "!" on ink in dark mode (same as the brand wordmarks).
struct SplashWordmark: View {
    var rise: Double
    var stretch: Double
    var splash: Double

    @Environment(\.colorScheme) private var colorScheme

    private let wordHeight: CGFloat = 84
    /// Room above the word so the overshoot is not clipped.
    private let headroom: CGFloat = 48
    private let burstSize = CGSize(width: 520, height: 400)

    var body: some View {
        word
            .scaleEffect(x: 1, y: stretch, anchor: .bottom)
            .offset(y: (1 - rise) * (wordHeight + 8))
            .frame(height: wordHeight, alignment: .bottom)
            .padding(.top, headroom)
            .clipped()                       // the bottom edge is the water line
            .background {
                // A canvas larger than the word, centred on it, so rays can fly past its edges.
                let top = burstSize.height / 2 - (headroom + wordHeight) / 2
                SplashBurst(progress: splash, color: accent,
                            waterLine: top + headroom + wordHeight, wordCentre: top + headroom + wordHeight / 2)
                    .frame(width: burstSize.width, height: burstSize.height)
            }
    }

    private var word: some View {
        let isDark = colorScheme == .dark
        let name = Text("Tadaa").foregroundStyle(isDark ? Color.tdLilac : Color.tdInk)
        let bang = Text("!").foregroundStyle(isDark ? Color.tdLime : Color.tdInk)
        return Text("\(name)\(bang)")
            .font(.tdDisplay(72))
            .dynamicTypeSize(.large)         // a logo, not body text: keep its size fixed
            .fixedSize()
    }

    /// Ink on lilac, lime on ink: both pass contrast.
    private var accent: Color { colorScheme == .dark ? .tdLime : .tdInk }
}

/// Rays that shoot out and fade, droplets thrown up in arcs, and a ripple on the water line.
private struct SplashBurst: View {
    var progress: Double
    var color: Color
    var waterLine: CGFloat
    var wordCentre: CGFloat

    var body: some View {
        Canvas { context, size in
            let t = progress
            guard t > 0.001, t < 0.999 else { return }
            let fade = 1 - t
            let cx = size.width / 2

            // Rays: a crown of short strokes moving outward from the word.
            let rays: [Double] = [-170, -150, -128, -108, -90, -72, -52, -30, -10]
            for (i, deg) in rays.enumerated() {
                let a = Angle.degrees(deg).radians
                let inner = 74 + 70 * t + (i % 2 == 0 ? 0 : 10)
                let length = 30 * (1 - t) + 6
                let from = CGPoint(x: cx + cos(a) * inner * 1.5, y: wordCentre + sin(a) * inner)
                let to = CGPoint(x: cx + cos(a) * (inner + length) * 1.5, y: wordCentre + sin(a) * (inner + length))
                var ray = Path(); ray.move(to: from); ray.addLine(to: to)
                context.stroke(ray, with: .color(color.opacity(fade)), style: StrokeStyle(lineWidth: 6, lineCap: .round))
            }

            // Droplets: thrown up from the water line, falling back.
            let drops: [(dx: Double, up: Double, r: Double)] = [(-120, 120, 7), (-70, 160, 5), (75, 150, 6), (130, 110, 7), (20, 175, 4)]
            for d in drops {
                let x = cx + d.dx * t * 1.2
                let y = waterLine - (d.up * 2 * t - d.up * 1.6 * t * t)
                let r = d.r * (1 - t * 0.4)
                context.fill(Path(ellipseIn: CGRect(x: x - r, y: y - r, width: r * 2, height: r * 2)), with: .color(color.opacity(fade)))
            }

            // Ripple: a flat ellipse spreading on the water line.
            let rw = 120 + 120 * t, rh = 10 + 8 * t
            context.stroke(Path(ellipseIn: CGRect(x: cx - rw, y: waterLine - rh / 2, width: rw * 2, height: rh)),
                           with: .color(color.opacity(fade * 0.7)), lineWidth: 3)
        }
        .allowsHitTesting(false)
        .accessibilityHidden(true)
    }
}

#Preview("Mid splash") {
    SplashWordmark(rise: 1.05, stretch: 1.1, splash: 0.35)
        .padding(40)
        .background(Color.tdSplash)
}
