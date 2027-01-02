import SwiftUI

/// F2 – your avatar. It is made by scanning; there is nothing to set up by hand.
struct AvatarView: View {

    @Environment(AvatarStore.self) private var avatar

    @State private var scan: BodyScanViewModel.Part?
    @State private var isChoosing = false
    @State private var isCorrecting = false

    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            Text("Avatar")
                .font(.tdDisplay(36))
                .foregroundStyle(Color.tdText)
                .accessibilityAddTraits(.isHeader)

            if avatar.isScanned {
                AvatarStage(avatar: avatar)
                HStack(spacing: 12) {
                    if !avatar.hasTwin {
                        Button("Kurang mirip?") { isCorrecting = true }
                            .buttonStyle(.tdSecondary)
                    }
                    Button("Scan ulang", systemImage: "camera.viewfinder") { isChoosing = true }
                        .buttonStyle(.tdPrimary)
                        .confirmationDialog("Mau scan apa?", isPresented: $isChoosing, titleVisibility: .visible) {
                            Button("Muka aja") { scan = .head }
                            Button("Muka dan badan") { scan = .everything }
                        }
                }
                .disabled(avatar.state != .ready)
            } else {
                AvatarIntro(isReady: avatar.state == .ready) { scan = .everything }
            }
            #if DEBUG
            TwinImportRow(avatar: avatar)
            #endif
        }
        .padding(.horizontal, 16)
        .padding(.vertical, 8)
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .background(Color.tdBackground)
        .task { await avatar.load() }
        .fullScreenCover(item: $scan) { part in
            BodyScanView(part: part, onFinish: avatar.use)
        }
        .sheet(isPresented: $isCorrecting) {
            AvatarCorrectionView(avatar: avatar)
                .presentationDetents([.medium])
                .presentationBackgroundInteraction(.enabled)
        }
    }
}

private struct AvatarIntro: View {
    let isReady: Bool
    let scan: () -> Void

    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            Spacer()
            Text("Scan sekali, jadi kamu versi 3D")
                .font(.tdDisplay(38))
                .foregroundStyle(Color.tdText)
            Text("Muka dulu, lalu badan. Ikuti garis titik-titik di layar dan suaranya, nggak perlu pencet apa-apa.")
                .font(.tdBody(17))
                .foregroundStyle(Color.tdTextMuted)
            Label("Fotomu cuma diproses di iPhone ini.", systemImage: "lock")
                .font(.tdBody(14))
                .foregroundStyle(Color.tdTextMuted)
            Spacer()
            Button("Mulai scan", systemImage: "camera.viewfinder", action: scan)
                .buttonStyle(.tdPrimary)
                .frame(maxWidth: .infinity)
                .disabled(!isReady)
        }
        .padding(.horizontal, 8)
    }
}

#Preview {
    AvatarView()
        .environment(AvatarStore())
}
