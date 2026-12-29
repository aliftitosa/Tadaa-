import SwiftUI

/// Beranda. Will be redesigned around inspiration (F10); for now it leads to the avatar and Lemari.
struct HomeView: View {

    @Environment(AppRouter.self) private var router
    @Environment(AvatarStore.self) private var avatar

    private struct Idea: Identifiable {
        let id: String
        let title: LocalizedStringKey
        let note: LocalizedStringKey
    }

    private let ideas: [Idea] = [
        Idea(id: "cafe", title: "Ngopi cantik", note: "Santai tapi niat"),
        Idea(id: "kondangan", title: "Kondangan", note: "Rapi, siap difoto"),
        Idea(id: "konser", title: "Nonton konser", note: "Nyaman buat loncat"),
        Idea(id: "interview", title: "Interview", note: "Rapi, nggak lebay")
    ]

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 16) {
                Text("Hai!")
                    .font(.tdBody(16))
                    .foregroundStyle(Color.tdTextMuted)
                    .frame(minHeight: 44, alignment: .center)

                Text("Mau pakai apa hari ini?")
                    .font(.tdDisplay(38))
                    .foregroundStyle(Color.tdText)
                    .accessibilityAddTraits(.isHeader)

                avatarCard

                HStack(alignment: .firstTextBaseline) {
                    Text("Lagi buntu? Ambil ide")
                        .font(.tdBody(18, weight: .bold))
                        .foregroundStyle(Color.tdText)
                    Spacer()
                    Text("geser")
                        .font(.tdBody(13))
                        .foregroundStyle(Color.tdTextMuted)
                        .accessibilityHidden(true)
                }
                .padding(.top, 8)

                ideaRail
            }
            .padding(.horizontal, 24)
            .padding(.top, 8)
            .padding(.bottom, 24)
        }
        .scrollIndicators(.hidden)
    }

    private var avatarCard: some View {
        Button {
            router.selectedTab = avatar.isScanned ? .wardrobe : .avatar
        } label: {
            HStack(alignment: .top, spacing: 12) {
                VStack(alignment: .leading, spacing: 8) {
                    Text(avatar.isScanned ? "Lemari" : "Bikin avatarmu")
                        .font(.tdDisplay(34))
                    Text(avatar.isScanned ? "Padu padan sebebasnya di avatarmu. Nggak ada yang salah di sini." : "Scan sekali, jadi kamu versi 3D yang bisa pakai baju apa aja.")
                        .font(.tdBody(15))
                        .multilineTextAlignment(.leading)
                        .fixedSize(horizontal: false, vertical: true)
                    Label(avatar.isScanned ? "Buka lemari" : "Mulai scan", systemImage: "arrow.right")
                        .labelStyle(TrailingIconLabelStyle())
                        .font(.tdBody(15, weight: .bold))
                        .foregroundStyle(Color.tdText)
                        .padding(.horizontal, 18)
                        .frame(minHeight: 44)
                        .background(Capsule().fill(Color.tdOnAccent))
                        .padding(.top, 8)
                }
                .frame(maxWidth: .infinity, alignment: .leading)

                TDPolaroid(angle: 4) {
                    TDPhotoPlaceholder(label: "Outfit terakhirmu")
                        .frame(width: 104, height: 136)
                }
            }
            .foregroundStyle(Color.tdOnAccent)
            .padding(20)
            .background(RoundedRectangle(cornerRadius: 32, style: .continuous).fill(Color.tdLilac))
        }
        .buttonStyle(.plain)
    }

    private var ideaRail: some View {
        ScrollView(.horizontal) {
            HStack(spacing: 12) {
                ForEach(ideas) { idea in
                    Button {
                        router.selectedTab = avatar.isScanned ? .wardrobe : .avatar
                    } label: {
                        VStack(alignment: .leading, spacing: 4) {
                            TDPhotoPlaceholder(label: "Foto outfit")
                                .frame(width: 140, height: 150)
                                .clipShape(RoundedRectangle(cornerRadius: 22, style: .continuous))
                                .padding(.bottom, 4)
                            Text(idea.title)
                                .font(.tdBody(15, weight: .bold))
                                .foregroundStyle(Color.tdText)
                            Text(idea.note)
                                .font(.tdBody(13))
                                .foregroundStyle(Color.tdTextMuted)
                        }
                        .frame(width: 140, alignment: .leading)
                    }
                    .buttonStyle(.plain)
                }
            }
            .padding(.horizontal, 24)
        }
        .scrollIndicators(.hidden)
        .padding(.horizontal, -24)
    }
}

/// Puts a label's icon after its title ("Buka kamera →").
private struct TrailingIconLabelStyle: LabelStyle {
    func makeBody(configuration: Configuration) -> some View {
        HStack(spacing: 8) {
            configuration.title
            configuration.icon
        }
    }
}

#Preview {
    HomeView()
        .environment(AppRouter())
        .environment(AvatarStore())
        .background(Color.tdBackground)
}
