import Foundation
import Observation

/// F8 – Lemari state: the avatar, its body sliders and its measurements.
@Observable
final class WardrobeViewModel {

    enum AvatarState {
        case loading, ready, failed
    }

    enum Controls: CaseIterable {
        case outfit, appearance, shape, measurements
    }

    private(set) var avatarState: AvatarState = .loading

    /// Applied to the avatar right away and remembered on this iPhone only.
    var shape: BodyShape {
        didSet {
            guard shape != oldValue else { return }
            rig.apply(shape)
            measureAvatar()
            Self.save(shape, for: AppStorageKey.bodyShape)
        }
    }

    /// Remembered on this iPhone only, like the shape.
    var outfit: Outfit {
        didSet {
            guard outfit != oldValue else { return }
            Self.save(outfit, for: AppStorageKey.outfit)
            Task { await dress() }
        }
    }

    /// Hair and colours, remembered on this iPhone only.
    var appearance: Appearance {
        didSet {
            guard appearance != oldValue else { return }
            Self.save(appearance, for: AppStorageKey.avatarAppearance)
            rig.apply(appearance)
            if appearance.hairstyleID != oldValue.hairstyleID { Task { await dress() } }
        }
    }

    var controls: Controls = .outfit {
        didSet { targets = sizes }
    }

    let rig = AvatarRig()

    /// What the avatar measures now, in centimetres.
    private(set) var sizes: BodyMeasurements = [:]
    /// What the user is asking for while correcting a measurement.
    private var targets: BodyMeasurements = [:]

    private var fitter: AvatarFitter?
    /// From the latest scan, until the avatar has taken over its posture.
    private var newOutline: BodyOutline?
    private var isEditing = false
    private var isFitting = false
    private var needsAnotherFit = false
    private var resetCount = 0

    init() {
        shape = Self.saved(BodyShape.self, for: AppStorageKey.bodyShape) ?? BodyShape()
        outfit = Self.saved(Outfit.self, for: AppStorageKey.outfit) ?? Outfit()
        appearance = Self.saved(Appearance.self, for: AppStorageKey.avatarAppearance) ?? Appearance()
    }

    var heightLabel: String {
        label(for: .height).map { "± \($0)" } ?? ""
    }

    func loadAvatar() async {
        guard avatarState != .ready else { return }
        do {
            try await rig.load()
            let tape = try await Task.detached { try AvatarTape.load() }.value
            fitter = AvatarFitter(tape: tape)
            rig.apply(shape)
            rig.apply(appearance)
            measureAvatar()
            targets = sizes
            await dress()
            avatarState = .ready
        } catch {
            print("Avatar failed to load: \(error)")
            avatarState = .failed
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

    func resetShape() {
        resetCount += 1
        needsAnotherFit = false
        shape = BodyShape()
        targets = sizes
    }

    // MARK: Correcting measurements

    func size(of measure: BodyMeasure) -> Double {
        (isEditing || isFitting ? targets[measure] : sizes[measure]) ?? measure.range.lowerBound
    }

    func label(for measure: BodyMeasure) -> String? {
        guard sizes[measure] != nil else { return nil }
        return "\(size(of: measure).formatted(.number.precision(.fractionLength(0)))) cm"
    }

    func setSize(_ size: Double, of measure: BodyMeasure) {
        if measure == .height, let old = targets[.height], old > 0 {
            for part in BodyMeasure.followsHeight {
                targets[part]? *= size / old
            }
        }
        targets[measure] = size
        fitAvatar()
    }

    /// Rebuilds the avatar from a body scan, starting at the base body.
    func use(_ scan: BodyScanResult) {
        resetShape()
        targets.merge(scan.measurements) { _, new in new }
        newOutline = scan.outline
        if let skin = scan.colors?.skin { appearance.skin = skin }
        if let hair = scan.colors?.hair { appearance.hair = hair }
        fitAvatar()
    }

    func setEditing(_ editing: Bool) {
        if editing, !isFitting { targets = sizes }
        isEditing = editing
        if !editing, !isFitting { targets = sizes }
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
                let (target, outline, start, reset) = (targets, newOutline, shape, resetCount)
                newOutline = nil
                let fitted = await Task.detached(priority: .userInitiated) {
                    fitter.fit(target, outline: outline, from: start)
                }.value
                if reset == resetCount { shape = fitted }
            } while needsAnotherFit
            isFitting = false
            // Show what the avatar really became, also when the request was out of reach.
            if !isEditing { targets = sizes }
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
