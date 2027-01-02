import Foundation

extension SewnGarment {

    /// Everything worn on the upper body. `sizes` in centimetres, measured on the garment lying flat: lebar_dada, panjang,
    /// lebar_bahu, panjang_lengan, lebar_lengan and optional lebar_bawah, lebar_kerah, turun_kerah, dalam_ketiak,
    /// bukaan_lengan. `collar`: height of a standing collar in centimetres.
    static func top(_ sizes: [String: Double], fabric: Fabric, fine: Double = 0.010, isOpen: Bool = false, hasSleeves: Bool = true, collar: Double = 0) -> SewnGarment {
        func metres(_ name: String, or other: Double) -> Double { sizes[name].map { $0 / 100 } ?? other }
        let chest = metres("lebar_dada", or: 0.53)
        let (half, tall, shoulder) = (chest / 2, metres("panjang", or: 0.72), metres("lebar_bahu", or: 0.47) / 2)
        let hem = metres("lebar_bawah", or: chest) / 2
        let neck = metres("lebar_kerah", or: 0.17 + 0.05 * (chest - 0.5)) / 2
        let drop = metres("turun_kerah", or: 0.095)
        let slope = 0.38 * (shoulder - neck)
        let arm = metres("lebar_lengan", or: 0.38 * chest)
        let pit = tall - slope - metres("dalam_ketiak", or: max(0.44 * chest, 1.12 * arm))
        let opening = metres("bukaan_lengan", or: 0.88 * arm)
        let long = metres("panjang_lengan", or: 0.23)

        func body(_ name: String, _ drop: Double) -> Piece {
            let hole = Curves.bezier([
                Point2(half, pit), Point2(shoulder - 0.012, pit + 0.005), Point2(shoulder - 0.022, pit + 0.45 * (tall - slope - pit)), Point2(shoulder, tall - slope),
            ])
            let ring = Curves.bezier([Point2(neck, tall), Point2(0.92 * neck, tall - 0.95 * drop), Point2(0.45 * neck, tall - drop), Point2(0, tall - drop)])
            let (side, top) = ([Point2(hem, 0), Point2(half, pit)], [Point2(shoulder, tall - slope), Point2(neck, tall)])
            return Piece(name: name, edges: [
                ("hem", [Point2(-hem, 0), Point2(hem, 0)]), ("side_l", side), ("hole_l", hole), ("top_l", top),
                ("collar", ring + Curves.mirrored(ring).dropFirst()),
                ("top_r", Curves.mirrored(top)), ("hole_r", Curves.mirrored(hole)), ("side_r", Curves.mirrored(side)),
            ])
        }
        let (front, back) = (body("depan", drop), body("belakang", 0.022))
        let around = Curves.length(front.edge("hole_l")) + Curves.length(back.edge("hole_l"))
        var fronts = [front]
        var frontOf = ["l": "depan", "r": "depan"]
        if isOpen {                                             // two halves, each with its own edge along the zip
            let middle = Point2(0.004, tall - drop)
            let ring = front.edge("collar").prefix(front.edge("collar").count / 2)
            let left = Piece(name: "depan_l", edges: [
                ("hem", [Point2(0.004, 0), Point2(hem, 0)]), ("side_l", front.edge("side_l")), ("hole_l", front.edge("hole_l")), ("top_l", front.edge("top_l")),
                ("collar", ring + [middle]), ("zip", [middle, Point2(0.004, 0)]),
            ])
            fronts = [left, left.turned("depan_r")]
            frontOf = ["l": "depan_l", "r": "depan_r"]
        }

        /// The round top of a sleeve, from the back of the armpit to the front.
        func cap(_ high: Double) -> [Point2] {
            let one = Curves.bezier([Point2(-arm, long - high), Point2(-0.62 * arm, long - high), Point2(-0.50 * arm, long), Point2(0, long)])
            return one + Curves.mirrored(one).dropFirst()
        }
        var (low, high) = (0.01, 0.20)
        for _ in 0..<40 {                                       // as high as it takes to fit the armhole
            let middle = (low + high) / 2
            if Curves.length(cap(middle)) < around { low = middle } else { high = middle }
        }
        let rise = min((low + high) / 2, 0.8 * long)
        let round = cap(rise)
        let share = Curves.length(round) * Curves.length(back.edge("hole_l")) / around
        var (split, way) = (0, 0.0)
        while split < round.count - 1, way < share {
            way += (round[split + 1] - round[split]).length
            split += 1
        }
        // On the left of the user the back lies at negative x of the sleeve; on the right the piece is turned over.
        let leftSleeve = Piece(name: "lengan_l", edges: [
            ("hem", [Point2(-opening, 0), Point2(opening, 0)]), ("under_front", [Point2(opening, 0), Point2(arm, long - rise)]),
            ("cap_front", round[split...].reversed()), ("cap_back", round[...split].reversed()), ("under_back", [Point2(-arm, long - rise), Point2(-opening, 0)]),
        ])
        var rightSleeve = leftSleeve.turned("lengan_r")
        rightSleeve.edges = [rightSleeve.edges[4]] + rightSleeve.edges[..<4]    // starts at the hem again

        var seams = ["side", "top"].flatMap { e in
            ["l", "r"].map { s in Seam(one: EdgeName(frontOf[s] ?? "", "\(e)_\(s)"), two: EdgeName("belakang", "\(e)_\(s)"), isTurned: false) }
        }
        var pieces = fronts + [back]
        if hasSleeves {
            pieces += [leftSleeve, rightSleeve]
            for s in ["l", "r"] {
                seams.append(Seam(one: EdgeName(frontOf[s] ?? "", "hole_\(s)"), two: EdgeName("lengan_\(s)", "cap_front"), isTurned: false))
                seams.append(Seam(one: EdgeName("belakang", "hole_\(s)"), two: EdgeName("lengan_\(s)", "cap_back"), isTurned: true))
                seams.append(Seam(one: EdgeName("lengan_\(s)", "under_front"), two: EdgeName("lengan_\(s)", "under_back"), isTurned: true))
            }
        }
        let bodies = fronts + [back]
        func strip(_ name: String) -> String { name.replacing("depan", with: "kerahdepan").replacing("belakang", with: "kerahbelakang") }
        if collar > 0 {                                         // strips that stand on the neckline
            let high = collar / 100
            for piece in bodies {
                let wide = Curves.length(piece.edge("collar")) / 2
                pieces.append(Piece(name: strip(piece.name), edges: [
                    ("low", [Point2(-wide, 0), Point2(wide, 0)]), ("end_l", [Point2(wide, 0), Point2(wide, high)]),
                    ("top", [Point2(wide, high), Point2(-wide, high)]), ("end_r", [Point2(-wide, high), Point2(-wide, 0)]),
                ]))
                seams.append(Seam(one: EdgeName(strip(piece.name), "low"), two: EdgeName(piece.name, "collar"), isTurned: true))
            }
            for s in ["l", "r"] {
                seams.append(Seam(one: EdgeName(strip(frontOf[s] ?? ""), "end_\(s)"), two: EdgeName("kerahbelakang", "end_\(s)"), isTurned: false))
            }
        }
        return SewnGarment(pieces: pieces, seams: seams, size: fine, fabric: fabric, sizes: sizes, stiffness: { flat, owner, edges in
            var necks: [Int: [Int32]] = [:]
            for (k, piece) in pieces.enumerated() {
                if let edge = edges[EdgeName(piece.name, "collar")] { necks[k] = edge }
            }
            var near = distances(flat, owner, to: necks)
            for k in flat.indices where pieces[Int(owner[k])].name.hasPrefix("kerah") { near[k] = 0 }
            return (near, 0.019, 4)
        }, hems: { edges in
            var hems: [String: [Int32]] = [:]
            for piece in bodies {
                hems["bawah_\(piece.name)"] = edges[EdgeName(piece.name, "hem")]
                if collar > 0 {
                    hems["atas_\(piece.name)"] = edges[EdgeName(strip(piece.name), "top")]
                } else {
                    hems["kerah_\(piece.name)"] = edges[EdgeName(piece.name, "collar")]
                }
            }
            if isOpen { for piece in fronts { hems["buka_\(piece.name)"] = edges[EdgeName(piece.name, "zip")] } }
            for s in ["l", "r"] {
                if hasSleeves {
                    hems["lengan_\(s)"] = edges[EdgeName("lengan_\(s)", "hem")]
                } else {
                    for name in [frontOf[s] ?? "", "belakang"] { hems["lubang_\(name)_\(s)"] = edges[EdgeName(name, "hole_\(s)")] }
                }
            }
            return hems
        }, holds: false)
    }
}
