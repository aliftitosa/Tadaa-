import SwiftUI

/// F8 – Lemari: your avatar, and later your own clothes on it.
struct WardrobeView: View {

    @State private var model = WardrobeViewModel()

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
            BodyShapeControls(model: model)
        }
        .padding(.horizontal, 16)
        .padding(.vertical, 8)
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .background(Color.tdBackground)
        .task { await model.loadAvatar() }
    }
}

#Preview {
    WardrobeView()
}
