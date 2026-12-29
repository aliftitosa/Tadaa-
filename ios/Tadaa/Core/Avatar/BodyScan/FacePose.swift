import CoreGraphics
import Foundation

/// The looks at the head, in the order they are taken. To each side twice: a little, for the cheeks and the nose,
/// and nearly a quarter turn, for the ears, the neck and the shape of the head. Then up for what is under the chin,
/// and down for the top of the head.
nonisolated enum FacePose: Int, CaseIterable, Identifiable, Sendable {
    case front, left, leftFar, right, rightFar, up, down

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
        case .down: "Terakhir, nunduk sampai ubun-ubunmu kelihatan"
        }
    }

    var isFar: Bool { self == .leftFar || self == .rightFar }
    var isNod: Bool { self == .up || self == .down }

    /// The user cannot see the screen any more, and ARKit may lose the face.
    var isBlind: Bool { isFar || isNod }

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
        case .up, .down: 0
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
        }
    }

    /// `box` is the face in the image, 0...1. `nil` means: good, hold still.
    /// The first turn may go either way, because people follow the words or the picture, not a sign in the sensor data.
    /// `side` is positive or negative once it is known which way this turn has to go.
    static func check(_ reading: FaceReading?, box: CGRect?, pose: FacePose, side: Double?) -> FaceHint? {
        guard let reading, let box else { return .noFace }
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
}
