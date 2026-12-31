import SwiftUI
import UIKit

/// F9 – shows what was cut out. The sizes and the print come from this outline, so the user checks it before it is kept.
struct FlatReviewView: View {

    let side: FlatPhoto
    let hasBack: Bool
    let problem: String?
    let retry: () -> Void
    let addBack: () -> Void
    let save: () async -> Void

    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            Text("Potongannya udah pas?")
                .font(.tdDisplay(30))
                .foregroundStyle(Color.tdText)
                .padding(.trailing, 56)
            Text(problem ?? "Semua pinggirannya harus kelihatan, tanpa lantai yang ikut.")
                .font(.tdBody(15))
                .foregroundStyle(Color.tdTextMuted)
            if let image = UIImage(data: side.picture) {
                Image(uiImage: image)
                    .resizable()
                    .scaledToFit()
                    .frame(maxWidth: .infinity, maxHeight: .infinity)
                    .accessibilityLabel("Barang yang barusan kamu foto")
            }
            Label(
                side.white == nil ? "Tanpa kertas putih, warnanya ikut warna lampu" : "Warnanya udah dikoreksi pakai kertas putih",
                systemImage: side.white == nil ? "lightbulb" : "checkmark.circle"
            )
            .font(.tdBody(14))
            .foregroundStyle(Color.tdTextMuted)
            Button("Masukin ke Lemari") { Task { await save() } }
                .buttonStyle(.tdPrimary)
            HStack {
                Button("Foto ulang", action: retry)
                    .buttonStyle(.tdSecondary)
                if !hasBack {
                    Button("Tambah bagian belakang", action: addBack)
                        .buttonStyle(.tdSecondary)
                }
            }
        }
        .padding(16)
        .background(Color.tdBackground.ignoresSafeArea())
    }
}
