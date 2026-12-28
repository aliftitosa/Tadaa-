import Foundation

/// The front and back edge of a body seen from the side, looking towards +. This is where posture shows.
/// Same as `garis_foto` in `ml/notebooks/avatar/12_postur.ipynb`.
nonisolated struct BodyOutline: Sendable {

    /// From the feet up, evenly spread over the body height. Positions are a share of that height.
    private let frontLine: [Double]
    private let backLine: [Double]

    init(silhouette: BodySilhouette, isMirrored: Bool) {
        let width = BodySilhouette.width
        let input = silhouette.modelInput(mirrored: isMirrored)
        let body = Double(BodySilhouette.bodyHeight)
        var front: [Double] = []
        var back: [Double] = []
        for row in BodySilhouette.bodyRows.reversed() {
            let line = input[row * width..<(row + 1) * width]
            guard let first = line.firstIndex(where: { $0 > 0.5 }), let last = line.lastIndex(where: { $0 > 0.5 }) else {
                // An empty line at the very edge: carry on with the one below it.
                front.append(front.last ?? 0.5)
                back.append(back.last ?? 0.5)
                continue
            }
            front.append(Double(last - line.startIndex + 1) / body)
            back.append(Double(first - line.startIndex) / body)
        }
        frontLine = front
        backLine = back
    }

    private init(front: [Double], back: [Double]) {
        frontLine = front
        backLine = back
    }

    /// The middle of two outlines of the same body, wherever it stood in each photo.
    func averaged(with other: BodyOutline) -> BodyOutline {
        func center(_ outline: BodyOutline) -> Double {
            (outline.frontLine + outline.backLine).reduce(0, +) / Double(outline.frontLine.count + outline.backLine.count)
        }
        let shift = center(self) - center(other)
        func middle(_ first: [Double], _ second: [Double]) -> [Double] {
            zip(first, second).map { ($0 + $1 + shift) / 2 }
        }
        return BodyOutline(front: middle(frontLine, other.frontLine), back: middle(backLine, other.backLine))
    }

    /// `height` runs from 0 at the feet to 1 at the top of the head.
    func front(at height: Double) -> Double { Self.value(in: frontLine, at: height) }
    func back(at height: Double) -> Double { Self.value(in: backLine, at: height) }

    private static func value(in line: [Double], at height: Double) -> Double {
        let position = min(Double(line.count) - 1.01, max(0, height * Double(line.count) - 0.5))
        let lower = Int(position)
        let share = position - Double(lower)
        return line[lower] * (1 - share) + line[lower + 1] * share
    }
}
