import Foundation

/// The four photos of a body scan, in the order they are taken: a quarter turn to the left each time.
nonisolated enum BodyPose: Int, CaseIterable, Identifiable, Sendable {
    case front, right, back, left

    var id: Int { rawValue }

    var title: String {
        switch self {
        case .front: "Depan"
        case .right: "Sisi kanan"
        case .back: "Belakang"
        case .left: "Sisi kiri"
        }
    }

    /// Read out loud, because the screen faces away from the user.
    var instruction: String {
        switch self {
        case .front: "Hadap ke kamera. Buka kaki sedikit, dan renggangkan tangan dari badan."
        // Side photos in the training data have the arms straight down.
        case .right, .left: "Putar badan seperempat ke kiri. Tangan lurus ke bawah, nempel di badan."
        case .back: "Putar seperempat ke kiri lagi, sampai membelakangi kamera. Renggangkan tangan dari badan."
        }
    }

    var countdown: Int { self == .front ? 10 : 5 }

    var isSide: Bool { self == .right || self == .left }

    /// The model only knows fronts and right sides (BodyM). Seen from the other side, the outline is mirrored.
    var isMirrored: Bool { self == .back || self == .left }

    /// How far the middle of the body stands behind the part of the feet closest to the camera, in metres.
    /// Checked against rendered avatars of known height.
    var feetToBody: Double {
        switch self {
        case .front: 0.12
        case .right, .left: 0.19
        case .back: 0.05
        }
    }
}
