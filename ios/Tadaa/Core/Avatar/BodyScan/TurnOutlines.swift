import CoreGraphics
import Foundation

/// The outline of a turning body, made from our own avatar by `ml/scripts/turn_guide.py`.
nonisolated struct TurnOutlines: Decodable, Sendable {
    private let step: Double
    private let outlines: [[[Double]]]

    static let shared: TurnOutlines? = {
        guard let url = Bundle.main.url(forResource: "panduan_putar", withExtension: "json"),
              let data = try? Data(contentsOf: url)
        else { return nil }
        return try? JSONDecoder().decode(TurnOutlines.self, from: data)
    }()

    /// In body heights: x from the middle, y from the top of the head. Turning goes to the user's own left, as in a mirror.
    func points(at degrees: Double) -> [CGPoint] {
        guard !outlines.isEmpty, step > 0 else { return [] }
        let index = Int((degrees / step).rounded()) % outlines.count
        return outlines[(index + outlines.count) % outlines.count].map { CGPoint(x: $0[0] / 1000, y: $0[1] / 1000) }
    }
}
