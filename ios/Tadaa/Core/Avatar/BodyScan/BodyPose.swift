import Foundation

/// The four photos of a body scan, in the order they are taken: a quarter turn each time.
nonisolated enum BodyPose: Int, CaseIterable, Identifiable, Sendable {
    case front, right, back, left

    var id: Int { rawValue }

    var title: String {
        switch self {
        case .front: "Depan"
        case .right: "Samping"
        case .back: "Belakang"
        case .left: "Samping lagi"
        }
    }

    /// Short on purpose: shown large, and read out loud for when the user cannot see the screen.
    var instruction: String {
        switch self {
        case .front: "Tangan sedikit menjauh dari badan"
        // Side photos in the training data have the arms straight down.
        case .right: "Putar ke kiri, tangan ke bawah"
        case .back: "Putar lagi, tangan sedikit menjauh dari badan"
        case .left: "Putar sekali lagi, tangan ke bawah"
        }
    }

    var isSide: Bool { self == .right || self == .left }
}
