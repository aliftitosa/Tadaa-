import SwiftUI

/// F9 – puts something of the user into the wardrobe: pick what it is, then photograph or scan it.
struct ItemScanView: View {

    let store: ItemStore

    @State private var kind: ItemKind?
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        Group {
            if let kind {
                if kind.isFabric {
                    FlatScanView(kind: kind, store: store) { dismiss() }
                } else {
                    ObjectScanView(kind: kind, store: store) { dismiss() }
                }
            } else {
                ItemKindPicker(choose: { kind = $0 })
            }
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .background(Color.tdBackground.ignoresSafeArea())
        .overlay(alignment: .topTrailing) {
            Button("Tutup", systemImage: "xmark") { dismiss() }
                .labelStyle(.iconOnly)
                .font(.tdBody(17, weight: .bold))
                .foregroundStyle(Color.tdText)
                .padding(14)
                .background(Circle().fill(Color.tdSurface))
                .padding(16)
        }
    }
}

#Preview {
    ItemScanView(store: ItemStore())
}
