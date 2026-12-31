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
        // Shoulders instead of "turn left": nobody has to think about whose left, or about the mirror on the screen.
        case .right: "Sekarang nyamping. Bahu kananmu yang deket HP, tangannya turunin"
        case .back: "Lanjut, punggungmu yang ngadep HP, tangannya buka dikit"
        case .left: "Terakhir, nyamping lagi. Gantian bahu kirimu yang deket HP, tangannya turunin"
        }
    }

    var isSide: Bool { self == .right || self == .left }

    /// To which side of the camera image somebody looks in this pose. ARKit's front camera delivers a mirror image: with
    /// the right shoulder near the phone, the nose points to the left of it.
    var facing: BodyFacing? {
        switch self {
        case .right: .left
        case .left: .right
        case .front, .back: nil
        }
    }
}
