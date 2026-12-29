import SwiftUI

/// F1 – Pembuka. The scan itself starts in the Avatar tab (F2).
struct OnboardingView: View {

    var onStart: () -> Void

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            hero
                .frame(maxWidth: .infinity, maxHeight: .infinity)

            VStack(alignment: .leading, spacing: 14) {
                Text("Tadaa!")
                    .font(.tdDisplay(92))
                    .foregroundStyle(Color.tdText)
                    .accessibilityAddTraits(.isHeader)

                Text("Scan badanmu sekali, jadi kamu versi 3D. Habis itu bebas padu padan bajumu sendiri, buat acara apa aja.")
                    .font(.tdBody(17))
                    .foregroundStyle(Color.tdText.opacity(0.85))
                    .fixedSize(horizontal: false, vertical: true)

                Button(action: onStart) {
                    HStack {
                        Text("Mulai")
                        Spacer()
                        Image(systemName: "arrow.right")
                            .font(.system(size: 18, weight: .bold))
                            .foregroundStyle(Color.tdLilac)
                            .frame(width: 44, height: 44)
                            .background(Circle().fill(Color.tdOnAccent))
                    }
                }
                .buttonStyle(.tdPrimary)
                .padding(.top, 6)

                Label("Fotomu cuma diproses di iPhone ini.", systemImage: "lock")
                    .font(.tdBody(13))
                    .foregroundStyle(Color.tdTextMuted)
            }
            .padding(.horizontal, 28)
            .padding(.bottom, 24)
        }
        .background(Color.tdBackground.ignoresSafeArea())
    }

    private var hero: some View {
        ZStack(alignment: .topLeading) {
            RoundedRectangle(cornerRadius: 28, style: .continuous)
                .fill(Color.tdLilac)
                .frame(width: 236, height: 300)
                .rotationEffect(.degrees(7))
                .offset(x: 74, y: 30)

            TDPolaroid(caption: "kamu, sabtu malam", angle: -4) {
                TDPhotoPlaceholder(label: "Kamu, versi 3D")
                    .frame(width: 234, height: 268)
            }

            TDSticker(text: "ini kamu, versi 3D", angle: 8)
                .offset(x: 150, y: -14)
        }
        .frame(width: 330, height: 360, alignment: .topLeading)
        .accessibilityHidden(true)
    }
}

#Preview {
    OnboardingView {}
}
