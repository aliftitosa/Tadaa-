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
        case .front: "Tangannya buka dikit"
        // Side photos in the training data have the arms straight down.
        case .right: "Putar badan ke kiri, tangannya turunin"
        case .back: "Putar lagi sampai membelakangi HP, tangannya buka dikit"
        case .left: "Terakhir, putar sekali lagi, tangannya turunin"
        }
    }

    var isSide: Bool { self == .right || self == .left }
}
