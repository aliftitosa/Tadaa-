import SwiftUI

/// The Tadaa! peacock: six separate feathers and one dot, read together as a peacock fanning its tail.
/// Drawn from the same numbers as the app icon (`docs/brand/icon-any.svg`), in a 1024-point design space.
struct TadaaMark: View {
    var pose: TadaaMarkPose = .icon

    @Environment(\.colorScheme) private var colorScheme

    var body: some View {
        Canvas { context, size in
            let side = min(size.width, size.height)
            context.translateBy(x: (size.width - side) / 2, y: (size.height - side) / 2)
            context.scaleBy(x: side / Geometry.canvas, y: side / Geometry.canvas)
            drawFeathers(in: context)
            drawHead(in: context)
            drawSparkles(in: context)
        }
        .aspectRatio(1, contentMode: .fit)
        .accessibilityHidden(true)
    }

    // MARK: Drawing

    private func drawFeathers(in context: GraphicsContext) {
        // Outer feathers first, so when folded the middle pair sits on top.
        for feather in Geometry.feathers.sorted(by: { abs($0.angle) > abs($1.angle) }) {
            var c = context
            c.translateBy(x: Geometry.hub.x, y: Geometry.hub.y)
            c.rotate(by: .degrees(feather.angle * pose.openness))
            c.translateBy(x: 0, y: -feather.gap)

            let shape = Self.featherPath(length: feather.length, width: feather.width)
            let colors = feather.isLime ? Palette.lime : Palette.lilac
            c.fill(shape, with: .linearGradient(Gradient(colors: colors),
                                                startPoint: CGPoint(x: 0, y: -feather.length),
                                                endPoint: .zero))
            c.stroke(shape, with: .color(Palette.ink), style: StrokeStyle(lineWidth: Geometry.stroke, lineJoin: .round))

            let eyeY = -feather.length * 0.74
            c.fill(Self.circle(x: 0, y: eyeY, r: feather.width * 0.27), with: .color(Palette.ink))
            c.fill(Self.circle(x: 0, y: eyeY, r: feather.width * 0.115),
                   with: .color(feather.isLime ? Palette.lilac[1] : Palette.lime[1]))
        }
    }

    private func drawHead(in context: GraphicsContext) {
        let r = Geometry.headRadius * max(0, pose.head)
        guard r > 0.5 else { return }
        // Ink on lilac in light mode; ink on ink would vanish, so lilac in dark mode.
        let color = colorScheme == .dark ? Palette.lilac[1] : Palette.ink
        context.fill(Self.circle(x: Geometry.head.x, y: Geometry.head.y, r: r), with: .color(color))
    }

    private func drawSparkles(in context: GraphicsContext) {
        let scale = max(0, pose.sparkle)
        guard scale > 0.01 else { return }
        for sparkle in Geometry.sparkles {
            var c = context
            c.translateBy(x: sparkle.x, y: sparkle.y)
            c.scaleBy(x: scale, y: scale)
            let shape = Self.sparklePath(radius: sparkle.radius)
            c.fill(shape, with: .linearGradient(Gradient(colors: Palette.lime),
                                                startPoint: CGPoint(x: 0, y: -sparkle.radius),
                                                endPoint: CGPoint(x: 0, y: sparkle.radius)))
            c.stroke(shape, with: .color(Palette.ink), style: StrokeStyle(lineWidth: 9 / max(scale, 0.3), lineJoin: .round))
        }
    }

    // MARK: Shapes

    /// Teardrop feather: pointed tip at the origin, round top at `-length`.
    private static func featherPath(length l: Double, width w: Double) -> Path {
        var p = Path()
        p.move(to: .zero)
        p.addCurve(to: CGPoint(x: -0.5 * w, y: -0.84 * l),
                   control1: CGPoint(x: -0.12 * w, y: -0.33 * l), control2: CGPoint(x: -0.6 * w, y: -0.58 * l))
        p.addCurve(to: CGPoint(x: 0.5 * w, y: -0.84 * l),
                   control1: CGPoint(x: -0.4 * w, y: -1.03 * l), control2: CGPoint(x: 0.4 * w, y: -1.03 * l))
        p.addCurve(to: .zero,
                   control1: CGPoint(x: 0.6 * w, y: -0.58 * l), control2: CGPoint(x: 0.12 * w, y: -0.33 * l))
        p.closeSubpath()
        return p
    }

    /// Four-point star centred on the origin.
    private static func sparklePath(radius s: Double) -> Path {
        let k = s * 0.18
        var p = Path()
        p.move(to: CGPoint(x: 0, y: -s))
        p.addQuadCurve(to: CGPoint(x: s, y: 0), control: CGPoint(x: k, y: -k))
        p.addQuadCurve(to: CGPoint(x: 0, y: s), control: CGPoint(x: k, y: k))
        p.addQuadCurve(to: CGPoint(x: -s, y: 0), control: CGPoint(x: -k, y: k))
        p.addQuadCurve(to: CGPoint(x: 0, y: -s), control: CGPoint(x: -k, y: -k))
        p.closeSubpath()
        return p
    }

    private static func circle(x: Double, y: Double, r: Double) -> Path {
        Path(ellipseIn: CGRect(x: x - r, y: y - r, width: r * 2, height: r * 2))
    }
}

// MARK: - Design numbers (same as the icon SVG)

private extension TadaaMark {
    struct Feather {
        let angle: Double, length: Double, width: Double, gap: Double, isLime: Bool
    }
    struct Sparkle {
        let x: Double, y: Double, radius: Double
    }

    enum Geometry {
        static let canvas = 1024.0
        static let hub = CGPoint(x: 512, y: 719.4)
        static let head = CGPoint(x: 512, y: 817.5)
        static let headRadius = 55.7
        static let stroke = 17.8
        /// Left to right: lime, lilac, lime, lilac, lime, lilac.
        static let feathers = [
            Feather(angle: -75, length: 356.5, width: 153.8, gap: 60.2, isLime: true),
            Feather(angle: -45, length: 440.1, width: 169.3, gap: 60.2, isLime: false),
            Feather(angle: -15, length: 506.9, width: 184.9, gap: 60.2, isLime: true),
            Feather(angle: 15, length: 506.9, width: 184.9, gap: 60.2, isLime: false),
            Feather(angle: 45, length: 440.1, width: 169.3, gap: 60.2, isLime: true),
            Feather(angle: 75, length: 356.5, width: 153.8, gap: 60.2, isLime: false),
        ]
        static let sparkles = [
            Sparkle(x: 150, y: 210, radius: 62),
            Sparkle(x: 880, y: 215, radius: 46),
            Sparkle(x: 948, y: 430, radius: 30),
        ]
    }

    /// Feather shading uses lighter and darker tones of the brand lilac and lime only.
    enum Palette {
        static let ink = Color.tdInk
        static let lime = [Color(hex: 0xEEFFB0), Color(hex: 0xD9F56B), Color(hex: 0xB5D646)]
        static let lilac = [Color(hex: 0xE6DDFF), Color(hex: 0xC7B3FF), Color(hex: 0xA48CF0)]
    }
}

#Preview("Icon pose") {
    TadaaMark()
        .frame(width: 240, height: 240)
        .padding()
        .background(Color.tdSplash)
}

#Preview("Celebrating") {
    TadaaMark(pose: .celebrating)
        .frame(width: 240, height: 240)
        .padding()
        .background(Color.tdSplash)
}
