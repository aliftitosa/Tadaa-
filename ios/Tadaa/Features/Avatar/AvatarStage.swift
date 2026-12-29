import RealityKit
import SwiftUI

/// The 3D avatar on a card. Drag sideways to turn it.
struct AvatarStage: View {

    let avatar: AvatarStore

    @State private var angle = 0.0
    @State private var angleAtDragStart: Double?

    var body: some View {
        RealityView { content in
            content.camera = .virtual          // no AR, no camera permission

            let camera = PerspectiveCamera()
            camera.camera.fieldOfViewInDegrees = 30
            camera.look(at: [0, 0.93, 0], from: [0, 1.05, 4.1], relativeTo: nil)
            content.add(camera)

            let light = DirectionalLight()
            light.light.intensity = 1500
            light.look(at: [0, 1, 0], from: [-1.5, 2.5, 2.5], relativeTo: nil)
            content.add(light)

            avatar.rig.turn(to: 0)
            content.add(avatar.rig.root)
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .background(Color.tdSurfaceRaised)
        .overlay { AvatarStatus(state: avatar.state) }
        .clipShape(.rect(cornerRadius: 28))
        .contentShape(.rect)
        .gesture(turnGesture)
        .onChange(of: angle) { avatar.rig.turn(to: Float(angle)) }
        .accessibilityElement(children: .ignore)
        .accessibilityLabel("Avatar 3D")
        .accessibilityValue(heightLabel)
        .accessibilityAction(named: "Putar avatar") { angle += .pi / 4 }
    }

    private var heightLabel: String {
        avatar.sizes[.height].map { "± \($0.formatted(.number.precision(.fractionLength(0)))) cm" } ?? ""
    }

    private var turnGesture: some Gesture {
        DragGesture()
            .onChanged { drag in
                let start = angleAtDragStart ?? angle
                angleAtDragStart = start
                angle = start + drag.translation.width * 0.01
            }
            .onEnded { _ in angleAtDragStart = nil }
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
