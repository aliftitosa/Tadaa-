import CoreGraphics
import Observation
import UIKit

/// F3 – Studio state: camera, chosen shade, intensity, and which models are installed.
@Observable
final class StudioViewModel {

    enum CameraState {
        case idle, running, denied, failed
    }

    private(set) var cameraState: CameraState = .idle
    private(set) var frame: CGImage?
    private(set) var faceFound = false

    let hasLandmarkModel: Bool
    let hasParsingModel: Bool

    var selectedShade: LipShade? = LipShade.palette.first
    /// 0…1, shown as "tipis aja / pas / tebel sekalian".
    var intensity = 0.6

    private let camera = CameraService()
    private let pipeline: StudioPipeline
    private var loop: Task<Void, Never>?

    init() {
        let tracker = Self.makeTracker()
        let parser = CoreMLFaceParser()
        hasLandmarkModel = tracker != nil
        hasParsingModel = parser != nil
        pipeline = StudioPipeline(tracker: tracker, parser: parser)
    }

    var isDemoMode: Bool { !hasLandmarkModel || !hasParsingModel }

    var intensityLabel: String {
        switch intensity {
        case ..<0.34: "tipis aja"
        case ..<0.67: "pas"
        default: "tebel sekalian"
        }
    }

    func start() async {
        guard loop == nil else { return }
        guard await CameraService.requestAccess() else {
            cameraState = .denied
            return
        }
        do {
            UIDevice.current.beginGeneratingDeviceOrientationNotifications()
            defer { UIDevice.current.endGeneratingDeviceOrientationNotifications() }
            try camera.configure(heldIn: UIDevice.current.orientation)
        } catch {
            cameraState = .failed
            return
        }
        let frames = camera.frames()
        camera.start()
        cameraState = .running

        loop = Task { [weak self, pipeline] in
            for await frame in frames {
                guard let self else { return }
                if let rendered = await pipeline.process(frame, look: self.currentLook) {
                    self.frame = rendered.image
                    self.faceFound = rendered.faceFound
                }
            }
        }
    }

    func stop() {
        loop?.cancel()
        loop = nil
        camera.stop()
        if cameraState == .running { cameraState = .idle }
    }

    func clearShade() {
        selectedShade = nil
    }

    private var currentLook: LipLook? {
        selectedShade.map { LipLook(shade: $0, intensity: intensity) }
    }

    private static func makeTracker() -> (any FaceTracking)? {
        VisionFaceTracker()
    }
}
