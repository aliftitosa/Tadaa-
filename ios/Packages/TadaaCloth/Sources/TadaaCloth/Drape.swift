import Foundation

/// Lets a garment fall on a body, with the weight, stretch and stiffness of its fabric. Projective dynamics (Bouaziz et al.
/// 2014) and quadratic bending (Bergou et al. 2006); step by step the same as `drape` in `ml/scripts/cloth.py`.
struct Drape {
    /// Newton per metre: how hard the body pushes back.
    private static let contact = 2500.0
    private static let rate = 60.0
    /// The part of the time in which the body goes to its pose, after everything has found its place.
    private static let settling = 0.12, moving = 0.45

    private let faces: [SIMD3<Int32>]
    /// How the two directions of the fabric follow from the corners of a triangle.
    private let grow: [(across: Point3, along: Point3)]
    private let pull: [Double]
    private let mass: [Double]
    private let system: SparseSystem
    private let held: [Bool]
    private let fabric: Fabric

    init(_ g: SewnGarment) {
        let n = g.sewnCount
        fabric = g.fabric
        var faces: [SIMD3<Int32>] = [], grow: [(across: Point3, along: Point3)] = [], pull: [Double] = []
        var (mass, size) = ([Double](repeating: 0, count: n), [Double](repeating: 0, count: n))
        var links = [[Int32: Double]](repeating: [:], count: n)
        for (k, c) in g.corner.enumerated() {
            let p = [g.flat[Int(c.x)], g.flat[Int(c.y)], g.flat[Int(c.z)]]
            let (e, f) = (p[1] - p[0], p[2] - p[0])
            let twice = e.cross(f)
            guard abs(twice) / 2 > 1e-8 else { continue }
            let s = g.faces[k]
            faces.append(s)
            // The inverse of the matrix with e and f as columns.
            let (one, two) = (Point2(f.y, -f.x) / twice, Point2(-e.y, e.x) / twice)
            grow.append((Point3(-(one.x + two.x), one.x, two.x), Point3(-(one.y + two.y), one.y, two.y)))
            pull.append(g.fabric.stretch * g.stiff[k] * abs(twice) / 2)
            for i in 0..<3 {
                size[Int(s[i])] += abs(twice) / 6
                let (a, b, d) = (p[i], p[(i + 1) % 3], p[(i + 2) % 3])
                let cot = clamp((b - a).dot(d - a) / max(abs((b - a).cross(d - a)), 1e-12), -3, 6) / 2
                let (x, y) = (s[(i + 1) % 3], s[(i + 2) % 3])
                links[Int(x)][x, default: 0] += cot
                links[Int(y)][y, default: 0] += cot
                links[Int(x)][y, default: 0] -= cot
                links[Int(y)][x, default: 0] -= cot
            }
        }
        for k in 0..<n { mass[k] = size[k] * g.fabric.weight }

        // Folding costs, except at an open edge; a seam has several layers and thread, so it is stiffer.
        var rim = [Bool](repeating: false, count: n)
        for hem in g.hems.values { for k in hem { rim[Int(g.sewn[Int(k)])] = true } }
        var layers = [Set<Int32>](repeating: [], count: n)
        for (k, s) in g.sewn.enumerated() { layers[Int(s)].insert(g.piece[k]) }
        var entries: [(row: Int32, column: Int32, value: Double)] = []
        entries.reserveCapacity(n * 60)
        for k in 0..<n {
            entries.append((Int32(k), Int32(k), mass[k] * Self.rate * Self.rate + 1e-9))
            guard !rim[k] else { continue }
            let much = (layers[k].count > 1 ? 12.0 : 1.0) / max(size[k], 1e-9) * g.fabric.bend
            for (i, a) in links[k] { for (j, b) in links[k] { entries.append((i, j, much * a * b)) } }
        }
        for (k, f) in faces.enumerated() {
            for i in 0..<3 {
                for j in 0..<3 {
                    entries.append((f[i], f[j], pull[k] * (grow[k].across[i] * grow[k].across[j] + grow[k].along[i] * grow[k].along[j])))
                }
            }
        }
        system = SparseSystem(count: n, entries: entries)
        var held = [Bool](repeating: false, count: n)
        for k in g.hold { held[Int(k)] = true }
        (self.faces, self.grow, self.pull, self.mass, self.held) = (faces, grow, pull, mass, held)
    }

    /// Never so far in one go that cloth jumps through an arm.
    private static func short(_ move: Point3, _ most: Double = 0.012) -> Point3 {
        move * min(1, most / max(move.length, 1e-9))
    }

    /// `progress` gets 0...1. Throws when the task is cancelled.
    func run<S: Solver>(_ g: inout SewnGarment, against given: [any Obstacle], seconds: Double, solver: S.Type, progress: (Double) -> Void) throws {
        var obstacles = given
        let n = g.points.count
        var x = g.points
        var speed = [Point3](repeating: .zero, count: n)
        let room = fabric.thick / 2 + 0.0012
        let grip = held.map { $0 ? 0.97 : fabric.grip }
        var solver = S(system)
        for _ in 0..<12 {
            for i in obstacles.indices {
                var next = x
                obstacles[i].meet(x, room: room + 0.004) { k, lack, way, _ in next[k] = Self.further(next[k], x[k], lack, way) }
                x = next
            }
        }
        let count = Int(seconds * Self.rate)
        g.path = []
        let step = 1 / Self.rate
        for number in 0..<count {
            try Task.checkCancellation()
            progress(Double(number) / Double(count))
            let t = Double(number) / Double(count)
            while g.path.count < 9, t >= Self.settling + Self.moving * Double(g.path.count) / 8 - 1e-9 { g.path.append(x) }
            for k in obstacles.indices { obstacles[k].go(to: clamp((t - Self.settling) / Self.moving, 0, 1)) }
            let start = x
            let fall = step * step * -9.81 * min(1, 0.15 + t / 0.12)                    // first the seams find their place
            let goal = (0..<n).map { x[$0] + step * speed[$0] + Point3(0, fall, 0) }
            for k in 0..<n { x[k] += Self.short(goal[k] - x[k]) }

            // Where cloth lies on the body, the body pushes back, inside the same equations: also a garment that is far too
            // tight stays outside. Along the skin it can slide, but not freely.
            var lies = [Bool](repeating: false, count: n)
            var (carried, out) = ([Point3](repeating: .zero, count: n), [Point3](repeating: .zero, count: n))
            for i in obstacles.indices {
                var next = x
                obstacles[i].meet(x, room: room + 0.0025) { k, lack, way, along in
                    (lies[k], carried[k], out[k]) = (true, along, way)
                    next[k] = Self.further(next[k], x[k], max(lack - 0.0025, 0), way)
                }
                x = next
            }
            let easy = t < 0.12 || t >= 0.8 ? 1 : 0.12                                  // while dressing one also shakes it into place
            let press = (0..<n).map { lies[$0] ? Self.contact * (0.25 + grip[$0]) * (held[$0] ? 1 : easy) : 0 }
            solver.prepare(extra: press)
            /// Along the skin it stays where it lay, until something pulls; away from the skin it is free.
            func stuck(_ k: Int, _ much: Double) -> Point3 {
                guard lies[k] else { return x[k] }
                let off = x[k] - start[k] - carried[k]
                return x[k] - much * (off - off.dot(out[k]) * out[k])
            }
            for k in 0..<n { x[k] = stuck(k, 1) }
            let holding = 0.02 + 0.4 * clamp((t - 0.25) / 0.25, 0, 1)
            for _ in 0..<(number > 3 ? 9 : 40) {
                var b = (0..<n).map { k in
                    mass[k] * Self.rate * Self.rate * goal[k] + press[k] * stuck(k, held[k] ? (t > 0.12 ? holding : 0.02) : (t > 0.12 ? 0.10 * grip[k] : 0))
                }
                relax(x, into: &b)
                var next = x
                solver.solve(b, &next)
                for k in 0..<n { x[k] += Self.short(next[k] - x[k], number < 4 ? 0.004 : 0.012) }
                for i in obstacles.indices {
                    var next = x
                    obstacles[i].meet(x, room: room) { k, lack, way, _ in next[k] = Self.further(next[k], x[k], lack, way) }
                    x = next
                }
            }
            for k in 0..<n { speed[k] = (x[k] - start[k]) / step }
            for i in obstacles.indices {                                                 // skin does not throw cloth away
                obstacles[i].meet(x, room: room + 0.0008) { k, _, way, along in
                    speed[k] -= max((speed[k] - along / step).dot(way), 0) * way
                }
            }
            let calm = number < 4 ? 0 : t < 0.12 ? 0.7 : t < 0.75 ? 0.985 : 0.93
            for k in 0..<n {
                speed[k] *= calm
                speed[k] *= min(1, 2 / max(speed[k].length, 1e-9))
            }
        }
        while g.path.count < 8 { g.path.append(x) }
        g.path = Array(g.path.prefix(8)) + [x]
        g.points = x
        progress(1)
    }

    /// When two parts of the skin push the same point, the stronger one counts.
    private static func further(_ now: Point3, _ before: Point3, _ lack: Double, _ way: Point3) -> Point3 {
        (now - before).length >= lack ? now : before + lack * way
    }

    /// Adds for every triangle its nearest unstretched state: the pull is turned away (2 x 2, in closed form).
    private func relax(_ x: [Point3], into b: inout [Point3]) {
        for (k, f) in faces.enumerated() {
            let (i, j, l) = (Int(f.x), Int(f.y), Int(f.z))
            let (a, c) = (grow[k].across, grow[k].along)
            let one = a.x * x[i] + a.y * x[j] + a.z * x[l]
            let two = c.x * x[i] + c.y * x[j] + c.z * x[l]
            let (aa, bb, ab) = (one.dot(one) + 1e-3, two.dot(two) + 1e-3, one.dot(two))
            let root = max(aa * bb - ab * ab, 1e-9).squareRoot()
            let scale = pull[k] / (root * (aa + bb + 2 * root).squareRoot())
            let (p, q, r) = ((bb + root) * scale, (aa + root) * scale, -ab * scale)
            let (u, v) = (p * one + r * two, r * one + q * two)
            b[i] += a.x * u + c.x * v
            b[j] += a.y * u + c.y * v
            b[l] += a.z * u + c.z * v
        }
    }
}
