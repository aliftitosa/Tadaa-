#if !targetEnvironment(simulator)
import Foundation
import Observation
import RealityKit
import SwiftUI

/// F9 – a stiff thing from all sides, with Apple's Object Capture. Photos and model never leave the iPhone.
/// Needs an iPhone with LiDAR; the simulator does not have it at all.
@Observable
final class ObjectScanner {

    enum Phase: Equatable {
        case capturing
        case building(Double)
        case done(URL)
        case failed(String)
    }

    static var isSupported: Bool { ObjectCaptureSession.isSupported && PhotogrammetrySession.isSupported }

    private(set) var phase = Phase.capturing
    private(set) var session: ObjectCaptureSession? = ObjectCaptureSession()

    private let folder = FileManager.default.temporaryDirectory.appending(path: "scan-\(UUID().uuidString)", directoryHint: .isDirectory)
    private var images: URL { folder.appending(path: "foto", directoryHint: .isDirectory) }

    /// Runs from the first look through the camera until the model is there.
    func run() async {
        guard let session else { return }
        do {
            try FileManager.default.createDirectory(at: images, withIntermediateDirectories: true)
        } catch {
            phase = .failed("Penyimpanannya penuh atau nggak bisa dipakai.")
            return
        }
        session.start(imagesDirectory: images)
        for await state in session.stateUpdates {
            if case .completed = state {
                self.session = nil          // the camera has to be let go before the model can be built
                await build()
                return
            }
            if case .failed(let error) = state {
                print("Object capture failed: \(error)")
                phase = .failed("Scan-nya berhenti di tengah. Coba lagi di tempat yang lebih terang.")
                return
            }
        }
    }

    func close() {
        session?.cancel()
        session = nil
        if case .done = phase { return }                        // the wardrobe still has to pick up the model
        try? FileManager.default.removeItem(at: folder)
    }

    private func build() async {
        phase = .building(0)
        let model = folder.appending(path: ItemFile.model)
        do {
            let builder = try PhotogrammetrySession(input: images)
            try builder.process(requests: [.modelFile(url: model)])
            for try await output in builder.outputs {
                switch output {
                case .requestProgress(_, let share):
                    phase = .building(share)
                case .requestError(_, let error):
                    throw error
                case .processingComplete:
                    try? FileManager.default.removeItem(at: images)
                    phase = .done(model)
                    return
                default:
                    break
                }
            }
        } catch {
            print("Model could not be built: \(error)")
        }
        if case .done = phase { return }
        phase = .failed("Modelnya gagal dibikin. Coba scan lagi, muterin barangnya pelan-pelan.")
    }
}
#endif
