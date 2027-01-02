/// F9 – one picture from a moving camera can be wrong, so the answer is the average of the last few.
nonisolated struct LiveGuess {
    private static let most = 5
    private var recent: [[String: Double]] = []

    mutating func add(_ chances: [String: Double]) {
        recent = (recent + [chances]).suffix(Self.most)
    }

    mutating func clear() { recent = [] }

    /// `nil` until there is something to say.
    var kind: ItemKind? {
        guard recent.count == Self.most else { return nil }
        let average = recent.reduce(into: [String: Double]()) { sum, chances in
            for (name, chance) in chances { sum[name, default: 0] += chance / Double(Self.most) }
        }
        return ItemGuess(average)?.sure
    }
}
