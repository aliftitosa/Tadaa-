import Foundation

/// The three body sliders. Each runs from -1 to 1; 0 is the base body.
/// The avatar file has one blend shape per slider end, so a slider only ever drives one of its two shapes.
nonisolated struct BodyShape: Codable, Equatable, Sendable {
    var height = 0.0
    var girth = 0.0
    var silhouette = 0.0

    /// Blend shape name in `avatar.usdz` → weight 0...1.
    /// Names come from `BENTUK` in `ml/notebooks/avatar/03_slider_badan.ipynb`.
    var weights: [String: Float] {
        [
            "pendek": Self.negativePart(height),
            "tinggi": Self.positivePart(height),
            "kurus": Self.negativePart(girth),
            "berisi": Self.positivePart(girth),
            "feminin": Self.negativePart(silhouette),
            "maskulin": Self.positivePart(silhouette),
        ]
    }

    /// Estimated body height, from the measurements printed in the same notebook (cell 4).
    var heightInCentimeters: Double {
        162.1
            + (height < 0 ? height * 12.0 : height * 14.3)
            + (silhouette < 0 ? silhouette * 5.6 : silhouette * 6.5)
    }

    private static func negativePart(_ value: Double) -> Float { Float(min(1, max(0, -value))) }
    private static func positivePart(_ value: Double) -> Float { Float(min(1, max(0, value))) }
}
