import Foundation
import Observation
import RealityKit
import simd
import TadaaCloth

/// The user's avatar, shared by the Avatar tab (F2) and Lemari (F8). Everything is remembered on this iPhone only.
@Observable
final class AvatarStore {

    enum State {
        case loading, ready, failed
    }

    /// Whether clothes are falling on the real avatar right now.
    enum Fitting: Equatable {
        case idle, working(Double), failed(String)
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

    /// Whoever is shown, with the light around it. Add this to a `RealityView`.
    let scene = Entity()
    private let figure = Entity()
    private let plainLight = DirectionalLight()
    private let studio = AvatarStudio.lights()

    /// The user's real avatar. While there is one, it is shown instead of the rig.
    private var twin: TwinAvatar?
    var hasTwin: Bool { twin != nil }
    var canDress: Bool { twin?.body != nil }

    /// The scanned items the real avatar wears, from the inside out.
    private(set) var worn: [ScannedItem] {
        didSet { Self.save(worn, for: AppStorageKey.wornItems) }
    }
    private(set) var fitting: Fitting = .idle
    /// Item -> how much room it leaves, per place.
    private(set) var fits: [ScannedItem.ID: [Fit]] = [:]
    /// What the avatar was last seen in, to go back to when an item cannot be put on.
    private var shown: [ScannedItem] = []
    private var dressing: Task<Void, Never>?
    private var dressingNumber = 0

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
        worn = Self.saved([ScannedItem].self, for: AppStorageKey.wornItems) ?? []
        // Avatars made before this flag existed still count.
        isScanned = UserDefaults.standard.bool(forKey: AppStorageKey.hasAvatar) || savedShape != BodyShape()

        plainLight.light.intensity = 1500
        plainLight.look(at: [0, 1, 0], from: [-1.5, 2.5, 2.5], relativeTo: nil)
        figure.addChild(rig.root)
        scene.addChild(figure)
        scene.addChild(plainLight)
        scene.addChild(studio)
        studio.isEnabled = false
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
        await loadTwin()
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

    /// Turns whoever is shown around its vertical axis.
    func turn(to radians: Float) {
        figure.orientation = simd_quatf(angle: radians, axis: [0, 1, 0])
    }

    // MARK: The real avatar

    /// Keeps the picked file and shows it, in the first trousers and the first shirt that came along.
    func useTwin(from file: URL) async throws {
        let items = try await ItemStore.adopt(try await TwinAvatar.save(from: file))
        let first = [ItemKind.Slot.bottom, .top].compactMap { slot in items.first { $0.kind.slot == slot } }
        if !first.isEmpty { worn = first }
        show(try await TwinAvatar())
        isScanned = true
    }

    func removeTwin() {
        do {
            try TwinAvatar.remove()
            show(nil)
        } catch {
            print("Twin avatar could not be removed: \(error)")
        }
    }

    /// Without it the simpler avatar still works.
    private func loadTwin() async {
        guard twin == nil, TwinAvatar.isSaved else { return }
        do {
            show(try await TwinAvatar())
        } catch {
            print("Twin avatar failed to load: \(error)")
        }
    }

    /// Puts an item on, or takes it off. It replaces whatever was worn in the same place.
    func toggle(_ item: ScannedItem) {
        guard canDress, let slot = item.kind.slot else { return }
        if worn.contains(where: { $0.id == item.id }) {
            worn.removeAll { $0.id == item.id }
        } else {
            worn = (worn.filter { $0.kind.slot != slot } + [item]).sorted { ($0.kind.slot ?? .outer) < ($1.kind.slot ?? .outer) }
        }
        dressTwin()
    }

    /// For an item that is thrown out of the wardrobe.
    func takeOff(_ item: ScannedItem) {
        if worn.contains(where: { $0.id == item.id }) { toggle(item) }
    }

    /// The avatar keeps what it wore until the new clothes have fallen. A newer choice stops an older one.
    private func dressTwin() {
        dressing?.cancel()
        dressingNumber += 1
        guard let twin, let body = twin.body else { return }
        let (items, number) = (worn, dressingNumber)
        fitting = .working(0)
        dressing = Task {
            do {
                let outfit = try await FittingRoom.dress(items, on: body, skin: twin.drawnSkin) { share in
                    Task { @MainActor in self.report(share, for: number) }
                }
                try await twin.wear(outfit)
                guard number == dressingNumber else { return }
                fits = Dictionary(uniqueKeysWithValues: zip(items.map(\.id), outfit.layers.map(\.fit)))
                shown = items
                fitting = .idle
            } catch {
                guard number == dressingNumber, !(error is CancellationError) else { return }
                print("Dressing failed: \(error)")
                worn = shown
                fitting = .failed((error as? FittingError)?.message ?? "Bajunya belum bisa dipakein. Coba sekali lagi.")
            }
        }
    }

    private func report(_ share: Double, for number: Int) {
        guard number == dressingNumber, case .working(let last) = fitting, share > last else { return }
        fitting = .working(share)
    }

    private func show(_ new: TwinAvatar?) {
        twin?.root.removeFromParent()
        twin = new
        if let new { figure.addChild(new.root) }
        rig.root.isEnabled = new == nil
        plainLight.isEnabled = new == nil
        studio.isEnabled = new != nil
        dressTwin()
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
