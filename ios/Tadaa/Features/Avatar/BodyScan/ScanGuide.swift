import SwiftUI

/// Dotted lines over the camera image that act out what to do next.
struct ScanGuide: View {

    let model: BodyScanViewModel

    var body: some View {
        switch model.phase {
        case .face(.behind, let hint):
            BehindGuide(isGood: hint == nil, progress: model.faceProgress)
        case .face(let pose, let hint):
            FaceGuide(pose: pose, isGood: hint == nil, progress: model.faceProgress)
        case .introducingBody:
            BodyGuide(move: .stepBack, isGood: false)
        case .instructing(let pose):
            BodyGuide(move: pose == .front ? .stepBack : .turn(to: pose), isGood: false)
        case .posing(let pose, let hint):
            BodyGuide(move: Self.move(for: hint, pose: pose), isGood: hint == nil)
        case .counting(let pose, _):
            BodyGuide(move: .hold(pose), isGood: true)
        default:
            EmptyView()
        }
    }

    private static func move(for hint: BodyHint?, pose: BodyPose) -> BodyGuide.Move {
        switch hint {
        case .noPerson, .stepBack, .tooClose: pose == .front ? .stepBack : .hold(pose)
        case .comeCloser, .faceHidden: .comeCloser(pose)
        case .turnSideways, .rightShoulderNear, .leftShoulderNear: .turn(to: pose)
        default: .hold(pose)
        }
    }
}

/// Time that runs from 0 to 1 and then rests, over and over, so a movement is shown again and again.
private struct Rehearsal<Content: View>: View {
    let isMoving: Bool
    @ViewBuilder let content: (Double) -> Content

    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @State private var start = Date.now

    var body: some View {
        TimelineView(.animation(paused: !isMoving || reduceMotion)) { timeline in
            content(isMoving && !reduceMotion ? Self.share(at: timeline.date.timeIntervalSince(start)) : 1)
        }
    }

    private static func share(at seconds: Double) -> Double {
        let round = max(0, seconds).truncatingRemainder(dividingBy: 2.6)
        let raw = min(1, max(0, (round - 0.3) / 1.3))
        return raw * raw * (3 - 2 * raw)            // starts and stops gently
    }
}

private enum Dots {
    /// Where the user's own left is on the screen: 1 is the right side, -1 the left side. The preview is a mirror.
    static let userLeft: CGFloat = -1

    static func style(_ size: CGFloat) -> StrokeStyle {
        StrokeStyle(lineWidth: size, lineCap: .round, lineJoin: .round, dash: [0.01, size * 2.3])
    }

    static func arrowHead(at tip: CGPoint, direction: Double, size: CGFloat) -> Path {
        Path { path in
            path.addLines([direction - 0.6, direction + 0.6].flatMap { (angle: Double) -> [CGPoint] in
                [tip, CGPoint(x: tip.x - size * CGFloat(cos(angle)), y: tip.y - size * CGFloat(sin(angle))), tip]
            })
        }
    }
}

// MARK: - Face

/// A dotted head to put the face in. It turns the way the user should turn.
private struct FaceGuide: View {
    let pose: FacePose
    let isGood: Bool
    let progress: Double

    var body: some View {
        Rehearsal(isMoving: pose != .front && !isGood) { share in
            Canvas { context, size in
                draw(in: &context, size: size, share: share)
            }
        }
        .id(pose)
        .accessibilityHidden(true)
    }

    private func draw(in context: inout GraphicsContext, size: CGSize, share: Double) {
        let nod: Double = pose.nod * share * .pi / 180
        let turn: Double = (pose.guideStart + (pose.turn - pose.guideStart) * share) * .pi / 180
        let zoom: Double = pose == .near ? 1 + 0.55 * share : pose == .closed ? 1.55 : 1
        let lids: Double = pose == .closed ? 0.08 - 0.15 * share : 0.08        // eyelids that sink
        let middle = CGPoint(x: size.width / 2, y: size.height / 2)
        let radiusY = size.height * CGFloat(0.23 * zoom)        // the check in `FaceHint` expects this size
        let radiusX = radiusY * 0.74
        let outerX = radiusX * CGFloat(1 + 0.25 * sin(turn) * sin(turn))        // a head is deeper than it is wide
        let color = isGood ? Color.tdLime : Color.tdLilac
        let head = Path(ellipseIn: CGRect(
            x: middle.x - outerX, y: middle.y - radiusY, width: outerX * 2, height: radiusY * 2
        ))

        // Everything outside the head is darker, so it is clear where the face belongs.
        var outside = Path(CGRect(origin: .zero, size: size))
        outside.addPath(head)
        context.fill(outside, with: .color(Color.tdInk.opacity(0.5)), style: FillStyle(eoFill: true))

        // A point on the head, in radians: `side` to the user's left, `up` to the top.
        func place(side: Double, up: Double, out: Double = 1) -> CGPoint {
            let sideways: Double = out * cos(up) * sin(side + turn)
            let forwards: Double = out * cos(up) * cos(side + turn)
            let upwards: Double = sin(up) * cos(nod) + forwards * sin(nod)
            return CGPoint(x: middle.x + Dots.userLeft * radiusX * CGFloat(sideways), y: middle.y - radiusY * CGFloat(upwards))
        }
        func line(_ points: [CGPoint]) -> Path { Path { $0.addLines(points) } }

        let steps = stride(from: 0.0, through: 1.0, by: 0.05)
        let centre = line(steps.map { step in
            let up = 1.2 - 2.4 * step
            let nose = max(0, 1 - abs(up + 0.18) / 0.22)        // sticks out, which shows the turn best
            return place(side: 0, up: up, out: 1 + 0.35 * nose)
        })
        let mouth = line(steps.map { step in
            let sag: Double = 0.06 * sin(Double.pi * step)
            return place(side: 0.7 * step - 0.35, up: -0.58 - sag)
        })
        let eyes = [-0.75, 0.25].map { (from: Double) -> Path in
            line(steps.map { step in
                let arch: Double = lids * sin(Double.pi * step)
                return place(side: from + 0.5 * step, up: 0.16 + arch)
            })
        }

        context.stroke(head, with: .color(color), style: Dots.style(6))
        for part in [centre, mouth] + eyes {
            context.stroke(part, with: .color(color.opacity(0.75)), style: Dots.style(3))
        }

        for side in [-Double.pi / 2, Double.pi / 2] where cos(side + turn) > 0.25 {
            let ear = place(side: side, up: 0.02)
            let earSize = CGSize(width: radiusX * 0.3 * CGFloat(cos(side + turn)), height: radiusY * 0.3)
            let shape = Path(ellipseIn: CGRect(
                x: ear.x - earSize.width / 2, y: ear.y - earSize.height / 2, width: earSize.width, height: earSize.height
            ))
            context.stroke(shape, with: .color(color.opacity(0.75)), style: Dots.style(3))
        }

        if pose.isNod, !isGood {
            // An arrow next to the head, up or down.
            let way: CGFloat = pose == .up ? -1 : 1
            let x = middle.x + outerX * 1.25
            let tip = CGPoint(x: x, y: middle.y + way * radiusY * 0.45)
            let arrow = Path { path in
                path.move(to: CGPoint(x: x, y: middle.y - way * radiusY * 0.45))
                path.addLine(to: tip)
            }
            context.stroke(arrow, with: .color(color), style: Dots.style(6))
            context.stroke(
                Dots.arrowHead(at: tip, direction: Double(way) * .pi / 2, size: 20),
                with: .color(color), style: StrokeStyle(lineWidth: 6, lineCap: .round, lineJoin: .round)
            )
        }

        if pose.turn != 0, !isGood {
            // An arrow under the chin, in the direction of the turn.
            let way = pose.turn > 0 ? Dots.userLeft : -Dots.userLeft
            let from = CGPoint(x: middle.x - way * radiusX * 0.5, y: middle.y + radiusY * 1.16)
            let tip = CGPoint(x: middle.x + way * radiusX * 1.05, y: middle.y + radiusY * 0.98)
            let bend = CGPoint(x: middle.x + way * radiusX * 0.5, y: middle.y + radiusY * 1.3)
            let arrow = Path { path in
                path.move(to: from)
                path.addQuadCurve(to: tip, control: bend)
            }
            context.stroke(arrow, with: .color(color), style: Dots.style(6))
            context.stroke(
                Dots.arrowHead(at: tip, direction: Double(atan2(tip.y - bend.y, tip.x - bend.x)), size: 20),
                with: .color(color), style: StrokeStyle(lineWidth: 6, lineCap: .round, lineJoin: .round)
            )
        }

        if progress > 0 {
            context.stroke(
                head.trimmedPath(from: 0, to: min(1, progress)), with: .color(Color.tdLime),
                style: StrokeStyle(lineWidth: 7, lineCap: .round)
            )
        }
    }
}

// MARK: - Behind the head

/// Seen from above: a dotted head, and the phone that travels around it to the back.
private struct BehindGuide: View {
    let isGood: Bool
    let progress: Double

    var body: some View {
        Rehearsal(isMoving: !isGood) { share in
            Canvas { context, size in
                draw(in: &context, size: size, share: share)
            }
        }
        .accessibilityHidden(true)
    }

    private func draw(in context: inout GraphicsContext, size: CGSize, share: Double) {
        let color = isGood ? Color.tdLime : Color.tdLilac
        let middle = CGPoint(x: size.width / 2, y: size.height * 0.42)
        let radius = size.width * 0.17
        let orbit = size.width * 0.34

        // 0 is in front of the nose, which points down the screen; 180 is behind the head.
        func place(_ degrees: Double, _ distance: CGFloat) -> CGPoint {
            let angle = degrees * Double.pi / 180
            return CGPoint(
                x: middle.x + Dots.userLeft * distance * CGFloat(sin(angle)), y: middle.y + distance * CGFloat(cos(angle))
            )
        }

        context.fill(Path(CGRect(origin: .zero, size: size)), with: .color(Color.tdInk.opacity(0.5)))
        let head = Path(ellipseIn: CGRect(
            x: middle.x - radius * 0.82, y: middle.y - radius, width: radius * 1.64, height: radius * 2
        ))
        let nose = Path { $0.addLines([place(-13, radius), place(0, radius * 1.25), place(13, radius)]) }
        context.fill(head, with: .color(color.opacity(0.12)))
        context.stroke(head, with: .color(color), style: Dots.style(6))
        context.stroke(nose, with: .color(color), style: Dots.style(4))

        let way = Path { path in
            path.addLines(stride(from: 0.0, through: 180, by: 4).map { place($0, orbit) })
        }
        context.stroke(way, with: .color(color.opacity(0.5)), style: Dots.style(3))

        let degrees = 180 * share
        let centre = place(degrees, orbit)
        let across = CGFloat(cos(degrees * Double.pi / 180))
        let down = -Dots.userLeft * CGFloat(sin(degrees * Double.pi / 180))
        let half = radius * 0.45
        let phone = Path { path in
            path.move(to: CGPoint(x: centre.x - across * half, y: centre.y - down * half))
            path.addLine(to: CGPoint(x: centre.x + across * half, y: centre.y + down * half))
        }
        context.stroke(phone, with: .color(color), style: StrokeStyle(lineWidth: 12, lineCap: .round))

        if progress > 0 {
            context.stroke(
                head.trimmedPath(from: 0, to: min(1, progress)), with: .color(Color.tdLime),
                style: StrokeStyle(lineWidth: 7, lineCap: .round)
            )
        }
    }
}

// MARK: - Body

/// A dotted body that steps back or turns the way the user should.
private struct BodyGuide: View {

    enum Move: Hashable {
        case stepBack
        case comeCloser(BodyPose)
        case turn(to: BodyPose)
        case hold(BodyPose)
    }

    let move: Move
    let isGood: Bool

    var body: some View {
        Rehearsal(isMoving: isMoving) { share in
            Canvas { context, size in
                draw(in: &context, size: size, share: share)
            }
        }
        .id(move)
        .accessibilityHidden(true)
    }

    private var isMoving: Bool {
        if case .hold = move { false } else { true }
    }

    private func draw(in context: inout GraphicsContext, size: CGSize, share: Double) {
        var degrees = 0.0
        var zoom = 1.0
        var turnedFrom: Double?
        switch move {
        case .stepBack:
            zoom = 1.7 - 0.7 * share
        case .comeCloser(let pose):
            degrees = pose.turn
            zoom = 0.7 + 0.3 * share
        case .turn(let pose):
            turnedFrom = pose.turn - 90
            degrees = pose.turn - 90 * (1 - share)
        case .hold(let pose):
            degrees = pose.turn
        }

        let color = isGood ? Color.tdLime : Color.tdLilac
        let height = size.height * CGFloat(0.74 * zoom)
        let feet = size.height * 0.5 + height * 0.5
        let middle = size.width / 2
        guard let outline = TurnOutlines.shared?.points(at: degrees), !outline.isEmpty else { return }
        let body = Path { path in
            path.addLines(outline.map { CGPoint(x: middle - Dots.userLeft * $0.x * height, y: feet - height + $0.y * height) })
            path.closeSubpath()
        }
        context.fill(body, with: .color(color.opacity(0.12)))
        context.stroke(body, with: .color(color), style: Dots.style(5))
        drawFace(in: &context, degrees: degrees, middle: middle, top: feet - height, height: height, color: color)

        // The floor: a dotted circle, with an arrow that runs along with the turn.
        guard let turnedFrom else { return }
        func floor(_ degrees: Double) -> CGPoint {
            let angle = degrees * Double.pi / 180   // 0 is towards the phone, turning to the user's left
            let (across, near) = (CGFloat(sin(angle)), CGFloat(cos(angle)))
            return CGPoint(x: middle + Dots.userLeft * across * height * 0.26, y: feet + near * height * 0.06)
        }
        let circle = Path { path in
            path.addLines(stride(from: 0.0, through: 360, by: 6).map { floor($0) })
        }
        context.stroke(circle, with: .color(color.opacity(0.5)), style: Dots.style(3))
        guard degrees - turnedFrom > 8 else { return }
        let arc = Path { path in
            path.addLines(stride(from: turnedFrom, through: degrees, by: 3).map { floor($0) })
        }
        let (tip, before) = (floor(degrees), floor(degrees - 8))
        context.stroke(arc, with: .color(color), style: StrokeStyle(lineWidth: 6, lineCap: .round))
        context.stroke(
            Dots.arrowHead(at: tip, direction: Double(atan2(tip.y - before.y, tip.x - before.x)), size: 18),
            with: .color(color), style: StrokeStyle(lineWidth: 6, lineCap: .round, lineJoin: .round)
        )
    }
}

private extension BodyGuide {
    /// Eyes and a nose. An outline alone looks the same from the front and from behind, so nobody can tell from it which
    /// way the body turns.
    func drawFace(in context: inout GraphicsContext, degrees: Double, middle: CGFloat, top: CGFloat, height: CGFloat, color: Color) {
        let turn = degrees * Double.pi / 180
        func dot(side: Double, down: CGFloat, out: Double, size: CGFloat) {
            guard cos(side + turn) > -0.25 else { return }          // on the far side of the head
            let x = middle + Dots.userLeft * CGFloat(sin(side + turn) * out) * height * 0.042
            let y = top + down * height
            context.fill(
                Path(ellipseIn: CGRect(x: x - size / 2, y: y - size / 2, width: size, height: size)), with: .color(color)
            )
        }
        let size = max(5, height * 0.014)
        dot(side: -0.42, down: 0.058, out: 0.95, size: size)
        dot(side: 0.42, down: 0.058, out: 0.95, size: size)
        dot(side: 0, down: 0.076, out: 1.3, size: size * 1.3)
    }
}

private extension BodyPose {
    /// Degrees turned to the left since the first photo.
    var turn: Double { Double(rawValue) * 90 }
}
