import SwiftUI

/// The Tadaa! peacock: five separate feathers and one dot, read together as a peacock and as "!".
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
        // Outer feathers first, so when folded the middle one sits on top.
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
            c.stroke(shape, with: .color(Palette.ink), style: StrokeStyle(lineWidth: 16, lineJoin: .round))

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
        static let hub = CGPoint(x: 512, y: 720)
        static let head = CGPoint(x: 512, y: 836)
        static let headRadius = 50.0
        static let feathers = [
            Feather(angle: -68, length: 350, width: 140, gap: 70, isLime: true),
            Feather(angle: -34, length: 420, width: 160, gap: 70, isLime: false),
            Feather(angle: 0, length: 470, width: 180, gap: 70, isLime: true),
            Feather(angle: 34, length: 420, width: 160, gap: 70, isLime: false),
            Feather(angle: 68, length: 350, width: 140, gap: 70, isLime: true),
        ]
        static let sparkles = [
            Sparkle(x: 236, y: 250, radius: 70),
            Sparkle(x: 812, y: 268, radius: 50),
            Sparkle(x: 870, y: 470, radius: 34),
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
