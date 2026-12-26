import Foundation
import Observation

/// F8 – Lemari state: the avatar and its body sliders.
@Observable
final class WardrobeViewModel {

    enum AvatarState {
        case loading, ready, failed
    }

    private(set) var avatarState: AvatarState = .loading

    /// Applied to the avatar right away and remembered on this iPhone only.
    var shape: BodyShape {
        didSet {
            guard shape != oldValue else { return }
            rig.apply(shape)
            save()
        }
    }

    let rig = AvatarRig()

    init() {
        shape = Self.savedShape() ?? BodyShape()
    }

    var heightLabel: String {
        "± \(shape.heightInCentimeters.formatted(.number.precision(.fractionLength(0)))) cm"
    }

    func loadAvatar() async {
        do {
            try await rig.load()
            rig.apply(shape)
            avatarState = .ready
        } catch {
            print("Avatar failed to load: \(error)")
            avatarState = .failed
        }
    }

    func resetShape() {
        shape = BodyShape()
    }

    private func save() {
        guard let data = try? JSONEncoder().encode(shape) else { return }
        UserDefaults.standard.set(data, forKey: AppStorageKey.bodyShape)
    }

    private static func savedShape() -> BodyShape? {
        guard let data = UserDefaults.standard.data(forKey: AppStorageKey.bodyShape) else { return nil }
        return try? JSONDecoder().decode(BodyShape.self, from: data)
    }
}
