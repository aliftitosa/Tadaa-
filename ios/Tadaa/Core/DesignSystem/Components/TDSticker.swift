import SwiftUI

/// A tilted lime label, the "stuck on by hand" accent of the Tadaa look.
struct TDSticker: View {
    let text: LocalizedStringKey
    var angle: Double = -4

    var body: some View {
        Text(text)
            .font(.tdBody(14, weight: .bold))
            .foregroundStyle(Color.tdOnAccent)
            .padding(.horizontal, 14)
            .padding(.vertical, 8)
            .background(Capsule().fill(Color.tdLime))
            .fixedSize()
            .rotationEffect(.degrees(angle))
    }
}

#Preview {
    TDSticker(text: "ini kamu, bukan filter", angle: 8)
        .padding(40)
        .background(Color.tdBackground)
}
