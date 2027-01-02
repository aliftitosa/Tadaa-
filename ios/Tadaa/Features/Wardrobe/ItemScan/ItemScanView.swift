import SwiftUI

/// F9 – puts something of the user into the wardrobe. The camera opens at once and sees by itself what it is; clothes are
/// photographed from above, stiff things are scanned all around.
struct ItemScanView: View {

    let store: ItemStore

    @State private var stiff: ItemKind?
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        Group {
            if let stiff {
                ObjectScanView(kind: stiff, store: store) { dismiss() }
            } else {
                FlatScanView(store: store, scanAround: { stiff = $0 }, onFinish: { dismiss() })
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
