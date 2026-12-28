import SwiftUI

/// F8 – picks a top and a bottom from the default wardrobe.
struct OutfitControls: View {

    @Bindable var model: WardrobeViewModel

    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            GarmentRow(title: "Atasan", garments: Garment.tops, selection: $model.outfit.topID)
            GarmentRow(title: "Bawahan", garments: Garment.bottoms, selection: $model.outfit.bottomID)
        }
        .disabled(model.avatarState != .ready)
    }
}

private struct GarmentRow: View {
    let title: LocalizedStringKey
    let garments: [Garment]
    @Binding var selection: String

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            Text(title)
                .font(.tdBody(15, weight: .semiBold))
                .foregroundStyle(Color.tdText)
            ScrollView(.horizontal) {
                HStack(spacing: 8) {
                    ForEach(garments) { garment in
                        GarmentChip(title: garment.title, isSelected: garment.id == selection) {
                            selection = garment.id
                        }
                    }
                }
            }
            .scrollIndicators(.hidden)
        }
    }
}

private struct GarmentChip: View {
    let title: String
    let isSelected: Bool
    let action: () -> Void

    var body: some View {
        Button(action: action) {
            Text(title)
                .font(.tdBody(15, weight: .semiBold))
                .foregroundStyle(isSelected ? Color.tdOnAccent : Color.tdText)
                .padding(.horizontal, 16)
                .frame(minHeight: 44)
                .background(Capsule().fill(isSelected ? Color.tdLilac : Color.tdSurface))
                .overlay(Capsule().stroke(Color.tdHairline, lineWidth: isSelected ? 0 : 1))
        }
        .buttonStyle(.plain)
        .accessibilityAddTraits(isSelected ? .isSelected : [])
    }
}
