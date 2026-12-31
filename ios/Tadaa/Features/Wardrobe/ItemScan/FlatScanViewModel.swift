import CoreGraphics
import Observation

/// F9 – the front, then the back if the user wants, then into the wardrobe.
@Observable
final class FlatScanViewModel {

    enum Phase {
        case aiming, working, review
    }

    let kind: ItemKind
    private(set) var phase = Phase.aiming
    private(set) var preview: CGImage?
    private(set) var aim = FloorCamera.Aim.searching
    private(set) var sides: [FlatPhoto] = []
    private(set) var problem: String?

    private let camera = FloorCamera()

    init(kind: ItemKind) {
        self.kind = kind
    }

    var canCapture: Bool { phase == .aiming && aim == .ready }

    var instruction: String {
        if let problem { return problem }
        return switch aim {
        case .searching: "Arahin HP ke lantai, gerakin pelan-pelan."
        case .tilted: "Lurusin HP-nya, pas di atas bajunya."
        case .tooLow: "Naikin HP-nya sampai bajunya masuk semua."
        case .ready: sides.isEmpty ? "Pas! Foto bagian depannya." : "Pas! Foto bagian belakangnya."
        }
    }

    /// Feeds the preview until the view goes away.
    func run() async {
        guard FloorCamera.isSupported, await CameraService.requestAccess() else {
            problem = "Tadaa butuh kamera belakang. Izinin dulu di Pengaturan, ya."
            return
        }
        camera.start()
        defer { camera.stop() }
        while !Task.isCancelled {
            if phase == .aiming {
                preview = camera.preview
                aim = camera.aim
            }
            try? await Task.sleep(for: .milliseconds(50))
        }
    }

    func capture() async {
        guard canCapture else { return }
        phase = .working
        problem = nil
        do {
            sides.append(try await FlatPhoto.make(from: camera.capture()))
            phase = .review
        } catch {
            problem = (error as? ItemScanError)?.message ?? ItemScanError.camera.message
            phase = .aiming
        }
    }

    func addBack() {
        phase = .aiming
    }

    func retry() {
        sides.removeLast()
        phase = .aiming
    }

    /// Returns whether it is in the wardrobe now.
    func save(to store: ItemStore) async -> Bool {
        phase = .working
        do {
            try await store.add(sides, as: kind)
            return true
        } catch {
            print("Item could not be saved: \(error)")
            problem = "Nggak kesimpen. Cek sisa penyimpanan iPhone-mu."
            phase = .review
            return false
        }
    }
}
