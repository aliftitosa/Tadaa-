import SwiftUI
import UIKit

/// F9 – shows what was cut out and what it is. The sizes and the print come from this outline, so the user checks it before it
/// is kept.
struct FlatReviewView: View {

    let side: FlatPhoto
    @Bindable var model: FlatScanViewModel
    let save: () async -> Void

    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            Text("Potongannya udah pas?")
                .font(.tdDisplay(30))
                .foregroundStyle(Color.tdText)
                .padding(.trailing, 56)
            Text(model.problem ?? "Semua pinggirannya harus kelihatan, tanpa lantai yang ikut.")
                .font(.tdBody(15))
                .foregroundStyle(Color.tdTextMuted)
            if let image = UIImage(data: side.picture) {
                Image(uiImage: image)
                    .resizable()
                    .scaledToFit()
                    .frame(maxWidth: .infinity, maxHeight: .infinity)
                    .accessibilityLabel("Barang yang barusan kamu foto")
            }
            ItemKindPicker(kind: $model.kind, guess: model.guess)
            Label(
                side.white == nil ? "Tanpa kertas putih, warnanya ikut warna lampu" : "Warnanya udah dikoreksi pakai kertas putih",
                systemImage: side.white == nil ? "lightbulb" : "checkmark.circle"
            )
            .font(.tdBody(14))
            .foregroundStyle(Color.tdTextMuted)
            Button("Masukin ke Lemari") { Task { await save() } }
                .buttonStyle(.tdPrimary)
                .disabled(model.kind == nil)
                .opacity(model.kind == nil ? 0.5 : 1)
            HStack {
                Button("Foto ulang", action: model.retry)
                    .buttonStyle(.tdSecondary)
                if model.sides.count < 2 {
                    Button("Tambah bagian belakang", action: model.addBack)
                        .buttonStyle(.tdSecondary)
                }
            }
        }
        .padding(16)
        .background(Color.tdBackground.ignoresSafeArea())
    }
}
