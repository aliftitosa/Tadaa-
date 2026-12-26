import SwiftUI

/// Shade row and intensity slider under the preview.
struct StudioControls: View {

    @Bindable var model: StudioViewModel

    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            HStack {
                Text("Bibir")
                    .font(.tdDisplay(28, relativeTo: .title2))
                    .foregroundStyle(Color.tdText)
                Spacer()
                Button("Hapus", systemImage: "arrow.uturn.backward", action: model.clearShade)
                    .font(.tdBody(15, weight: .semiBold))
                    .foregroundStyle(Color.tdTextMuted)
                    .disabled(model.selectedShade == nil)
            }

            ScrollView(.horizontal) {
                HStack(spacing: 14) {
                    ForEach(LipShade.palette) { shade in
                        ShadeSwatch(shade: shade, isSelected: model.selectedShade == shade) {
                            model.selectedShade = shade
                        }
                    }
                }
                .padding(.vertical, 4)
            }
            .scrollIndicators(.hidden)

            Text(model.selectedShade?.name ?? "Pilih warna dulu")
                .font(.tdBody(15, weight: .semiBold))
                .foregroundStyle(Color.tdTextMuted)

            VStack(alignment: .leading, spacing: 6) {
                HStack {
                    Text("Ketebalan")
                    Spacer()
                    Text(model.intensityLabel)
                        .foregroundStyle(Color.tdAccent)
                }
                .font(.tdBody(15, weight: .semiBold))
                .foregroundStyle(Color.tdText)

                Slider(value: $model.intensity, in: 0.15...1)
                    .tint(Color.tdAccent)
                    .accessibilityValue(model.intensityLabel)
            }
            .disabled(model.selectedShade == nil)
        }
    }
}

private struct ShadeSwatch: View {
    let shade: LipShade
    let isSelected: Bool
    let action: () -> Void

    var body: some View {
        Button(action: action) {
            Circle()
                .fill(Color(hex: shade.hex))
                .frame(width: 48, height: 48)
                .padding(4)
                .overlay(Circle().stroke(isSelected ? Color.tdAccent : Color.tdHairline, lineWidth: isSelected ? 3 : 1))
        }
        .buttonStyle(.plain)
        .accessibilityLabel(shade.name)
        .accessibilityAddTraits(isSelected ? .isSelected : [])
    }
}
