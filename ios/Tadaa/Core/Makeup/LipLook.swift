/// What to paint on the lips for one frame.
nonisolated struct LipLook: Sendable {
    let shade: LipShade
    /// 0 = nothing, 1 = full colour.
    let intensity: Double
}
