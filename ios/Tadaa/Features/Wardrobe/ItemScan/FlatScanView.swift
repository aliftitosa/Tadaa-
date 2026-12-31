import SwiftUI

/// F9 – photographs a garment that lies on the floor.
struct FlatScanView: View {

    let store: ItemStore
    let onFinish: () -> Void

    @State private var model: FlatScanViewModel

    init(kind: ItemKind, store: ItemStore, onFinish: @escaping () -> Void) {
        self.store = store
        self.onFinish = onFinish
        _model = State(initialValue: FlatScanViewModel(kind: kind))
    }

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
                FlatReviewView(side: side, hasBack: model.sides.count > 1, problem: model.problem, retry: model.retry, addBack: model.addBack) {
                    if await model.save(to: store) { onFinish() }
                }
            } else {
                FlatScanPanel(model: model)
                    .padding(16)
            }
        }
        .task { await model.run() }
    }
}

private struct FlatScanPanel: View {
    let model: FlatScanViewModel

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            Text(model.instruction)
                .font(.tdDisplay(24, relativeTo: .title2))
                .foregroundStyle(Color.tdText)
            Text(model.kind.advice)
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
        .padding(20)
        .background(Color.tdSurface, in: .rect(cornerRadius: 28))
        .animation(.default, value: model.instruction)
    }
}
