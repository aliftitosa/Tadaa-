import SwiftUI

/// F8 – picks a top and a bottom from the default wardrobe.
struct OutfitControls: View {

    @Bindable var model: WardrobeViewModel

    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            ChoiceRow(title: "Atasan") {
                ForEach(Garment.tops) { garment in
                    ChoiceChip(title: garment.title, isSelected: garment.id == model.outfit.topID) {
                        model.outfit.topID = garment.id
                    }
                }
            }
            ChoiceRow(title: "Bawahan") {
                ForEach(Garment.bottoms) { garment in
                    ChoiceChip(title: garment.title, isSelected: garment.id == model.outfit.bottomID) {
                        model.outfit.bottomID = garment.id
                    }
                }
            }
        }
        .disabled(model.avatarState != .ready)
    }
}
