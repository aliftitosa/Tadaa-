import SwiftUI

/// The live, mirrored camera image with makeup, plus status messages on top of it.
struct StudioPreview: View {

    let model: StudioViewModel

    var body: some View {
        // The colour sets the 3:4 size; the camera image fills it as an overlay, so `scaledToFill`
        // can never push the layout wider than the frame.
        Color.tdSurface
            .aspectRatio(3 / 4, contentMode: .fit)
            .frame(maxWidth: .infinity)
            .overlay { StudioPreviewContent(model: model) }
            .clipShape(.rect(cornerRadius: 28))
            .overlay(alignment: .top) {
                if model.cameraState == .running {
                    StudioStatusBanner(model: model)
                        .padding(12)
                }
            }
    }
}

private struct StudioPreviewContent: View {
    let model: StudioViewModel

    var body: some View {
        switch model.cameraState {
        case .denied:
            StudioCameraDeniedView()
        case .failed:
            StudioMessage(text: "Kamera depan nggak bisa dibuka. Coba tutup app lain yang lagi pakai kamera.")
        case .idle, .running:
            if let frame = model.frame {
                Image(decorative: frame, scale: 1)
                    .resizable()
                    .scaledToFill()
            } else {
                ProgressView()
                    .tint(Color.tdAccent)
            }
        }
    }
}

/// Tells the user (and us, while models are missing) why no makeup shows.
private struct StudioStatusBanner: View {
    let model: StudioViewModel

    var body: some View {
        if let text {
            Text(text)
                .font(.tdBody(14, weight: .semiBold, relativeTo: .footnote))
                .foregroundStyle(Color.tdOnAccent)
                .padding(.horizontal, 14)
                .padding(.vertical, 8)
                .background(Capsule().fill(Color.tdLime))
        }
    }

    private var text: String? {
        if !model.faceFound { return "Hadapkan wajahmu ke kamera" }
        if !model.hasParsingModel { return "Mode demo: model face parsing belum ada" }
        return nil
    }
}

private struct StudioMessage: View {
    let text: String

    var body: some View {
        Text(text)
            .font(.tdBody(16))
            .foregroundStyle(Color.tdTextMuted)
            .multilineTextAlignment(.center)
            .padding(24)
    }
}

private struct StudioCameraDeniedView: View {
    @Environment(\.openURL) private var openURL

    var body: some View {
        VStack(spacing: 16) {
            StudioMessage(text: "Studio butuh kamera buat nyobain makeup di wajahmu. Semuanya diproses di iPhone ini, nggak dikirim ke mana-mana.")
            Button("Buka Pengaturan") {
                if let url = URL(string: UIApplication.openSettingsURLString) {
                    openURL(url)
                }
            }
            .buttonStyle(.tdPrimary)
            .padding(.horizontal, 24)
        }
    }
}
