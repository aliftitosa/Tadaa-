import Foundation

/// Finds the body shape that measures the same as the target and, after a scan, stands the same way
/// (Levenberg–Marquardt, usually 5 to 15 steps).
/// Same goal as `cocokkan_postur` in `ml/notebooks/avatar/12_postur.ipynb`.
nonisolated struct AvatarFitter: Sendable {

    let tape: AvatarTape

    private static let maxSteps = 25
    private static let probe = 0.01             // how far a value is nudged to feel its effect
    private static let outlineWeight = 0.0088   // 1 cm next to the outline counts like a 0.9 % wrong measurement
    private static let bigMiss = 2.0            // centimetres; beyond this a miss is probably hair or a hand

    /// Measurements missing from `target` keep the size they have in `start`.
    /// Without an outline the posture stays as it is.
    func fit(_ target: BodyMeasurements, outline: BodyOutline? = nil, from start: BodyShape) -> BodyShape {
        var values = start.values.map { min(1, max(-1, $0)) }
        var points = tape.points(for: values)
        let goals = zip(tape.measures, tape.measure(points)).map { max(1, target[$0] ?? $1) }
        let calm = outline == nil ? 0.004 * 0.004 : 0.02 * 0.02     // small pull towards the base body
        let locked = outline == nil ? BodyShape.postureAxes : []

        func total(_ misses: [Double], _ values: [Double]) -> Double {
            misses.reduce(0) { $0 + $1 * $1 } + calm * values.reduce(0) { $0 + $1 * $1 }
        }
        var misses = self.misses(of: points, goals: goals, outline: outline)
        var error = total(misses, values)
        var damping = 1e-4

        for _ in 0..<Self.maxSteps {
            let effects = values.indices.map { axis in
                locked.contains(axis)
                    ? [Double](repeating: 0, count: misses.count)
                    : effect(of: axis, value: values[axis], points: points, misses: misses, goals: goals, outline: outline)
            }
            let slope = values.indices.map { axis in
                zip(effects[axis], misses).reduce(0) { $0 + $1.0 * $1.1 } + calm * values[axis]
            }
            // A value that is at its end and wants to go further stays put.
            let free = values.indices.filter {
                !locked.contains($0) && !(values[$0] >= 1 && slope[$0] < 0) && !(values[$0] <= -1 && slope[$0] > 0)
            }

            var improvement: Double?
            for _ in 0..<8 {
                guard let step = Self.step(effects: effects, slope: slope, free: free, damping: calm + damping) else {
                    damping *= 10
                    continue
                }
                var candidate = values
                for (axis, change) in zip(free, step) {
                    candidate[axis] = min(1, max(-1, candidate[axis] + change))
                }
                let candidatePoints = tape.points(for: candidate)
                let candidateMisses = self.misses(of: candidatePoints, goals: goals, outline: outline)
                let candidateError = total(candidateMisses, candidate)
                if candidateError < error {
                    improvement = error - candidateError
                    (values, points, misses, error) = (candidate, candidatePoints, candidateMisses, candidateError)
                    damping = max(damping / 10, 1e-7)
                    break
                }
                damping *= 10
            }
            guard let improvement, improvement > (outline == nil ? 1e-9 : 1e-7) else { break }
        }
        return BodyShape(values: values)
    }

    /// Everything that is still wrong: measurements relative to their goal, then the outline.
    private func misses(of points: [AvatarTape.Point], goals: [Double], outline: BodyOutline?) -> [Double] {
        let sizes = tape.measure(points)
        var misses = zip(sizes, goals).map { ($0 - $1) / $1 }
        if let outline, let height = tape.measures.firstIndex(of: .height) {
            misses += tape.misses(of: points, from: outline, bodyHeight: goals[height]).map {
                Self.outlineWeight * Self.softened($0)
            }
        }
        return misses
    }

    /// Big misses count less than their square, so a ponytail does not bend the back (Huber).
    private static func softened(_ miss: Double) -> Double {
        let size = abs(miss)
        guard size > bigMiss else { return miss }
        let soft = (2 * bigMiss * size - bigMiss * bigMiss).squareRoot()
        return miss < 0 ? -soft : soft
    }

    /// How much every miss changes when one value moves.
    private func effect(
        of axis: Int, value: Double, points: [AvatarTape.Point], misses: [Double], goals: [Double], outline: BodyOutline?
    ) -> [Double] {
        // Moving away from zero is `+probe` on the up side and `-probe` on the down side.
        let direction = value < 0 ? -1.0 : 1.0
        var moved = points
        tape.move(&moved, axis: axis, value: direction, amount: Self.probe)
        let changed = self.misses(of: moved, goals: goals, outline: outline)
        return zip(changed, misses).map { ($0 - $1) / (Self.probe * direction) }
    }

    /// Solves (JᵀJ + damping) · step = -slope for the free axes with a Cholesky factorisation.
    private static func step(effects: [[Double]], slope: [Double], free: [Int], damping: Double) -> [Double]? {
        let count = free.count
        guard count > 0 else { return nil }
        var lower = [[Double]](repeating: [Double](repeating: 0, count: count), count: count)
        for row in 0..<count {
            for column in 0...row {
                var value = zip(effects[free[row]], effects[free[column]]).reduce(0) { $0 + $1.0 * $1.1 }
                if row == column { value += damping }
                for k in 0..<column { value -= lower[row][k] * lower[column][k] }
                if row == column {
                    guard value > 0 else { return nil }
                    lower[row][row] = value.squareRoot()
                } else {
                    lower[row][column] = value / lower[column][column]
                }
            }
        }
        var solution = free.map { -slope[$0] }
        for row in 0..<count {
            for k in 0..<row { solution[row] -= lower[row][k] * solution[k] }
            solution[row] /= lower[row][row]
        }
        for row in stride(from: count - 1, through: 0, by: -1) {
            for k in (row + 1)..<count { solution[row] -= lower[k][row] * solution[k] }
            solution[row] /= lower[row][row]
        }
        return solution
    }
}
