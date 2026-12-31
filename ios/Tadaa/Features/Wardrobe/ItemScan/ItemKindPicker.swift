import SwiftUI

/// F9 – what is being scanned. One tap, no typing: it decides how the item is photographed and which fabric it gets.
struct ItemKindPicker: View {

    let choose: (ItemKind) -> Void

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 24) {
                Text("Mau masukin apa?")
                    .font(.tdDisplay(36))
                    .foregroundStyle(Color.tdText)
                    .accessibilityAddTraits(.isHeader)
                    .padding(.trailing, 56)         // room for the close button
                ItemKindGrid(title: "Difoto dari atas", kinds: ItemKind.allCases.filter(\.isFabric), choose: choose)
                ItemKindGrid(title: "Discan muter", kinds: ItemKind.allCases.filter { !$0.isFabric }, choose: choose)
            }
            .padding(16)
            .padding(.top, 8)
        }
    }
}

private struct ItemKindGrid: View {
    let title: LocalizedStringKey
    let kinds: [ItemKind]
    let choose: (ItemKind) -> Void

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            Text(title)
                .font(.tdBody(15, weight: .semiBold))
                .foregroundStyle(Color.tdTextMuted)
            LazyVGrid(columns: [GridItem(.adaptive(minimum: 140), spacing: 12)], spacing: 12) {
                ForEach(kinds) { kind in
                    Button(kind.title) { choose(kind) }
                        .font(.tdBody(17, weight: .bold))
                        .foregroundStyle(Color.tdText)
                        .frame(maxWidth: .infinity, minHeight: 72)
                        .background(Color.tdSurface, in: .rect(cornerRadius: 20))
                        .buttonStyle(.plain)
                }
            }
        }
    }
}

#Preview {
    ItemKindPicker(choose: { _ in })
        .background(Color.tdBackground)
}
