nonisolated enum FaceAnalysisError: Error {
    /// The model ran but its output does not match the contract in its model card.
    case unexpectedOutput(String)
}
