import SwiftUI

/// F8 – hairstyle and colours. A scan fills in the colours; here they can be corrected.
struct AppearanceControls: View {

    @Bindable var model: WardrobeViewModel

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 16) {
                ChoiceRow(title: "Rambut") {
                    ForEach(Hairstyle.all) { style in
                        ChoiceChip(title: style.title, isSelected: style.id == model.appearance.hairstyleID) {
                            model.appearance.hairstyleID = style.id
                        }
                    }
                    ChoiceChip(title: "Plontos", isSelected: model.appearance.hairstyleID == nil) {
                        model.appearance.hairstyleID = nil
                    }
                }
                ChoiceRow(title: "Warna rambut") {
                    ForEach(NamedAvatarColor.hairs) { option in
                        AvatarSwatch(option: option, isSelected: option.color == model.appearance.hair) {
                            model.appearance.hair = option.color
                        }
                    }
                }
                ChoiceRow(title: "Warna kulit") {
                    ForEach(NamedAvatarColor.skins) { option in
                        AvatarSwatch(option: option, isSelected: option.color == model.appearance.skin) {
                            model.appearance.skin = option.color
                        }
                    }
                }
            }
        }
        .containerRelativeFrame(.vertical) { height, _ in height * 0.3 }
        .disabled(model.avatarState != .ready)
    }
}

private struct AvatarSwatch: View {
    let option: NamedAvatarColor
    let isSelected: Bool
    let action: () -> Void

    var body: some View {
        Button(action: action) {
            Circle()
                .fill(Color(red: option.color.red, green: option.color.green, blue: option.color.blue))
                .frame(width: 36, height: 36)
                .padding(4)
                .overlay(Circle().stroke(isSelected ? Color.tdAccent : Color.tdHairline, lineWidth: isSelected ? 3 : 1))
        }
        .buttonStyle(.plain)
        .accessibilityLabel(option.name)
        .accessibilityAddTraits(isSelected ? .isSelected : [])
    }
}
