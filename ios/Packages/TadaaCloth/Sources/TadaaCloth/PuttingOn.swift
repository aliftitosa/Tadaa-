import Foundation

extension SewnGarment {

    /// Wraps the pieces loosely around somebody, so that falling is all that is left to do.
    mutating func putOn(_ who: Wearer) {
        settle(isTop ? topPlaces(who, room: 0.015) : trouserPlaces(who, room: 0.012))
    }

    private mutating func settle(_ place: [Point3]) {
        var (sum, count) = ([Point3](repeating: .zero, count: sewnCount), [Double](repeating: 0, count: sewnCount))
        for (k, s) in sewn.enumerated() {
            sum[Int(s)] += place[k]
            count[Int(s)] += 1
        }
        points = zip(sum, count).map { $0 / $1 }
    }

    // MARK: Tops

    private func topPlaces(_ who: Wearer, room: Double) -> [Point3] {
        let (skin, arm, neck) = (who.poses[0], who.arms, who.joint("c_neck"))
        let trunk = skin.indices.filter { arm[$0] < 0.5 }.map { skin[$0] }
        let isTrunk = names.map { $0.hasPrefix("depan") || $0.hasPrefix("belakang") }
        let tall = flat.indices.filter { isTrunk[Int(piece[$0])] }.map { flat[$0].y }.max() ?? 0.7
        // The shoulder next to the neck.
        let top = 0.012 + (trunk.filter { abs($0.x) > 0.075 && abs($0.x) < 0.095 && $0.y < neck.y + 0.06 }.map(\.y).max() ?? neck.y)
        let high = steps(top - tall - 0.05, top + 0.02, 40)
        let hull = Hull(trunk.filter { $0.y < top - 0.02 }, low: high[0], high: high[39])
        let start = top - 0.24                                  // below the armpits: along the skin, not straight down
        let descent = hull.descent(from: start, longest: max(start - (top - tall), 0))
        var place = [Point3](repeating: .zero, count: flat.count)
        for (number, name) in names.enumerated() where !name.hasPrefix("kerah") {
            let mine = flat.indices.filter { Int(piece[$0]) == number }
            if isTrunk[number] {
                let isBehind = name.hasPrefix("belakang")
                let halves = high.map { h in mine.filter { abs(flat[$0].y - (h - top + tall)) < 0.03 }.reduce(0.05) { max($0, abs(flat[$1].x)) } }
                for k in mine {
                    let (p, y) = (flat[k], flat[k].y + top - tall)
                    let share = p.x / interpolate(y, high, halves)
                    let low = y < start ? descent(start - y, hull.turn(y, share, isBehind: isBehind)) : y
                    let round = hull.at(low, hull.turn(low, share, isBehind: isBehind), room: room)
                    let close = clamp((top - y) / 0.12, 0, 1).squareRoot()      // at the shoulders front and back meet
                    let upper = clamp((y - start) / 0.10, 0, 1)                 // above the armpits they hang flat
                    let ahead = hull.at(y, isBehind ? .pi : 0, room: room).z
                    let hanging = Point3(p.x, y, ahead * close + neck.z * 0.4 * (1 - close))
                    place[k] = round * (1 - upper) + hanging * upper
                }
            } else {
                let side = name.hasSuffix("_l") ? "l" : "r"
                let share = who.share["arm_\(side)"] ?? []
                let joints = ["uparm", "lowarm", "wrist"].map { who.joint("\(side)_\($0)") }
                let late = 0.005 + 0.8 * max(0, (sizes["lebar_bahu"] ?? 47) / 200 - abs(joints[0].x))   // a wide shirt has its seam on the arm
                let tube = Self.tube(mine.map { flat[$0] }, joints, skin.indices.filter { share[$0] > 0.5 }.map { skin[$0] }, late: late, sign: side == "l" ? 1 : -1)
                for (k, p) in zip(mine, tube) { place[k] = p }
            }
        }
        standCollar(&place, isTrunk)
        return place
    }

    /// Every point of a standing collar goes above the spot of the neckline it is sewn to.
    private func standCollar(_ place: inout [Point3], _ isTrunk: [Bool]) {
        guard names.contains(where: { $0.hasPrefix("kerah") }) else { return }
        var (sum, count) = ([Point3](repeating: .zero, count: sewnCount), [Double](repeating: 0, count: sewnCount))
        for k in flat.indices where isTrunk[Int(piece[k])] {
            sum[Int(sewn[k])] += place[k]
            count[Int(sewn[k])] += 1
        }
        for (number, name) in names.enumerated() where name.hasPrefix("kerah") {
            let low = (edges[EdgeName(name, "low")] ?? []).map(Int.init).sorted { flat[$0].x < flat[$1].x }
            let at = low.map { sum[Int(sewn[$0])] / max(count[Int(sewn[$0])], 1) }
            let xs = low.map { flat[$0].x }
            for k in flat.indices where Int(piece[k]) == number {
                let x = flat[k].x
                place[k] = Point3(interpolate(x, xs, at.map(\.x)), interpolate(x, xs, at.map(\.y)) + flat[k].y + 0.004, interpolate(x, xs, at.map(\.z)))
            }
        }
    }

    /// A sleeve around an arm that goes over the elbow to the wrist: its middle and width follow the arm.
    private static func tube(_ flat: [Point2], _ joints: [Point3], _ arm: [Point3], late: Double, sign: Double) -> [Point3] {
        let (a, b, e) = (joints[0], joints[1], joints[2])
        let first = (b - a).length
        let whole = first + (e - b).length
        let ways = [(b - a) / first, (e - b).normalized]
        let frames = ways.map { way -> (up: Point3, ahead: Point3) in
            let ahead = (Point3(0, 0, 1) - way * way.z).normalized
            let up = ahead.cross(way)
            return (up.y < 0 ? -up : up, ahead)
        }
        let rows = steps(0.03, whole - 0.01, 28)
        var centre: [Point2] = [], wide: [Double] = []
        for r in rows {
            let k = r > first ? 1 : 0
            let (start, d) = k == 0 ? (a, r) : (b, r - first)
            let ring = arm.compactMap { p -> Point2? in
                let off = p - start
                let along = off.dot(ways[k])
                guard abs(along - d) < 0.025, (off - along * ways[k]).length < 0.12 else { return nil }
                return Point2(off.dot(frames[k].up), off.dot(frames[k].ahead))
            }
            if ring.count > 5 {
                let (low, high) = ring.reduce((ring[0], ring[0])) { (pointwiseMin($0.0, $1), pointwiseMax($0.1, $1)) }
                let middle = (low + high) / 2
                centre.append(middle)
                wide.append((ring.map { ($0 - middle).length }.max() ?? 0) + 0.006)
            } else {
                centre.append(centre.last ?? .zero)
                wide.append(wide.last ?? 0.06)
            }
        }
        let long = flat.map(\.y).max() ?? 0
        let hem = flat.filter { $0.y < 0.02 }.map { abs($0.x) }.max() ?? 0.1
        let widest = flat.map { abs($0.x) }.max() ?? 0.1
        return flat.map { p in
            let turn = clamp(p.x / interpolate(p.y, [0, long], [hem, widest]), -1, 1) * .pi * sign
            let down = long - p.y + late
            let bend = clamp((down - first + 0.03) / 0.06, 0, 1)                    // around the elbow both directions mix
            let spot = down < first ? a + down * ways[0] : b + (down - first) * ways[1]
            let up = frames[0].up * (1 - bend) + frames[1].up * bend
            let ahead = frames[0].ahead * (1 - bend) + frames[1].ahead * bend
            let radius = interpolate(down, rows, wide)
            let (u, f) = (interpolate(down, rows, centre.map(\.x)) + radius * cos(turn), interpolate(down, rows, centre.map(\.y)) + radius * sin(turn))
            return spot + u * up + f * ahead
        }
    }

    // MARK: Trousers

    /// The waistband starts where its rise puts it, but not above the belly: there trousers do not hold.
    private func trouserPlaces(_ who: Wearer, room: Double) -> [Point3] {
        let (skin, arm) = (who.poses[0], who.arms)
        let waist = who.joint("root").y + min((sizes["pesak"] ?? 30) / 100 - 0.115, 0.13)
        let trunk = skin.indices.filter { arm[$0] < 0.5 }.map { skin[$0] }
        let low = waist - ((flat.map(\.y).max() ?? 1) - 0.01)
        let crotch = 0.5 * (who.joint("l_upleg").y + who.joint("r_upleg").y) - 0.085
        let hips = Hull(trunk, low: low - 0.03, high: waist + 0.05)
        let legs = ["l": Hull(trunk.filter { $0.x > 0 }, low: low - 0.03, high: waist + 0.05), "r": Hull(trunk.filter { $0.x < 0 }, low: low - 0.03, high: waist + 0.05)]
        var place = [Point3](repeating: .zero, count: flat.count)
        for (number, name) in names.enumerated() {
            let mine = flat.indices.filter { Int(piece[$0]) == number }
            let side = name.hasSuffix("_l") ? "l" : "r"
            let sign = side == "l" ? 1.0 : -1.0
            let ys = mine.map { flat[$0].y }
            var rows: [Double] = [], inner: [Double] = [], width: [Double] = []
            for r in steps(ys.min() ?? 0, ys.max() ?? 1, 60) {
                let xs = mine.filter { abs(flat[$0].y - r) < 0.012 }.map { flat[$0].x * sign }
                guard let least = xs.min(), let most = xs.max() else { continue }
                rows.append(r)
                inner.append(least)
                width.append(most - least)
            }
            let isFront = name.hasPrefix("depan")
            for k in mine {
                let y = flat[k].y + low
                let share = clamp((flat[k].x * sign - interpolate(flat[k].y, rows, inner)) / interpolate(flat[k].y, rows, width), 0, 1)      // 0 inside, 1 outside
                let turn = share * .pi / 2
                let hip = hips.at(y, sign * (isFront ? turn : .pi - turn), room: room)
                let around = share * .pi - .pi / 2              // from the inside of the leg over the front to the outside
                let leg = legs[side]?.at(y, sign * (isFront ? around : .pi - around), room: room) ?? hip
                let t = clamp((y - crotch + 0.01) / 0.07, 0, 1)
                place[k] = leg * (1 - t) + hip * t
            }
        }
        return place
    }
}
