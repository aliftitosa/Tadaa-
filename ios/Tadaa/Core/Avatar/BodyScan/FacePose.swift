import CoreGraphics
import Foundation

/// The looks at the head, in the order they are taken. To each side twice: a little, for the cheeks and the nose,
/// and nearly a quarter turn, for the ears, the neck and the shape of the head. Then up for what is under the chin,
/// and down for the top of the head. The last three each feed one part of the head that is modelled on its own:
/// near for the eyes and the skin, closed for the eyelids, behind for the hair at the back.
nonisolated enum FacePose: Int, CaseIterable, Identifiable, Sendable {
    case front, left, leftFar, right, rightFar, up, down, near, closed, behind

    var id: Int { rawValue }

    /// Shown large and read out loud.
    var instruction: String {
        switch self {
        case .front: "Oke, taruh mukamu di garis ini, ya"
        case .left: "Nah, sekarang tengok kiri, pelan-pelan aja"
        case .leftFar: "Terus nengok lagi, sampai mukamu nyamping"
        case .right: "Sip, gantian tengok kanan"
        case .rightFar: "Terus lagi, sampai mukamu nyamping"
        case .up: "Balik lihat depan, terus dongak pelan-pelan"
        case .down: "Sekarang nunduk, sampai ubun-ubunmu kelihatan"
        case .near: "Balik lihat depan, terus deketin HP-nya sampai mukamu penuh di garis"
        case .closed: "Tahan di situ, terus merem sebentar"
        case .behind: "Sip, buka matamu. Terakhir, pegang HP-nya di belakang kepala, layarnya ngadep ke rambut"
        }
    }

    var isFar: Bool { self == .leftFar || self == .rightFar }
    var isNod: Bool { self == .up || self == .down }

    /// The user cannot see the screen any more, and ARKit may lose the face.
    var isBlind: Bool { isFar || isNod || self == .closed || self == .behind }

    /// Makes one part of the head better, but the avatar also works without it. Skipped when it does not succeed.
    var isExtra: Bool { self == .near || self == .closed || self == .behind }

    /// The look before this one is on the same side, so the guide starts there.
    var guideStart: Double {
        switch self {
        case .leftFar: FacePose.left.turn
        case .rightFar: FacePose.right.turn
        default: 0
        }
    }

    /// Where the guide turns to, in degrees. Positive is the user's own left.
    var turn: Double {
        switch self {
        case .front: 0
        case .left: 35
        case .leftFar: 80
        case .right: -35
        case .rightFar: -80
        case .up, .down, .near, .closed: 0
        case .behind: 180
        }
    }

    /// The same for looking up (positive) and down.
    var nod: Double {
        switch self {
        case .up: 32
        case .down: -45
        default: 0
        }
    }
}

/// What the user should change before the face can be taken. Shown and read out loud.
nonisolated enum FaceHint: Equatable, Sendable {
    case noFace, tooFar, tooClose, offCentre, lookStraight, relax, turnMore, turnLess, otherWay
    case closeEyes, goBehind, tooCloseBehind, holdStill

    var message: String {
        switch self {
        case .noFace: "Oke, taruh mukamu di garis ini, ya"
        case .tooFar: "Deketin HP-nya dikit"
        case .tooClose: "Jauhin HP-nya dikit"
        case .offCentre: "Geser dikit, mukamu belum di tengah"
        case .lookStraight: "Lihat lurus ke layar, ya"
        case .relax: "Santai aja, mulutnya ditutup dulu"
        case .turnMore: "Dikit lagi"
        case .turnLess: "Eh, kelewatan. Balik dikit"
        case .otherWay: "Eh, ke arah satunya"
        case .closeEyes: "Merem dulu, ya"
        case .goBehind: "Terus, sampai ke belakang kepala"
        case .tooCloseBehind: "Jauhin dikit, biar belakang kepalamu kelihatan semua"
        case .holdStill: "Tahan, ya"
        }
    }

    /// `box` is the face in the image, 0...1. `nil` means: good, hold still.
    /// The first turn may go either way, because people follow the words or the picture, not a sign in the sensor data.
    /// `side` is positive or negative once it is known which way this turn has to go.
    static func check(_ reading: FaceReading?, box: CGRect?, pose: FacePose, side: Double?) -> FaceHint? {
        guard let reading, let box else { return .noFace }
        if pose == .near || pose == .closed {
            // As close as the sensor still measures, about 25 cm, so the iris gets as many pixels as possible.
            if box.height < (pose == .near ? 0.5 : 0.42) { return .tooFar }
            if box.height > (pose == .near ? 0.68 : 0.76) { return .tooClose }
            if abs(box.midX - 0.5) > 0.14 || abs(box.midY - 0.5) > 0.16 { return .offCentre }
            if abs(reading.turn) > 12 || reading.offAxis > 25 { return .lookStraight }
            if pose == .closed { return reading.areEyesClosed ? nil : .closeEyes }
            return reading.isCalm ? nil : .relax
        }
        // The dotted head is 0.46 of the image high; ARKit's face stops at the forehead, so it is smaller.
        // Nodding makes it look shorter.
        if box.height < (pose.isNod ? 0.16 : 0.26) { return .tooFar }
        if box.height > 0.48 { return .tooClose }

        guard pose != .front else {
            if abs(box.midX - 0.5) > 0.1 || abs(box.midY - 0.5) > 0.1 { return .offCentre }
            if abs(reading.turn) > 10 || reading.offAxis > 25 { return .lookStraight }
            return reading.isCalm ? nil : .relax
        }
        if pose.isNod {
            if abs(box.midX - 0.5) > 0.22 || abs(box.midY - 0.5) > 0.25 { return .offCentre }
            if abs(reading.turn) > 25 { return .lookStraight }
            let nodded = pose == .up ? reading.nod : -reading.nod
            return nodded < (pose == .up ? 20 : 28) ? .turnMore : nil
        }
        let room = pose.isFar ? 0.3 : 0.22
        if abs(box.midX - 0.5) > room || abs(box.midY - 0.5) > 0.18 { return .offCentre }
        if let side, abs(reading.turn) > 15, (reading.turn > 0) != (side > 0) { return .otherWay }
        let turned = abs(reading.turn)
        if pose.isFar { return turned < 60 ? .turnMore : nil }
        if turned < 25 { return .turnMore }
        return turned > 50 ? .turnLess : nil
    }

    /// For the look from behind. There is no face to go by, only how far away the hair is and where the phone went.
    /// `isBehind` is nil when this iPhone cannot follow its own movement.
    static func checkBehind(_ photo: BodyPhoto, isBehind: Bool?) -> FaceHint? {
        if photo.frame.face != nil || isBehind == false { return .goBehind }
        let places = [0.35, 0.5, 0.65].flatMap { (x: Double) -> [CGPoint] in
            [0.35, 0.5, 0.65].map { (y: Double) -> CGPoint in CGPoint(x: x, y: y) }
        }
        // Black hair swallows much of the sensor's light, so a few readings have to do.
        let near = photo.measuredDistances(at: places).compactMap { $0 }.filter { $0 < 0.8 }.sorted()
        guard near.count >= 3 else { return .tooCloseBehind }
        return near[near.count / 2] > 0.5 ? .tooFar : nil
    }
}
