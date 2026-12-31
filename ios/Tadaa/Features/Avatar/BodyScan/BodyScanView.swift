import SwiftUI
import UIKit

/// F8 – measures the user from four photos, without typing anything and without help from somebody else.
struct BodyScanView: View {

    let onFinish: (BodyScanResult) -> Void

    @State private var model: BodyScanViewModel
    @Environment(\.dismiss) private var dismiss

    init(part: BodyScanViewModel.Part = .everything, onFinish: @escaping (BodyScanResult) -> Void) {
        self.onFinish = onFinish
        _model = State(initialValue: BodyScanViewModel(part: part))
    }

    var body: some View {
        ZStack(alignment: .bottom) {
            if let result = model.result, model.phase == .done {
                resultView(for: result)
            } else if model.part == .head, model.phase == .done, let face = model.face {
                HeadScanResultView(face: face, retry: model.restart) { dismiss() }
            } else {
                BodyCameraPreview(image: model.preview) {
                    ScanGuide(model: model)
                }
                .ignoresSafeArea()
                if case .counting(_, let second) = model.phase {
                    Text(second, format: .number)
                        .font(.tdDisplay(200))
                        .foregroundStyle(Color.tdLime)
                        .shadow(color: Color.tdShadow, radius: 12)
                        .frame(maxHeight: .infinity)
                        .accessibilityHidden(true)      // already read out loud
                }
                BodyScanPanel(model: model)
                    .padding(16)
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
        .task { await model.open() }
        .onAppear { UIApplication.shared.isIdleTimerDisabled = true }
        .onDisappear {
            UIApplication.shared.isIdleTimerDisabled = false
            model.close()
        }
    }

    private func resultView(for result: BodyScanResult) -> BodyScanResultView {
        var view = BodyScanResultView(result: result, correctHeight: model.correctHeight, retry: model.restart) {
            onFinish(result)
            dismiss()
        }
        #if DEBUG
        view.shots = model.shots
        #endif
        return view
    }
}

#Preview {
    BodyScanView(onFinish: { _ in })
}
