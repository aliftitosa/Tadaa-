import SwiftUI
import UIKit

/// F8 – measures the user from four photos, without typing anything.
struct BodyScanView: View {

    let onFinish: (BodyMeasurements) -> Void

    @State private var model = BodyScanViewModel()
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        ZStack(alignment: .bottom) {
            if let result = model.result, model.phase == .done {
                BodyScanResultView(result: result, retry: model.startOver) {
                    onFinish(result.measurements)
                    dismiss()
                }
            } else {
                BodyCameraPreview(model: model)
                    .ignoresSafeArea()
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
        .task { await model.prepare() }
        .onAppear { UIApplication.shared.isIdleTimerDisabled = true }
        .onDisappear {
            UIApplication.shared.isIdleTimerDisabled = false
            model.stop()
        }
    }
}

/// What to do now, on top of the camera image.
private struct BodyScanPanel: View {
    let model: BodyScanViewModel

    @Environment(\.openURL) private var openURL

    var body: some View {
        VStack(spacing: 12) {
            if case .counting(_, let second) = model.phase {
                Text(second, format: .number)
                    .font(.tdDisplay(96))
                    .foregroundStyle(Color.tdAccent)
                    .contentTransition(.numericText())
            }
            Text(title)
                .font(.tdDisplay(26, relativeTo: .title2))
                .foregroundStyle(Color.tdText)
            Text(detail)
                .font(.tdBody(16))
                .foregroundStyle(Color.tdTextMuted)

            switch model.phase {
            case .ready:
                Button("Mulai", action: model.start)
                    .buttonStyle(.tdPrimary)
            case .failed:
                Button("Coba lagi", action: model.start)
                    .buttonStyle(.tdPrimary)
            case .cameraFailed:
                Button("Buka ulang kamera", action: model.restartCamera)
                    .buttonStyle(.tdPrimary)
            case .denied:
                Button("Buka Pengaturan") {
                    if let url = URL(string: UIApplication.openSettingsURLString) { openURL(url) }
                }
                .buttonStyle(.tdPrimary)
            default:
                EmptyView()
            }
        }
        .multilineTextAlignment(.center)
        .frame(maxWidth: .infinity)
        .padding(20)
        .background(Color.tdSurface, in: .rect(cornerRadius: 28))
    }

    private var title: String {
        switch model.phase {
        case .starting: "Sebentar, ya"
        case .denied: "Butuh izin kamera"
        case .unsupported: "Belum didukung"
        case .cameraFailed: "Kameranya nggak kebuka"
        case .findingFloor: "Cari lantai dulu"
        case .ready: "Siap difoto"
        case .posing(let pose), .counting(let pose, _): pose.title
        case .processing: "Lagi dihitung"
        case .done: "Selesai"
        case .failed: "Belum berhasil"
        }
    }

    private var detail: String {
        switch model.phase {
        case .starting: "Kameranya lagi disiapkan."
        case .denied: "Fotonya cuma diproses di iPhone ini dan nggak disimpan."
        case .unsupported: "iPhone ini belum bisa mengukur tinggi badan lewat kamera."
        case .cameraFailed: "Mungkin masih dipakai app lain. Tutup dulu app itu, lalu coba lagi."
        case .findingFloor: "Arahkan kamera belakang ke lantai, lalu gerakkan HP pelan-pelan."
        case .ready: "Sandarkan HP tegak setinggi pinggang, kamera belakang menghadap kamu. Tekan Mulai, lalu mundur sekitar 3 langkah. Pakai baju yang pas di badan, dan ikuti suaranya."
        case .posing(let pose), .counting(let pose, _): pose.instruction
        case .processing: "Tahan sebentar."
        case .done: ""
        case .failed(let message): message
        }
    }
}

#Preview {
    BodyScanView { _ in }
}
