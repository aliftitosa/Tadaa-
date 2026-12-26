import SwiftUI

enum AppTab: CaseIterable, Hashable {
    case home, studio, skin, wardrobe, me

    var title: LocalizedStringKey {
        switch self {
        case .home: "Beranda"
        case .studio: "Studio"
        case .skin: "Kulit"
        case .wardrobe: "Lemari"
        case .me: "Aku"
        }
    }

    var systemImage: String {
        switch self {
        case .home: "house"
        case .studio: "camera"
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
        HStack(spacing: 4) {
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
                }
            }
            .foregroundStyle(isSelected ? Color.tdOnAccent : Color.tdTextMuted)
            .padding(.horizontal, isSelected ? 16 : 0)
            .frame(minWidth: 52, minHeight: 52)
            .frame(maxWidth: isSelected ? nil : .infinity)
            .background(Capsule().fill(isSelected ? Color.tdLilac : Color.clear))
            .contentShape(Capsule())
        }
        .buttonStyle(.plain)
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
