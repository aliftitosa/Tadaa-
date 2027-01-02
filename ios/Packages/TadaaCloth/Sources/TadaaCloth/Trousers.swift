import Foundation

extension SewnGarment {

    /// `sizes` in centimetres, lying flat: lebar_pinggang, lebar_pinggul, panjang (waist to hem along the outside), pesak
    /// (waist to crotch), lebar_paha (at the crotch), lebar_bawah (hem). Short or long, that is only `panjang`.
    static func trousers(_ sizes: [String: Double], fabric: Fabric, fine: Double = 0.011) -> SewnGarment {
        func metres(_ name: String, or other: Double) -> Double { (sizes[name] ?? other) / 100 }
        let (tall, rise) = (metres("panjang", or: 100), metres("pesak", or: 30))
        let (waist, hip) = (metres("lebar_pinggang", or: 43) / 2, metres("lebar_pinggul", or: 54) / 2)
        let (thigh, hem) = (metres("lebar_paha", or: 33), metres("lebar_bawah", or: 22))
        let crotch = tall - rise                                // height above the hem
        let extra = max(thigh * 2 - hip * 2, 0.06)              // what the crotch needs between front and back
        let knee = tall > 0.75 ? 0.55 * crotch : nil

        /// Half of the front or back. x = 0 is the middle of the body, x grows to the outside.
        func leg(_ name: String, share: Double, raise: Double, drop: Double) -> Piece {
            let inner = -extra * share
            let wide = thigh * 2 * (share < 0.5 ? 0.47 : 0.53)
            let outer = inner + wide
            let half = hem * (share < 0.5 ? 0.96 : 1.04)
            let centre = (inner + outer) / 2
            var side = [Point2(centre + half / 2, 0)]
            if let knee { side.append(Point2(centre + half / 2 + 0.3 * (wide - half) / 2, knee)) }
            side += [Point2(outer, crotch), Point2(hip + 0.004, crotch + 0.42 * rise), Point2(waist + 0.35 * (hip - waist), crotch + 0.78 * rise), Point2(waist, tall)]
            let smooth = steps(0, tall, 60).map { Point2(interpolate($0, side.map(\.y), side.map(\.x)), $0) }
            let middle = Curves.bezier([Point2(0, tall + raise), Point2(0, crotch + 0.55 * rise), Point2(0, crotch + drop), Point2(0.35 * inner, crotch), Point2(inner, crotch)])
            var inside = [Point2(inner, crotch)]
            if let knee { inside.append(Point2(centre - half / 2 - 0.3 * (wide - half) / 2, knee)) }
            inside.append(Point2(centre - half / 2, 0))
            return Piece(name: "\(name)_l", edges: [
                ("low", [Point2(centre - half / 2, 0), Point2(centre + half / 2, 0)]), ("outside", smooth),
                ("top", [Point2(waist, tall), Point2(0, tall + raise)]), ("middle", middle), ("inside", inside),
            ])
        }
        let (front, back) = (leg("depan", share: 0.34, raise: -0.012, drop: 0.01), leg("belakang", share: 0.66, raise: 0.022, drop: 0))
        let pieces = [front, front.turned("depan_r"), back, back.turned("belakang_r")]
        var seams = ["l", "r"].flatMap { s in
            ["outside", "inside"].map { Seam(one: EdgeName("depan_\(s)", $0), two: EdgeName("belakang_\(s)", $0), isTurned: false) }
        }
        seams += ["depan", "belakang"].map { Seam(one: EdgeName("\($0)_l", "middle"), two: EdgeName("\($0)_r", "middle"), isTurned: true) }
        return SewnGarment(pieces: pieces, seams: seams, size: fine, fabric: fabric, sizes: sizes, stiffness: { flat, owner, edges in
            var tops: [Int: [Int32]] = [:]
            for (k, piece) in pieces.enumerated() { tops[k] = edges[EdgeName(piece.name, "top")] }
            return (distances(flat, owner, to: tops), 0.036, 5)
        }, hems: { edges in
            var hems: [String: [Int32]] = [:]
            for piece in pieces {
                hems[piece.name] = edges[EdgeName(piece.name, "low")]
                hems["pinggang_\(piece.name)"] = edges[EdgeName(piece.name, "top")]
            }
            return hems
        }, holds: true)
    }
}
