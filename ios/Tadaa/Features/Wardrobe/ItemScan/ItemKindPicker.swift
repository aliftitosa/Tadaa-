import SwiftUI

/// F9 – what the app thinks a garment is, and the way to correct it. When the app is not sure, its best guesses come first.
struct ItemKindPicker: View {

    @Binding var kind: ItemKind?
    let guess: ItemGuess?

    private var likely: [ItemKind] { (guess?.kinds ?? []).filter(\.isFabric) }

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            if let kind {
                HStack(spacing: 12) {
                    Label(kind.title, systemImage: "sparkles")
                        .font(.tdBody(17, weight: .bold))
                        .foregroundStyle(Color.tdText)
                    Menu("Bukan ini?") { FabricOptions(kind: $kind) }
                        .font(.tdBody(15, weight: .semiBold))
                        .foregroundStyle(Color.tdAccent)
                        .frame(minHeight: 44)
                }
            } else {
                Text(question)
                    .font(.tdBody(15, weight: .semiBold))
                    .foregroundStyle(Color.tdText)
                HStack(spacing: 8) {
                    ForEach(likely) { option in
                        TDChoiceChip(title: option.title, isSelected: false) { kind = option }
                    }
                    Menu(likely.isEmpty ? "Pilih jenisnya" : "Lainnya") { FabricOptions(kind: $kind) }
                        .font(.tdBody(15, weight: .semiBold))
                        .foregroundStyle(Color.tdAccent)
                        .frame(minHeight: 44)
                }
            }
        }
    }

    private var question: String {
        guess?.isUnsupported == true
            ? "Kayaknya dress, rok, atau kaos dalam. Avatar belum bisa pakai yang itu. Atau ini sebenarnya:"
            : "Ini apa, ya? Aku kurang yakin."
    }
}

private struct FabricOptions: View {
    @Binding var kind: ItemKind?

    var body: some View {
        ForEach(ItemKind.allCases.filter(\.isFabric)) { option in
            Button(option.title) { kind = option }
        }
    }
}

#Preview {
    @Previewable @State var kind: ItemKind?
    ItemKindPicker(kind: $kind, guess: ItemGuess(["kaos": 0.45, "sweater": 0.4, "kemeja": 0.1]))
        .padding()
        .background(Color.tdBackground)
}
