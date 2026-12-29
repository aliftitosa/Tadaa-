import SwiftUI

enum AppTab: CaseIterable, Hashable {
    case home, avatar, skin, wardrobe, me

    var title: LocalizedStringKey {
        switch self {
        case .home: "Beranda"
        case .avatar: "Avatar"
        case .skin: "Kulit"
        case .wardrobe: "Lemari"
        case .me: "Aku"
        }
    }

    var systemImage: String {
        switch self {
        case .home: "house"
        case .avatar: "figure.stand"
        case .skin: "drop"
        case .wardrobe: "tshirt"
        case .me: "person"
        }
    }
}

/// Floating tab bar: the selected tab grows into a lilac pill with its label,
/// the others stay icon-only (each keeps its label for VoiceOver).
struct TDTabBar: View {
    @Binding var selection: AppTab
    @Environment(\.accessibilityReduceMotion) private var reduceMotion

    var body: some View {
        HStack(spacing: 2) {
            ForEach(AppTab.allCases, id: \.self) { tab in
                tabButton(tab)
            }
        }
        .padding(8)
        .background(
            Capsule()
                .fill(Color.tdSurface)
                .overlay(Capsule().stroke(Color.tdHairline, lineWidth: 1))
        )
        .padding(.horizontal, 16)
        .animation(reduceMotion ? nil : .snappy(duration: 0.25), value: selection)
    }

    private func tabButton(_ tab: AppTab) -> some View {
        let isSelected = tab == selection
        return Button {
            selection = tab
        } label: {
            HStack(spacing: 6) {
                Image(systemName: tab.systemImage)
                    .font(.system(size: 18, weight: .semibold))
                if isSelected {
                    Text(tab.title)
                        .font(.tdBody(14, weight: .bold))
                        .lineLimit(1)
                        .fixedSize()                 // never squeezed into "…" or nothing
                        .transition(.opacity.combined(with: .scale(scale: 0.8, anchor: .leading)))
                }
            }
            .foregroundStyle(isSelected ? Color.tdOnAccent : Color.tdTextMuted)
            .padding(.horizontal, isSelected ? 16 : 0)
            .frame(minWidth: 44, minHeight: 52)
            .frame(maxWidth: isSelected ? nil : .infinity)
            .background(Capsule().fill(isSelected ? Color.tdLilac : Color.clear))
            .contentShape(Capsule())
        }
        .buttonStyle(.plain)
        // The selected pill is sized first; icon-only tabs share what is left.
        .layoutPriority(isSelected ? 1 : 0)
        .accessibilityLabel(Text(tab.title))
        .accessibilityAddTraits(isSelected ? .isSelected : [])
    }
}

#Preview {
    @Previewable @State var tab = AppTab.home
    TDTabBar(selection: $tab)
        .padding(.vertical, 40)
        .background(Color.tdBackground)
}
