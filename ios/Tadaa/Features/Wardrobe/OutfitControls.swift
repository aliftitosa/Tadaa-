import SwiftUI

/// F8 – picks a top and a bottom from the default wardrobe.
struct OutfitControls: View {

    @Bindable var avatar: AvatarStore

    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            TDChoiceRow(title: "Atasan") {
                ForEach(Garment.tops) { garment in
                    TDChoiceChip(title: garment.title, isSelected: garment.id == avatar.outfit.topID) {
                        avatar.outfit.topID = garment.id
                    }
                }
            }
            TDChoiceRow(title: "Bawahan") {
                ForEach(Garment.bottoms) { garment in
                    TDChoiceChip(title: garment.title, isSelected: garment.id == avatar.outfit.bottomID) {
                        avatar.outfit.bottomID = garment.id
                    }
                }
            }
        }
        .disabled(avatar.state != .ready)
    }
}
