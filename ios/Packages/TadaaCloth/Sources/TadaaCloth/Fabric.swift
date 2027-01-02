import Foundation

/// What a cloth is like. Same numbers as `FABRICS` in `ml/scripts/cloth.py`.
public struct Fabric: Sendable {
    /// Kilograms per square metre.
    let weight: Double
    /// Newton per metre: how much it resists being pulled.
    let stretch: Double
    /// Newton times metre: how much it resists folding.
    let bend: Double
    /// Metres.
    public let thick: Double
    /// How much it sticks to the skin, 0...1.
    let grip: Double

    public static let jersey = Fabric(weight: 0.180, stretch: 220, bend: 3.0e-5, thick: 0.0009, grip: 0.35)
    public static let heavyJersey = Fabric(weight: 0.240, stretch: 300, bend: 6.0e-5, thick: 0.0012, grip: 0.35)
    public static let poplin = Fabric(weight: 0.130, stretch: 700, bend: 3.5e-5, thick: 0.0005, grip: 0.35)
    public static let twill = Fabric(weight: 0.280, stretch: 900, bend: 1.2e-4, thick: 0.0009, grip: 0.5)
    public static let denim = Fabric(weight: 0.420, stretch: 1100, bend: 3.0e-4, thick: 0.0012, grip: 0.5)
    public static let sports = Fabric(weight: 0.140, stretch: 350, bend: 0.8e-5, thick: 0.0005, grip: 0.25)
}
