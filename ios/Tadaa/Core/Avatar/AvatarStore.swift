import Foundation
import Observation

/// The user's avatar, shared by the Avatar tab (F2) and Lemari (F8). Everything is remembered on this iPhone only.
@Observable
final class AvatarStore {

    enum State {
        case loading, ready, failed
    }

    private(set) var state: State = .loading

    /// False until the first scan; before that there is nobody to dress.
    private(set) var isScanned: Bool {
        didSet { UserDefaults.standard.set(isScanned, forKey: AppStorageKey.hasAvatar) }
    }

    private(set) var shape: BodyShape {
        didSet {
            guard shape != oldValue else { return }
            rig.apply(shape)
            measureAvatar()
            Self.save(shape, for: AppStorageKey.bodyShape)
        }
    }

    var outfit: Outfit {
        didSet {
            guard outfit != oldValue else { return }
            Self.save(outfit, for: AppStorageKey.outfit)
            Task { await dress() }
        }
    }

    /// Hair and colours.
    var appearance: Appearance {
        didSet {
            guard appearance != oldValue else { return }
            Self.save(appearance, for: AppStorageKey.avatarAppearance)
            rig.apply(appearance)
            if appearance.hairstyleID != oldValue.hairstyleID { Task { await dress() } }
        }
    }

    let rig = AvatarRig()

    /// What the avatar measures now, in centimetres.
    private(set) var sizes: BodyMeasurements = [:]
    /// What the avatar should measure.
    private var targets: BodyMeasurements = [:]

    private var fitter: AvatarFitter?
    private var loading: Task<Void, Never>?
    /// From the latest scan, until the avatar has taken over its posture.
    private var newOutline: BodyOutline?
    private var isFitting = false
    private var needsAnotherFit = false

    init() {
        let savedShape = Self.saved(BodyShape.self, for: AppStorageKey.bodyShape) ?? BodyShape()
        shape = savedShape
        outfit = Self.saved(Outfit.self, for: AppStorageKey.outfit) ?? Outfit()
        appearance = Self.saved(Appearance.self, for: AppStorageKey.avatarAppearance) ?? Appearance()
        // Avatars made before this flag existed still count.
        isScanned = UserDefaults.standard.bool(forKey: AppStorageKey.hasAvatar) || savedShape != BodyShape()
    }

    // MARK: Loading

    /// Both tabs ask for the avatar; it is only loaded once.
    func load() async {
        guard state != .ready else { return }
        if loading == nil {
            loading = Task { await loadFiles() }
        }
        await loading?.value
    }

    private func loadFiles() async {
        state = .loading
        do {
            try await rig.load()
            let tape = try await Task.detached { try AvatarTape.load() }.value
            fitter = AvatarFitter(tape: tape)
            rig.apply(shape)
            rig.apply(appearance)
            measureAvatar()
            await dress()
            state = .ready
        } catch {
            print("Avatar failed to load: \(error)")
            state = .failed
            loading = nil           // the next visit tries again
        }
    }

    /// A file that cannot be opened is skipped; the avatar keeps what it wore, or its innerwear.
    private func dress() async {
        let layers: [(String?, AvatarRig.Layer)] = [
            (outfit.top.id, .top), (outfit.bottom.id, .bottom), (appearance.hairstyleID, .hair),
        ]
        for (file, layer) in layers {
            do {
                try await rig.wear(file, as: layer)
            } catch {
                print("\(file ?? "nothing") failed to load: \(error)")
            }
        }
    }

    // MARK: Becoming the user

    /// Rebuilds the avatar from a body scan, starting at the base body.
    func use(_ scan: BodyScanResult) {
        shape = BodyShape()
        targets = sizes
        targets.merge(scan.measurements) { _, new in new }
        newOutline = scan.outline
        if let skin = scan.colors?.skin { appearance.skin = skin }
        if let hair = scan.colors?.hair { appearance.hair = hair }
        isScanned = true
        fitAvatar()
    }

    /// Height is the one thing a photo can get clearly wrong. The other lengths move along with it.
    func correctHeight(to height: Double) {
        UserDefaults.standard.set(height, forKey: AppStorageKey.bodyHeight)
        if !isFitting { targets = sizes }
        if let old = targets[.height], old > 0 {
            for part in BodyMeasure.followsHeight {
                targets[part]? *= height / old
            }
        }
        targets[.height] = height
        fitAvatar()
    }

    /// Runs one fit at a time; changes that arrive meanwhile are picked up by the next one.
    private func fitAvatar() {
        guard let fitter else { return }
        guard !isFitting else {
            needsAnotherFit = true
            return
        }
        isFitting = true
        Task {
            repeat {
                needsAnotherFit = false
                let (target, outline, start) = (targets, newOutline, shape)
                newOutline = nil
                let fitted = await Task.detached(priority: .userInitiated) {
                    fitter.fit(target, outline: outline, from: start)
                }.value
                // A newer scan starts again from the base body, so an older answer must not replace it.
                if newOutline == nil { shape = fitted }
            } while needsAnotherFit
            isFitting = false
        }
    }

    private func measureAvatar() {
        guard let fitter else { return }
        sizes = fitter.tape.measure(shape)
    }

    // MARK: Saving

    private static func save(_ value: some Encodable, for key: String) {
        guard let data = try? JSONEncoder().encode(value) else { return }
        UserDefaults.standard.set(data, forKey: key)
    }

    private static func saved<Value: Decodable>(_ type: Value.Type, for key: String) -> Value? {
        guard let data = UserDefaults.standard.data(forKey: key) else { return nil }
        return try? JSONDecoder().decode(type, from: data)
    }
}
