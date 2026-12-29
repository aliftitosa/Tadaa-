import SwiftUI

/// F2 – only for what a scan can get wrong. Not a character editor: body shape always comes from the scan.
struct AvatarCorrectionView: View {

    @Bindable var avatar: AvatarStore

    /// Only set once the user changes it.
    @State private var height: Double?

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 20) {
                Text("Kurang mirip di mana?")
                    .font(.tdDisplay(28))
                    .foregroundStyle(Color.tdText)

                Stepper(value: heightBinding, in: 120...220) {
                    Text("Tinggi \(heightBinding.wrappedValue.formatted(.number.precision(.fractionLength(0)))) cm")
                        .font(.tdBody(17, weight: .bold))
                        .foregroundStyle(Color.tdText)
                }

                TDChoiceRow(title: "Rambut") {
                    ForEach(Hairstyle.all) { style in
                        TDChoiceChip(title: style.title, isSelected: style.id == avatar.appearance.hairstyleID) {
                            avatar.appearance.hairstyleID = style.id
                        }
                    }
                    TDChoiceChip(title: "Plontos", isSelected: avatar.appearance.hairstyleID == nil) {
                        avatar.appearance.hairstyleID = nil
                    }
                }
                TDChoiceRow(title: "Warna rambut") {
                    ForEach(NamedAvatarColor.hairs) { option in
                        AvatarSwatch(option: option, isSelected: option.color == avatar.appearance.hair) {
                            avatar.appearance.hair = option.color
                        }
                    }
                }
                TDChoiceRow(title: "Warna kulit") {
                    ForEach(NamedAvatarColor.skins) { option in
                        AvatarSwatch(option: option, isSelected: option.color == avatar.appearance.skin) {
                            avatar.appearance.skin = option.color
                        }
                    }
                }
            }
            .padding(24)
        }
        .background(Color.tdBackground)
    }

    private var heightBinding: Binding<Double> {
        Binding {
            height ?? (avatar.sizes[.height] ?? 165).rounded()
        } set: { new in
            height = new
            avatar.correctHeight(to: new)
        }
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
