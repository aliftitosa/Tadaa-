import Foundation

/// How much room a garment leaves at one place of the body.
public struct Fit: Sendable, Hashable {
    public enum Feel: Int, Sendable, Codable { case tooTight, snug, regular, loose, oversized }
    /// "dada", "perut", "pinggang_celana", "pinggul" or "paha".
    public let place: String
    /// Centimetres; negative when the garment is smaller than the body.
    public let room: Double
    public let feel: Feel
}

extension SewnGarment {
    private static let limits: [String: [Double]] = [
        "dada": [-2, 3, 14, 24], "perut": [-3, 1, 14, 26], "pinggul": [-3, 1, 14, 26],
        "pinggang_celana": [-5, -1, 4, 9], "pinggul_celana": [-1, 3, 12, 22], "paha": [-1, 3, 12, 22],
    ]

    /// `body`: girths in centimetres.
    func fit(on who: Wearer, body: [String: Double]) -> [Fit] {
        func row(_ place: String, _ around: Double?, _ flat: Double?, limits name: String? = nil) -> Fit? {
            guard let around, let flat, let limits = Self.limits[name ?? place] else { return nil }
            let room = 2 * flat - around
            return Fit(place: place, room: room, feel: Fit.Feel(rawValue: limits.count { $0 < room }) ?? .regular)
        }
        if isTop {
            let low = sizes["lebar_bawah"] ?? sizes["lebar_dada"]
            return [row("dada", body["dada"], sizes["lebar_dada"]), row("perut", body["perut"], low), row("pinggul", body["pinggul"], low)].compactMap(\.self)
        }
        let band = hold.map { points[Int($0)].y }.sorted()
        let arms = who.arms
        let skin = who.poses[who.poses.count - 1]
        let high = band.isEmpty ? 0 : band[band.count / 2]
        let ring = convexHull(skin.indices.filter { arms[$0] < 0.3 && abs(skin[$0].y - high) < 0.012 }.map { Point2(skin[$0].x, skin[$0].z) })
        let around = ring.isEmpty ? nil : 100 * Curves.length(ring + [ring[0]])
        return [row("pinggang_celana", around, sizes["lebar_pinggang"]), row("pinggul", body["pinggul"], sizes["lebar_pinggul"], limits: "pinggul_celana"),
                row("paha", body["paha"], sizes["lebar_paha"])].compactMap(\.self)
    }
}
