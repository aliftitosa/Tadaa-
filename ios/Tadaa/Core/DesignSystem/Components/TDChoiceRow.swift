import SwiftUI

/// A pill in a row of options, such as clothes or hairstyles.
struct TDChoiceChip: View {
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

/// A titled row of options that scrolls sideways.
struct TDChoiceRow<Content: View>: View {
    let title: LocalizedStringKey
    @ViewBuilder let content: Content

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            Text(title)
                .font(.tdBody(15, weight: .semiBold))
                .foregroundStyle(Color.tdText)
            ScrollView(.horizontal) {
                HStack(spacing: 8) { content }
                    .padding(.vertical, 2)
            }
            .scrollIndicators(.hidden)
        }
    }
}
