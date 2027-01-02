#if DEBUG
import SwiftUI
import TadaaCloth
import UniformTypeIdentifiers

/// Development only: brings the avatar from the notebooks onto this iPhone. Not in release builds.
struct TwinImportRow: View {

    let avatar: AvatarStore

    @State private var isPicking = false
    @State private var isWorking = false
    @State private var problem: String?

    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            HStack(spacing: 16) {
                Button(isWorking ? "Sebentar…" : "Ambil avatar dari Mac (dev)") { isPicking = true }
                    .disabled(isWorking)
                if avatar.hasTwin {
                    Button("Pakai yang lama (dev)") { avatar.removeTwin() }
                }
            }
            if let problem { Text(problem) }
        }
        .font(.tdBody(14, weight: .semiBold))
        .foregroundStyle(Color.tdAccent)
        .fileImporter(isPresented: $isPicking, allowedContentTypes: [.data]) { result in
            guard case .success(let file) = result else { return }
            Task { await use(file) }
        }
    }

    private func use(_ file: URL) async {
        isWorking = true
        defer { isWorking = false }
        do {
            try await avatar.useTwin(from: file)
            problem = nil
        } catch {
            print("Twin avatar failed: \(error)")
            problem = error is ArchiveError ? "Ini bukan file avatar. Pilih avatar.tadaa, ya." : "Filenya nggak kebuka: \(error.localizedDescription)"
        }
    }
}
#endif
