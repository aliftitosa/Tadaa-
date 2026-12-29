import CoreGraphics
import Foundation
import Observation

/// F8 – hands-free body scan: put the phone down, step back, turn around. No buttons, nothing to type.
@Observable
final class BodyScanViewModel {

    enum Phase: Equatable {
        case starting
        case denied
        case unsupported
        case cameraFailed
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

    private let camera = BodyCamera()
    private let photoMaker = BodyPhotoMaker()
    private let scanner = BodyScanner()
    private let speaker = BodyScanSpeaker()

    private var scan: Task<Void, Never>?
    private var cameraLoop: Task<Void, Never>?
    private var latest: BodyPhoto?
    /// Recent distances to the eyes; their middle is steadier than a single reading.
    private var eyeDistances: [(time: Double, metres: Double)] = []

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

    /// Also used to start over.
    func begin() {
        scan?.cancel()
        result = nil
        latest = nil
        eyeDistances = []
        phase = .starting
        speaker.prepare()
        camera.start()
        runCameraLoop()
        scan = Task { await runScan() }
    }

    /// The other measurements depend on the height, so they are worked out again.
    /// Adults do not grow, so a corrected height is remembered (on this iPhone only) and used for every later scan.
    func correctHeight(to height: Double) {
        UserDefaults.standard.set(height, forKey: AppStorageKey.bodyHeight)
        guard let views = result?.views else { return }
        let colors = result?.colors
        scan?.cancel()
        scan = Task {
            if let corrected = try? await scanner.measure(views, height: height, colors: colors), !Task.isCancelled {
                result = corrected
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

            var views: [BodyPose: BodyView] = [:]
            var height: Double?
            var colors: BodyColors?
            for pose in BodyPose.allCases {
                let (photo, view) = try await photograph(pose)
                views[pose] = view
                if pose == .front {
                    guard let distance = steadyEyeDistance(at: photo) else { throw BodyScanError.hint(.faceHidden) }
                    let measured = try await scanner.height(of: view, in: photo, eyeDistance: distance)
                    height = Self.correctedHeight ?? measured
                    colors = await scanner.colors(of: view, in: photo)
                }
            }
            guard let height else { throw BodyScanError.implausibleHeight }
            phase = .processing
            result = try await scanner.measure(views, height: height, colors: colors)
            phase = .done
            speaker.start("Selesai! Cek hasilnya di HP.")
        } catch is CancellationError {
            // Closed or started over.
        } catch {
            print("Body scan failed: \(error)")
            let message = (error as? BodyScanError)?.message ?? "Ada yang gagal waktu ngukur. Coba ulang, ya."
            phase = .failed(message)
            speaker.start(message)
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
