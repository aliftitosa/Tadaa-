import Foundation

/// What the user should change before the photo can be taken. Shown and read out loud.
nonisolated enum BodyHint: Equatable, Sendable {
    case noPerson
    case crowded
    case stepBack
    case tooClose
    case comeCloser
    case faceHidden
    case armsOut
    case armsLower
    case turnSideways
    case rightShoulderNear
    case leftShoulderNear
    case unclear

    var message: String {
        switch self {
        case .noPerson: "Berdiri di depan HP, ya"
        case .crowded: "Sendirian dulu, ya"
        case .stepBack: "Mundur lagi, kakimu belum kelihatan"
        case .tooClose: "Mundur selangkah lagi"
        case .comeCloser: "Maju dikit"
        case .faceHidden: "Maju dikit, lihat ke HP"
        case .armsOut: "Tangannya buka lagi dikit"
        case .armsLower: "Tangannya turunin dikit"
        case .turnSideways: "Putar lagi, badannya nyamping"
        case .rightShoulderNear: "Kebalik. Bahu kananmu yang deket HP"
        case .leftShoulderNear: "Kebalik. Bahu kirimu yang deket HP"
        case .unclear: "Fotonya kurang jelas, ulang sekali, ya"
        }
    }

    /// `nil` when the pose looks like the photos the model learned from.
    /// Widths come from BodyM: seen from the front 0.35–0.77 of the body height, from the side 0.15–0.28.
    static func check(_ silhouette: BodySilhouette, facing: BodyFacing?, pose: BodyPose) -> BodyHint? {
        if silhouette.share < 0.4 { return .comeCloser }
        if pose.isSide {
            if silhouette.widthToHeight > 0.32 || facing == .camera { return .turnSideways }
            // Both sides are needed; twice the same one hides how somebody really stands.
            if let facing, facing != pose.facing { return pose == .right ? .rightShoulderNear : .leftShoulderNear }
            return nil
        }
        if silhouette.widthToHeight < 0.36 { return .armsOut }
        return silhouette.widthToHeight > 0.72 ? .armsLower : nil       // arms half way down, not a T
    }
}
