import Foundation

/// Finds the body shape whose measurements match the target (Levenberg–Marquardt, usually about five steps).
/// Same goal as `cocokkan` in `ml/notebooks/avatar/09_ukuran_ke_avatar.ipynb`.
nonisolated struct AvatarFitter: Sendable {

    let tape: AvatarTape

    private static let maxSteps = 25
    private static let probe = 0.01             // how far a value is nudged to feel its effect
    private static let calm = 0.004 * 0.004     // small pull towards the base body

    /// Measurements missing from `target` keep the size they have in `start`.
    func fit(_ target: BodyMeasurements, from start: BodyShape) -> BodyShape {
        var values = start.values.map { min(1, max(-1, $0)) }
        var points = tape.points(for: values)
        var sizes = tape.measure(points)
        let goals = zip(tape.measures, sizes).map { max(1, target[$0] ?? $1) }
        var error = Self.error(sizes, goals, values)
        var damping = 1e-4

        for _ in 0..<Self.maxSteps {
            let effects = measureEffects(of: values, points: points, sizes: sizes, goals: goals)
            let misses = zip(sizes, goals).map { ($0 - $1) / $1 }
            let slope = values.indices.map { axis in
                zip(effects[axis], misses).reduce(0) { $0 + $1.0 * $1.1 } + Self.calm * values[axis]
            }
            // A value that is at its end and wants to go further stays put.
            let free = values.indices.filter {
                !(values[$0] >= 1 && slope[$0] < 0) && !(values[$0] <= -1 && slope[$0] > 0)
            }

            var improvement: Double?
            for _ in 0..<8 {
                guard let step = Self.step(effects: effects, slope: slope, free: free, damping: damping) else {
                    damping *= 10
                    continue
                }
                var candidate = values
                for (axis, change) in zip(free, step) {
                    candidate[axis] = min(1, max(-1, candidate[axis] + change))
                }
                let candidatePoints = tape.points(for: candidate)
                let candidateSizes = tape.measure(candidatePoints)
                let candidateError = Self.error(candidateSizes, goals, candidate)
                if candidateError < error {
                    improvement = error - candidateError
                    (values, points, sizes, error) = (candidate, candidatePoints, candidateSizes, candidateError)
                    damping = max(damping / 10, 1e-7)
                    break
                }
                damping *= 10
            }
            guard let improvement, improvement > 1e-9 else { break }
        }
        return BodyShape(values: values)
    }

    /// For every axis: how much each measurement changes, relative to its goal.
    private func measureEffects(of values: [Double], points: [AvatarTape.Point], sizes: [Double], goals: [Double]) -> [[Double]] {
        values.indices.map { axis in
            // Moving away from zero is `+probe` on the up side and `-probe` on the down side.
            let direction = values[axis] < 0 ? -1.0 : 1.0
            var moved = points
            tape.move(&moved, axis: axis, value: direction, amount: Self.probe)
            let changed = tape.measure(moved)
            return goals.indices.map { (changed[$0] - sizes[$0]) / (Self.probe * direction) / goals[$0] }
        }
    }

    private static func error(_ sizes: [Double], _ goals: [Double], _ values: [Double]) -> Double {
        let miss = zip(sizes, goals).reduce(0) { sum, pair in
            let relative = (pair.0 - pair.1) / pair.1
            return sum + relative * relative
        }
        return miss + calm * values.reduce(0) { $0 + $1 * $1 }
    }

    /// Solves (JᵀJ + damping) · step = -slope for the free axes with a Cholesky factorisation.
    private static func step(effects: [[Double]], slope: [Double], free: [Int], damping: Double) -> [Double]? {
        let count = free.count
        guard count > 0 else { return nil }
        var lower = [[Double]](repeating: [Double](repeating: 0, count: count), count: count)
        for row in 0..<count {
            for column in 0...row {
                var value = zip(effects[free[row]], effects[free[column]]).reduce(0) { $0 + $1.0 * $1.1 }
                if row == column { value += calm + damping }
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
