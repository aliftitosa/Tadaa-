import SwiftUI

/// F8 – Lemari: dress the avatar that came out of the scan.
struct WardrobeView: View {

    @Environment(AvatarStore.self) private var avatar
    @Environment(AppRouter.self) private var router

    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            Text("Lemari")
                .font(.tdDisplay(36))
                .foregroundStyle(Color.tdText)
                .accessibilityAddTraits(.isHeader)

            if avatar.isScanned {
                AvatarStage(avatar: avatar)
                OutfitControls(avatar: avatar)
            } else {
                VStack(spacing: 16) {
                    Text("Bikin avatarmu dulu, baru kita dandanin.")
                        .font(.tdDisplay(30))
                        .foregroundStyle(Color.tdText)
                        .multilineTextAlignment(.center)
                    Button("Ke Avatar") { router.selectedTab = .avatar }
                        .buttonStyle(.tdPrimary)
                }
                .frame(maxWidth: .infinity, maxHeight: .infinity)
            }
        }
        .padding(.horizontal, 16)
        .padding(.vertical, 8)
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .background(Color.tdBackground)
        .task { await avatar.load() }
    }
}

#Preview {
    WardrobeView()
        .environment(AvatarStore())
        .environment(AppRouter())
}
