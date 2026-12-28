import CoreGraphics
import Foundation
import Observation

/// F8 – runs a hands-free body scan: find the floor, then four photos with spoken instructions.
@Observable
final class BodyScanViewModel {

    enum Phase: Equatable {
        case starting
        case denied
        case unsupported
        case cameraFailed
        case findingFloor
        case ready
        case posing(BodyPose)
        case counting(BodyPose, Int)
        case processing
        case done
        case failed(String)
    }

    private(set) var phase: Phase = .starting
    private(set) var result: BodyScanResult?
    private(set) var preview: CGImage?

    private let camera = BodyCamera()
    private let previewRenderer = BodyPreviewRenderer()
    private let scanner = BodyScanner()
    private let speaker = BodyScanSpeaker()
    private var scan: Task<Void, Never>?

    private static let triesPerPose = 3

    /// Starts the camera and waits until the floor is known.
    func prepare() async {
        guard phase == .starting else { return }
        guard BodyCamera.isSupported else {
            phase = .unsupported
            return
        }
        guard await CameraService.requestAccess() else {
            phase = .denied
            return
        }
        camera.start()
        phase = .findingFloor
        var waits = 0
        while camera.floorHeight == nil {
            do { try await Task.sleep(for: .milliseconds(300)) } catch { return }
            waits += 1
            if waits > 20, camera.previewFrame == nil {     // six seconds without a single image
                phase = .cameraFailed
                return
            }
        }
        phase = .ready
    }

    func restartCamera() {
        camera.stop()
        phase = .starting
        Task { await prepare() }
    }

    /// Keeps `preview` up to date for as long as the preview is on screen.
    func runPreview() async {
        var shown = 0.0
        while !Task.isCancelled {
            if let frame = camera.previewFrame, frame.timestamp != shown {
                shown = frame.timestamp
                preview = await previewRenderer.render(frame)
            }
            try? await Task.sleep(for: .milliseconds(40))
        }
    }

    func start() {
        scan?.cancel()
        result = nil
        speaker.prepare()
        scan = Task { await runScan() }
    }

    /// Back to the start screen, so there is time to put the phone down again.
    func startOver() {
        scan?.cancel()
        result = nil
        phase = .ready
    }

    func stop() {
        scan?.cancel()
        speaker.stop()
        camera.stop()
    }

    private func runScan() async {
        do {
            var views: [BodyPose: BodyView] = [:]
            for pose in BodyPose.allCases {
                views[pose] = try await capture(pose)
            }
            phase = .processing
            result = try await scanner.measure(views)
            phase = .done
            try await speaker.say("Selesai! Cek hasilnya di HP kamu.")
        } catch is CancellationError {
            // The user closed the scan or started over.
        } catch {
            let message = (error as? BodyScanError)?.message ?? "Ada yang gagal waktu ngukur. Coba ulang, ya."
            print("Body scan failed: \(error)")
            phase = .failed(message)
            speaker.start(message)
        }
    }

    private func capture(_ pose: BodyPose) async throws -> BodyView {
        phase = .posing(pose)
        try await speaker.say(pose.instruction)
        var tries = 0
        while true {
            for second in stride(from: pose.countdown, to: 0, by: -1) {
                phase = .counting(pose, second)
                if second <= 3 { speaker.start("\(second)") }
                try await Task.sleep(for: .seconds(1))
            }
            do {
                phase = .processing
                let view = try await scanner.process(camera.takePhoto(), pose: pose)
                try Task.checkCancellation()
                try await speaker.say("Sip.")
                return view
            } catch let error as BodyScanError {
                tries += 1
                guard tries < Self.triesPerPose else { throw error }
                phase = .posing(pose)
                try await speaker.say(error.message)
            }
        }
    }
}
