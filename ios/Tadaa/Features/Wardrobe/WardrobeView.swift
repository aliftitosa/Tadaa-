import SwiftUI

/// F8, F9 – Lemari: dress the avatar that came out of the scan, and collect the user's own clothes.
struct WardrobeView: View {

    @Environment(AvatarStore.self) private var avatar
    @Environment(AppRouter.self) private var router
    @State private var items = ItemStore()
    @State private var isScanning = false

    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            Text("Lemari")
                .font(.tdDisplay(36))
                .foregroundStyle(Color.tdText)
                .accessibilityAddTraits(.isHeader)

            if avatar.isScanned {
                AvatarStage(avatar: avatar)
                    .overlay(alignment: .top) { FittingStatus(fitting: avatar.fitting) }
                ScannedItemsRow(store: items, avatar: avatar) { isScanning = true }
                if avatar.hasTwin {
                    FitNotes(avatar: avatar)
                } else {
                    OutfitControls(avatar: avatar)
                }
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
        .task { await items.load() }
        .fullScreenCover(isPresented: $isScanning) { ItemScanView(store: items) }
    }
}

#Preview {
    WardrobeView()
        .environment(AvatarStore())
        .environment(AppRouter())
}
