import CoreGraphics
import Foundation
import Observation
import simd

/// F8 – hands-free body scan: put the phone down, step back, turn around. No buttons, nothing to type.
@Observable
final class BodyScanViewModel {

    /// What this scan is for. The body does not change with every haircut, so the head can be done alone.
    nonisolated enum Part: String, Identifiable {
        case head, everything
        var id: String { rawValue }
    }

    let part: Part

    init(part: Part) {
        self.part = part
    }

    enum Phase: Equatable {
        case starting
        case denied
        case unsupported
        case cameraFailed
        /// Step one: the face. No hint means: hold still.
        case face(FacePose, FaceHint?)
        /// Between the face and the body: the phone has to be put down.
        case introducingBody
        /// Saying what to do next, while the user turns.
        case instructing(BodyPose)
        /// Waiting until the pose is right; the hint says what is still wrong.
        case posing(BodyPose, BodyHint?)
        case counting(BodyPose, Int)
        case processing
        case done
        case failed(String)
    }

    private(set) var phase: Phase = .starting
    private(set) var result: BodyScanResult?
    private(set) var preview: CGImage?
    #if DEBUG
    /// The full photos behind the result, for the notebooks.
    private(set) var shots: [BodyPose: BodyShot] = [:]
    #endif

    private let camera = BodyCamera()
    private let photoMaker = BodyPhotoMaker()
    private let scanner = BodyScanner()
    private let speaker = BodyScanSpeaker()

    private var scan: Task<Void, Never>?
    private var cameraLoop: Task<Void, Never>?
    private var latest: BodyPhoto?
    /// Recent distances to the eyes; their middle is steadier than a single reading.
    private var eyeDistances: [(time: Double, metres: Double)] = []
    /// Kept when only the body has to be done again.
    private(set) var face: FaceScan?
    /// The last frame in which ARKit still knew the face; turned far away it loses it.
    private var lastSeen: FaceReading?
    /// How long the face has been held still, 0...1.
    private(set) var faceProgress = 0.0

    // MARK: Actions

    func open() async {
        guard phase == .starting else { return }
        guard BodyCamera.isSupported else {
            phase = .unsupported
            return
        }
        guard await CameraService.requestAccess() else {
            phase = .denied
            return
        }
        begin()
    }

    /// Everything again, from the face on.
    func restart() {
        face = nil
        begin()
    }

    /// Also used to try again; a finished face is kept.
    func begin() {
        scan?.cancel()
        result = nil
        #if DEBUG
        shots = [:]
        #endif
        latest = nil
        eyeDistances = []
        faceProgress = 0
        camera.readsFace = false
        phase = .starting
        speaker.prepare()
        camera.start(followsPhone: face == nil)
        runCameraLoop()
        scan = Task { await runScan() }
    }

    /// The other measurements depend on the height, so they are worked out again.
    /// Adults do not grow, so a corrected height is remembered (on this iPhone only) and used for every later scan.
    func correctHeight(to height: Double) {
        UserDefaults.standard.set(height, forKey: AppStorageKey.bodyHeight)
        guard let result, let face else { return }
        let (views, colors) = (result.views, result.colors)
        scan?.cancel()
        scan = Task {
            if let corrected = try? await scanner.measure(views, height: height, colors: colors, face: face), !Task.isCancelled {
                self.result = corrected
            }
        }
    }

    func close() {
        scan?.cancel()
        cameraLoop?.cancel()
        speaker.stop()
        camera.stop()
    }

    private static var correctedHeight: Double? {
        let height = UserDefaults.standard.double(forKey: AppStorageKey.bodyHeight)
        return (120...220).contains(height) ? height : nil
    }

    // MARK: Scan

    private func runScan() async {
        do {
            var waits = 0
            while latest == nil {
                try await Task.sleep(for: .milliseconds(200))
                waits += 1
                if waits > 30 {         // six seconds without a single image
                    phase = .cameraFailed
                    return
                }
            }

            var face: FaceScan
            if let known = self.face {
                face = known
            } else {
                face = try await scanFace()
                self.face = face
            }
            camera.readsFace = false
            guard part == .everything else {
                phase = .done
                speaker.start("Tadaa! Udah jadi. Cek hasilnya di HP.")
                return
            }
            camera.start(followsPhone: false)
            eyeDistances = []
            phase = .introducingBody
            try await speaker.say("Mukanya beres! Sekarang badan. Sandarin HP-nya, terus mundur sampai kakimu kelihatan.")

            var views: [BodyPose: BodyView] = [:]
            var height: Double?
            var colors: BodyColors?
            for pose in BodyPose.allCases {
                let (photo, view) = try await photograph(pose)
                views[pose] = view
                #if DEBUG
                shots[pose] = await scanner.shot(from: photo)
                #endif
                if pose == .back {
                    face.back = FaceShot(back: photo)
                    self.face = face
                }
                if pose == .front {
                    guard let distance = steadyEyeDistance(at: photo) else { throw BodyScanError.hint(.faceHidden) }
                    let measured = try await scanner.height(of: view, in: photo, eyeDistance: distance)
                    height = Self.correctedHeight ?? measured
                    colors = await scanner.colors(of: view, in: photo, face: face)
                }
            }
            guard let height else { throw BodyScanError.implausibleHeight }
            phase = .processing
            result = try await scanner.measure(views, height: height, colors: colors, face: face)
            phase = .done
            speaker.start("Tadaa! Udah jadi. Cek hasilnya di HP.")
        } catch is CancellationError {
            // Closed or started over.
        } catch {
            print("Body scan failed: \(error)")
            let message = (error as? BodyScanError)?.message ?? "Ada yang gagal waktu ngukur. Coba ulang, ya."
            phase = .failed(message)
            speaker.start(message)
        }
    }

    /// All looks at the head, one after the other. Takes each by itself once it has been held still for a moment.
    private func scanFace() async throws -> FaceScan {
        camera.readsFace = true
        lastSeen = nil

        var shots: [FacePose: FaceShot] = [:]
        for pose in FacePose.allCases {
            let left = shots[.left]?.turn
            let side: Double? = switch pose {
            case .front, .left, .up, .down, .near, .closed, .behind: nil
            case .leftFar: left
            case .right, .rightFar: left.map { -$0 }
            }
            shots[pose] = try await lookAtFace(pose, side: side)
            faceProgress = 1
        }
        guard let scan = FaceScan(shots: shots) else { throw BodyScanError.hint(.faceHidden) }
        return scan
    }

    /// `nil` when an extra look did not succeed in time.
    private func lookAtFace(_ pose: FacePose, side: Double?) async throws -> FaceShot? {
        let clock = ContinuousClock()
        faceProgress = 0
        phase = .face(pose, pose == .front ? .noFace : .turnMore)
        speaker.start(pose.instruction)

        let begin = clock.now
        let pause: Duration = pose == .behind ? .seconds(9) : .seconds(4)       // the arm needs time to get there
        var lastSpoken = begin
        var candidate: FaceHint?
        var badChecks = 0
        var goodChecks = 0
        var checked = 0.0
        let needed = pose.isBlind ? 10 : 8
        var lastAngle = 0.0
        var lastView: SIMD3<Float>?
        while true {
            try await Task.sleep(for: .milliseconds(100))
            if pose.isExtra, goodChecks == 0, clock.now - begin > .seconds(30) {
                try await speaker.say("Nggak apa-apa, yang ini dilewat dulu")
                return nil
            }
            guard let photo = latest, photo.frame.timestamp != checked else { continue }
            checked = photo.frame.timestamp

            if let face = photo.frame.face { lastSeen = face }
            var found = pose == .behind
                ? FaceHint.checkBehind(photo, isBehind: isBehind(photo))
                : FaceHint.check(photo.frame.face, box: photo.faceBox, pose: pose, side: side)
            // Turned away ARKit loses the face. If it was well on its way there, that is exactly what we want.
            if photo.frame.face == nil, let lastSeen, wasNearlyThere(lastSeen, pose: pose, side: side) { found = nil }
            // The photo waits until the head stops moving: the depth image is a blink older than the photo, and while
            // moving they would show the head in two places.
            if pose != .front, found == nil, let face = photo.frame.face {
                let angle = pose.isNod ? face.nod : face.turn
                if abs(angle - lastAngle) > 2.5 { found = .turnMore }
                lastAngle = angle
            }
            if pose == .behind {
                let back = photo.frame.transform.columns.2
                let view = SIMD3<Float>(back.x, back.y, back.z)
                if found == nil, let lastView, simd_distance(view, lastView) > 0.04 { found = .holdStill }
                lastView = view
            }
            guard let hint = found else {
                badChecks = 0
                goodChecks += 1
                faceProgress = Double(goodChecks) / Double(needed)
                phase = .face(pose, nil)
                if pose.isBlind, goodChecks == 2 { speaker.start("Tahan, ya") }     // the screen is out of sight
                if goodChecks >= needed, let shot = FaceShot(photo: photo, pose: pose, lastSeen: lastSeen) { return shot }
                continue
            }

            // Single readings can be wrong, so advice only shows once it stays the same for a moment.
            badChecks = hint == candidate ? badChecks + 1 : 1
            candidate = hint
            goodChecks = max(0, goodChecks - 2)
            faceProgress = Double(goodChecks) / Double(needed)
            guard badChecks >= 5 else { continue }
            goodChecks = 0
            faceProgress = 0
            phase = .face(pose, hint)
            if !speaker.isSpeaking, clock.now - lastSpoken > pause {
                speaker.start(hint.message)
                lastSpoken = clock.now
            }
        }
    }

    /// Seen from the head as it was last known: is the phone on the side of the hair? `nil` when that cannot be known.
    private func isBehind(_ photo: BodyPhoto) -> Bool? {
        guard camera.followsPhone, let head = lastSeen?.transform else { return nil }
        let away = photo.frame.transform.columns.3 - head.columns.3
        let nose = head.columns.2
        let direction = SIMD2<Float>(away.x, away.z)
        let forward = SIMD2<Float>(nose.x, nose.z)
        let size = simd_length(direction) * simd_length(forward)
        guard size > 0.001 else { return nil }
        return simd_dot(direction, forward) / size < -0.5
    }

    private func wasNearlyThere(_ face: FaceReading, pose: FacePose, side: Double?) -> Bool {
        switch pose {
        case .leftFar, .rightFar: abs(face.turn) > 45 && (side.map { ($0 > 0) == (face.turn > 0) } ?? true)
        case .up: face.nod > 15
        case .down: face.nod < -20
        default: false
        }
    }

    /// Waits until the pose is right, counts down and takes the photo.
    private func photograph(_ pose: BodyPose) async throws -> (BodyPhoto, BodyView) {
        // The first pose explains itself through hints; the user is still walking away from the phone.
        if pose == .front {
            phase = .posing(pose, .noPerson)
        } else {
            phase = .instructing(pose)
            try await speaker.say(pose.instruction)
            try await Task.sleep(for: .seconds(1.5))        // time to turn before giving more advice
        }

        let clock = ContinuousClock()
        var lastSpoken: (hint: BodyHint, time: ContinuousClock.Instant)?
        var candidate: BodyHint?
        var badChecks = 0
        var goodChecks = 0

        while true {
            try await Task.sleep(for: .milliseconds(150))
            guard let photo = latest else { continue }

            if let hint = try await advice(for: photo, pose: pose) {
                // Single checks can be wrong, so advice only shows once it stays the same for a moment.
                badChecks = hint == candidate ? badChecks + 1 : 1
                candidate = hint
                goodChecks = max(0, goodChecks - 1)
                guard badChecks >= 4 else { continue }

                goodChecks = 0
                phase = .posing(pose, hint)
                let pause = lastSpoken.map { clock.now - $0.time } ?? .seconds(60)
                let isDue = lastSpoken?.hint == hint ? pause > .seconds(10) : pause > .seconds(3)
                if !speaker.isSpeaking, isDue {
                    speaker.start(hint.message)
                    lastSpoken = (hint, clock.now)
                }
                continue
            }

            badChecks = 0
            goodChecks += 1
            if goodChecks == 2 { phase = .posing(pose, nil) }
            guard goodChecks >= 4 else { continue }

            for second in [3, 2, 1] {
                phase = .counting(pose, second)
                speaker.start("\(second)")
                try await Task.sleep(for: .seconds(1))
            }
            guard let shot = latest else { continue }
            do {
                phase = .processing
                let view = try await scanner.process(shot, pose: pose)
                if pose == .front, steadyEyeDistance(at: shot) == nil { throw BodyScanError.hint(.faceHidden) }
                try Task.checkCancellation()
                try await speaker.say("Sip")
                return (shot, view)
            } catch BodyScanError.hint(let hint) {
                (goodChecks, badChecks) = (0, 0)
                phase = .posing(pose, hint)
                try await speaker.say(hint.message)
                lastSpoken = (hint, clock.now)
            }
        }
    }

    private func advice(for photo: BodyPhoto, pose: BodyPose) async throws -> BodyHint? {
        if let hint = try await scanner.check(photo, pose: pose) { return hint }
        guard pose == .front else { return nil }
        guard let distance = steadyEyeDistance(at: photo) else { return .faceHidden }
        // From nearby the legs look too long and the head too small; BodyM was photographed from further away.
        return distance < 1.7 ? .tooClose : nil
    }

    /// The middle of the readings from the second before the photo, when there are enough and they agree.
    private func steadyEyeDistance(at photo: BodyPhoto) -> Double? {
        let time = photo.frame.timestamp
        let recent = eyeDistances.filter { $0.time > time - 1 && $0.time <= time }.map { $0.metres }.sorted()
        guard recent.count >= 5 else { return nil }
        let middle = recent[recent.count / 2]
        guard recent[recent.count * 9 / 10] - recent[recent.count / 10] < 0.1 * middle else { return nil }
        return middle
    }

    // MARK: Camera

    private func runCameraLoop() {
        cameraLoop?.cancel()
        cameraLoop = Task {
            var shown = 0.0
            while !Task.isCancelled {
                if let frame = camera.frame, frame.timestamp != shown {
                    shown = frame.timestamp
                    if let distance = frame.eyeDistance {
                        eyeDistances.append((frame.timestamp, distance))
                        if eyeDistances.count > 200 { eyeDistances.removeFirst(100) }
                    }
                    let photo = await photoMaker.photo(from: frame)
                    if Task.isCancelled { return }
                    latest = photo
                    preview = photo?.image
                }
                try? await Task.sleep(for: .milliseconds(25))
            }
        }
    }
}
