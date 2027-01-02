import CoreGraphics
import Foundation
import Observation

/// F9 – the front, then the back if the user wants, then into the wardrobe. What it is, the app finds out by itself.
@Observable
final class FlatScanViewModel {

    enum Phase {
        case aiming, working, review
    }

    /// From the photo, or what the user made of it. `nil` while nobody knows.
    var kind: ItemKind?
    private(set) var guess: ItemGuess?
    /// What the camera seems to look at now.
    private(set) var live: ItemKind?
    private(set) var phase = Phase.aiming
    private(set) var preview: CGImage?
    private(set) var aim = FloorCamera.Aim.searching
    private(set) var sides: [FlatPhoto] = []
    private(set) var problem: String?

    private let camera = FloorCamera()
    private var recognizer: ItemRecognizer?

    var canCapture: Bool { phase == .aiming && aim == .ready }

    /// Shoes and the like are not photographed from above.
    var stiffKind: ItemKind? { sides.isEmpty ? live.flatMap { $0.isFabric ? nil : $0 } : nil }

    var instruction: String {
        if let problem { return problem }
        return switch aim {
        case .searching: "Arahin HP ke barangmu di lantai, gerakin pelan-pelan."
        case .tilted: "Lurusin HP-nya, pas di atas barangnya."
        case .tooLow: "Naikin HP-nya sampai barangnya masuk semua."
        case .ready: sides.isEmpty ? "Pas! Foto bagian depannya." : "Pas! Foto bagian belakangnya."
        }
    }

    var advice: String {
        (kind ?? live)?.advice ?? "Gelar di lantai polos, ratain kusutnya. Lengan atau kakinya agak dibuka."
    }

    /// Feeds the preview until the view goes away.
    func run() async {
        guard FloorCamera.isSupported, await CameraService.requestAccess() else {
            problem = "Tadaa butuh kamera belakang. Izinin dulu di Pengaturan, ya."
            return
        }
        recognizer = ItemRecognizer()
        camera.start()
        defer { camera.stop() }
        let watching = Task { await watch() }
        defer { watching.cancel() }
        while !Task.isCancelled {
            if phase == .aiming {
                preview = camera.preview
                aim = camera.aim
            }
            try? await Task.sleep(for: .milliseconds(50))
        }
    }

    /// Looks a few times per second; more often only costs battery.
    private func watch() async {
        var recent = LiveGuess()
        while !Task.isCancelled {
            if phase == .aiming, sides.isEmpty, let preview, let recognizer {
                if let chances = await recognizer.chances(in: preview) { recent.add(chances) }
                live = recent.kind
            } else {
                recent.clear()
            }
            try? await Task.sleep(for: .milliseconds(250))
        }
    }

    func capture() async {
        guard canCapture else { return }
        phase = .working
        problem = nil
        do {
            let image = try await camera.capture()
            let side = try await FlatPhoto.make(from: image)
            if sides.isEmpty { await recognize(side, in: image) }
            sides.append(side)
            phase = .review
        } catch {
            problem = (error as? ItemScanError)?.message ?? ItemScanError.camera.message
            phase = .aiming
        }
    }

    /// Only the front: a back has no buttons and no zip.
    private func recognize(_ side: FlatPhoto, in image: CGImage) async {
        guard let closeUp = image.cropping(to: side.place), let chances = await recognizer?.chances(in: closeUp) else {
            (guess, kind) = (nil, nil)
            return
        }
        guess = ItemGuess(chances)
        kind = guess?.sure.flatMap { $0.isFabric ? $0 : nil }
    }

    func addBack() {
        phase = .aiming
    }

    func retry() {
        sides.removeLast()
        if sides.isEmpty { (guess, kind) = (nil, nil) }
        phase = .aiming
    }

    /// Returns whether it is in the wardrobe now.
    func save(to store: ItemStore) async -> Bool {
        guard let kind else { return false }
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
