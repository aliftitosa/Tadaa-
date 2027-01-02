import SwiftUI

/// F9 – photographs a garment that lies on the floor.
struct FlatScanView: View {

    let store: ItemStore
    /// For shoes, glasses and so on, which have to be scanned from all sides.
    let scanAround: (ItemKind) -> Void
    let onFinish: () -> Void

    @State private var model = FlatScanViewModel()

    var body: some View {
        ZStack(alignment: .bottom) {
            Color.tdInk
                .overlay {
                    if let image = model.preview {
                        Image(decorative: image, scale: 1)
                            .resizable()
                            .scaledToFit()
                    }
                }
                .ignoresSafeArea()
            if model.phase == .review, let side = model.sides.last {
                FlatReviewView(side: side, model: model) {
                    if await model.save(to: store) { onFinish() }
                }
            } else {
                FlatScanPanel(model: model, scanAround: scanAround)
                    .padding(16)
            }
        }
        .task { await model.run() }
    }
}

private struct FlatScanPanel: View {
    let model: FlatScanViewModel
    let scanAround: (ItemKind) -> Void

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            if let live = model.live {
                Label("Kelihatannya \(live.title.lowercased())", systemImage: "sparkles")
                    .font(.tdBody(15, weight: .bold))
                    .foregroundStyle(Color.tdAccent)
            }
            if let stiff = model.stiffKind {
                Text("Yang ini discan muter, biar jadi 3D.")
                    .font(.tdDisplay(24, relativeTo: .title2))
                    .foregroundStyle(Color.tdText)
                Text(stiff.advice)
                    .font(.tdBody(15))
                    .foregroundStyle(Color.tdTextMuted)
                Button("Scan muter") { scanAround(stiff) }
                    .buttonStyle(.tdPrimary)
            } else {
                Text(model.instruction)
                    .font(.tdDisplay(24, relativeTo: .title2))
                    .foregroundStyle(Color.tdText)
                Text(model.advice)
                    .font(.tdBody(15))
                    .foregroundStyle(Color.tdTextMuted)
                Text("Punya kertas HVS putih? Taruh di sampingnya, biar warnanya kebaca jujur.")
                    .font(.tdBody(15))
                    .foregroundStyle(Color.tdTextMuted)
                Button(model.phase == .working ? "Sebentar…" : "Foto") {
                    Task { await model.capture() }
                }
                .buttonStyle(.tdPrimary)
                .disabled(!model.canCapture)
                .opacity(model.canCapture ? 1 : 0.5)
            }
            if model.sides.isEmpty {
                // The model does not know glasses, watches and bags, and it can take a shoe for something else.
                Menu("Bukan baju atau celana?") {
                    ForEach(ItemKind.allCases.filter { !$0.isFabric }) { kind in
                        Button(kind.title) { scanAround(kind) }
                    }
                }
                .font(.tdBody(15, weight: .semiBold))
                .foregroundStyle(Color.tdAccent)
                .frame(maxWidth: .infinity, minHeight: 44)
            }
        }
        .padding(20)
        .background(Color.tdSurface, in: .rect(cornerRadius: 28))
        .animation(.default, value: model.instruction)
        .animation(.default, value: model.live)
    }
}
