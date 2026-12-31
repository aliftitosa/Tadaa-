import RealityKit
import SwiftUI

/// F9 – scans shoes and accessories from all around.
struct ObjectScanView: View {

    let kind: ItemKind
    let store: ItemStore
    let onFinish: () -> Void

    var body: some View {
        #if targetEnvironment(simulator)
        ObjectScanUnavailableView()
        #else
        if ObjectScanner.isSupported {
            ObjectCaptureStage(kind: kind, store: store, onFinish: onFinish)
        } else {
            ObjectScanUnavailableView()
        }
        #endif
    }
}

private struct ObjectScanUnavailableView: View {
    var body: some View {
        ContentUnavailableView(
            "iPhone ini belum bisa",
            systemImage: "cube.transparent",
            description: Text("Scan muter butuh iPhone Pro yang punya LiDAR. Baju dan celana tetap bisa difoto.")
        )
        .foregroundStyle(Color.tdText)
    }
}

#if !targetEnvironment(simulator)
private struct ObjectCaptureStage: View {

    let kind: ItemKind
    let store: ItemStore
    let onFinish: () -> Void

    @State private var scanner = ObjectScanner()
    @State private var problem: String?

    var body: some View {
        ZStack(alignment: .bottom) {
            if let session = scanner.session {
                ObjectCaptureView(session: session)
                    .ignoresSafeArea()
                ObjectCaptureControls(session: session, advice: kind.advice)
                    .padding(16)
            } else {
                ObjectBuildView(phase: scanner.phase, problem: problem)
            }
        }
        .task { await scanner.run() }
        .onChange(of: scanner.phase) { _, phase in
            if case .done(let model) = phase { Task { await save(model) } }
        }
        .onDisappear { scanner.close() }
    }

    private func save(_ model: URL) async {
        do {
            try await store.add(model: model, as: kind)
            onFinish()
        } catch {
            print("Model could not be saved: \(error)")
            problem = "Nggak kesimpen. Cek sisa penyimpanan iPhone-mu."
        }
    }
}

private struct ObjectCaptureControls: View {
    let session: ObjectCaptureSession
    let advice: String

    var body: some View {
        VStack(spacing: 12) {
            switch session.state {
            case .ready:
                Text(advice)
                    .font(.tdBody(15))
                    .foregroundStyle(Color.tdText)
                    .padding(14)
                    .background(Color.tdSurface, in: .rect(cornerRadius: 20))
                Button("Lanjut") { _ = session.startDetecting() }
                    .buttonStyle(.tdPrimary)
            case .detecting:
                Button("Mulai scan") { session.startCapturing() }
                    .buttonStyle(.tdPrimary)
            case .capturing:
                if session.userCompletedScanPass {
                    Button("Udah cukup") { session.finish() }
                        .buttonStyle(.tdPrimary)
                    Button("Tambah satu putaran, HP-nya lebih rendah") { session.beginNewScanPass() }
                        .buttonStyle(.tdSecondary)
                }
            default:
                EmptyView()
            }
        }
    }
}

private struct ObjectBuildView: View {
    let phase: ObjectScanner.Phase
    let problem: String?

    var body: some View {
        VStack(spacing: 16) {
            switch phase {
            case .failed(let message):
                Text(message)
                    .font(.tdDisplay(26, relativeTo: .title))
            case .building(let share):
                Text("Lagi dibikin 3D-nya…")
                    .font(.tdDisplay(26, relativeTo: .title))
                ProgressView(value: share)
                Text("Biarin layarnya nyala, ya.")
                    .font(.tdBody(15))
                    .foregroundStyle(Color.tdTextMuted)
            case .capturing, .done:
                Text(problem ?? "Sebentar…")
                    .font(.tdDisplay(26, relativeTo: .title))
            }
        }
        .foregroundStyle(Color.tdText)
        .multilineTextAlignment(.center)
        .padding(32)
        .frame(maxWidth: .infinity, maxHeight: .infinity)
    }
}
#endif
