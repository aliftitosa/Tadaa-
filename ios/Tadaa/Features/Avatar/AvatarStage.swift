import RealityKit
import SwiftUI

/// The 3D avatar on a card. Drag sideways to turn it, pinch to come closer; then drag up and down to look from head to toe.
struct AvatarStage: View {

    let avatar: AvatarStore

    @State private var camera = PerspectiveCamera()
    @State private var view = StageView()
    @State private var viewAtDragStart: StageView?
    @State private var zoomAtPinchStart: Double?

    var body: some View {
        RealityView { content in
            content.camera = .virtual          // no AR, no camera permission
            camera.camera.fieldOfViewInDegrees = 30
            content.add(camera)
            content.add(avatar.scene)
            show()
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .background(Color.tdSurfaceRaised)
        .overlay { AvatarStatus(state: avatar.state) }
        .clipShape(.rect(cornerRadius: 28))
        .contentShape(.rect)
        .gesture(turnGesture.simultaneously(with: zoomGesture))
        .onChange(of: view) { show() }
        .accessibilityElement(children: .ignore)
        .accessibilityLabel("Avatar 3D")
        .accessibilityValue(heightLabel)
        .accessibilityAction(named: "Putar avatar") { view.angle += .pi / 4 }
        .accessibilityAction(named: "Lihat muka") { view.zoom = StageView.closest }
        .accessibilityAction(named: "Lihat seluruh badan") { view.zoom = 1 }
    }

    private var heightLabel: String {
        avatar.sizes[.height].map { "± \($0.formatted(.number.precision(.fractionLength(0)))) cm" } ?? ""
    }

    private func show() {
        avatar.turn(to: Float(view.angle))
        camera.look(at: [0, view.target, 0], from: [0, view.target + 0.12 / Float(view.zoom), view.distance], relativeTo: nil)
    }

    private var turnGesture: some Gesture {
        DragGesture()
            .onChanged { drag in
                let start = viewAtDragStart ?? view
                viewAtDragStart = start
                view.angle = start.angle + drag.translation.width * 0.01
                view.raise(start, by: drag.translation.height)
            }
            .onEnded { _ in viewAtDragStart = nil }
    }

    private var zoomGesture: some Gesture {
        MagnifyGesture()
            .onChanged { pinch in
                let start = zoomAtPinchStart ?? view.zoom
                zoomAtPinchStart = start
                view.zoom = min(StageView.closest, max(1, start * Double(pinch.magnification)))
            }
            .onEnded { _ in zoomAtPinchStart = nil }
    }
}

/// From where one looks at the avatar.
private struct StageView: Equatable {
    static let closest = 6.0

    /// Radians.
    var angle = 0.0
    /// 1 shows the whole body.
    var zoom = 1.0
    /// What one looks at when close by, metres above the floor. Starts at the face.
    var height = 1.58

    var distance: Float { Float(4.1 / zoom) }

    /// Coming closer goes to `height` step by step, so the picture does not jump.
    var target: Float {
        let share = min(1, (zoom - 1) / 1.5)
        return Float(0.93 + (height - 0.93) * share)
    }

    /// `drag` in points: the avatar follows the finger.
    mutating func raise(_ start: StageView, by drag: Double) {
        guard zoom > 1.1 else { return }
        height = min(1.7, max(0.1, start.height + drag * 0.004 / zoom))
    }
}

private struct AvatarStatus: View {
    let state: AvatarStore.State

    var body: some View {
        switch state {
        case .loading:
            ProgressView()
                .tint(Color.tdAccent)
        case .failed:
            Text("Avatarnya belum bisa dibuka. Coba tutup lalu buka lagi app-nya, ya.")
                .font(.tdBody(16))
                .foregroundStyle(Color.tdTextMuted)
                .multilineTextAlignment(.center)
                .padding(24)
        case .ready:
            EmptyView()
        }
    }
}
