import SwiftUI

/// F8 – Lemari: your avatar, and later your own clothes on it.
struct WardrobeView: View {

    @State private var model = WardrobeViewModel()
    @State private var isScanning = false

    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            HStack {
                Text("Lemari")
                    .font(.tdDisplay(36))
                    .foregroundStyle(Color.tdText)
                Spacer()
                Button("Ulang", systemImage: "arrow.uturn.backward", action: model.resetShape)
                    .font(.tdBody(15, weight: .semiBold))
                    .foregroundStyle(Color.tdTextMuted)
                    .disabled(model.shape == BodyShape())
            }

            AvatarStage(model: model)
                .overlay(alignment: .topTrailing) {
                    Button("Foto badan", systemImage: "camera.viewfinder") { isScanning = true }
                        .font(.tdBody(15, weight: .bold))
                        .foregroundStyle(Color.tdOnAccent)
                        .padding(.horizontal, 16)
                        .padding(.vertical, 12)
                        .background(Capsule().fill(Color.tdLilac))
                        .padding(12)
                        .disabled(model.avatarState != .ready)
                }

            Picker("Cara mengatur avatar", selection: $model.controls) {
                Text("Baju").tag(WardrobeViewModel.Controls.outfit)
                Text("Muka").tag(WardrobeViewModel.Controls.appearance)
                Text("Bentuk").tag(WardrobeViewModel.Controls.shape)
                Text("Ukuran").tag(WardrobeViewModel.Controls.measurements)
            }
            .pickerStyle(.segmented)

            switch model.controls {
            case .outfit: OutfitControls(model: model)
            case .appearance: AppearanceControls(model: model)
            case .shape: BodyShapeControls(model: model)
            case .measurements: BodyMeasureControls(model: model)
            }
        }
        .padding(.horizontal, 16)
        .padding(.vertical, 8)
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .background(Color.tdBackground)
        .task { await model.loadAvatar() }
        .fullScreenCover(isPresented: $isScanning) {
            BodyScanView(onFinish: model.use)
        }
    }
}

#Preview {
    WardrobeView()
}
