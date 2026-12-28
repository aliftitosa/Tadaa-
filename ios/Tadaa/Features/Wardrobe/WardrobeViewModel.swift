import Foundation
import Observation

/// F8 – Lemari state: the avatar, its body sliders and its measurements.
@Observable
final class WardrobeViewModel {

    enum AvatarState {
        case loading, ready, failed
    }

    enum Controls: CaseIterable {
        case shape, measurements
    }

    private(set) var avatarState: AvatarState = .loading

    /// Applied to the avatar right away and remembered on this iPhone only.
    var shape: BodyShape {
        didSet {
            guard shape != oldValue else { return }
            rig.apply(shape)
            measureAvatar()
            save()
        }
    }

    var controls: Controls = .shape {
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
        shape = Self.savedShape() ?? BodyShape()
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
            measureAvatar()
            targets = sizes
            avatarState = .ready
        } catch {
            print("Avatar failed to load: \(error)")
            avatarState = .failed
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

    private func save() {
        guard let data = try? JSONEncoder().encode(shape) else { return }
        UserDefaults.standard.set(data, forKey: AppStorageKey.bodyShape)
    }

    private static func savedShape() -> BodyShape? {
        guard let data = UserDefaults.standard.data(forKey: AppStorageKey.bodyShape) else { return nil }
        return try? JSONDecoder().decode(BodyShape.self, from: data)
    }
}
