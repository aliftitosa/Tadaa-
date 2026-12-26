import SwiftUI

/// Aku – profile. Saved looks and face scans come later; for now: appearance and a way to replay onboarding.
struct ProfileView: View {

    @AppStorage(AppStorageKey.appearance) private var appearance = AppearanceMode.system
    @AppStorage(AppStorageKey.hasCompletedOnboarding) private var hasCompletedOnboarding = true

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 28) {
                Text("Aku")
                    .font(.tdDisplay(44))
                    .foregroundStyle(Color.tdText)

                VStack(alignment: .leading, spacing: 12) {
                    Text("Tampilan")
                        .font(.tdBody(17, weight: .bold))
                        .foregroundStyle(Color.tdText)
                    Picker("Tampilan", selection: $appearance) {
                        ForEach(AppearanceMode.allCases) { mode in
                            Text(mode.title).tag(mode)
                        }
                    }
                    .pickerStyle(.segmented)
                    Text("Logo di Home Screen ikut tema iPhone-mu.")
                        .font(.tdBody(13))
                        .foregroundStyle(Color.tdTextMuted)
                }
                .padding(20)
                .background(RoundedRectangle(cornerRadius: 24, style: .continuous).fill(Color.tdSurface))
                .overlay(RoundedRectangle(cornerRadius: 24, style: .continuous).stroke(Color.tdHairline, lineWidth: 1))

                VStack(alignment: .leading, spacing: 8) {
                    TDSticker(text: "segera", angle: -4)
                    Text("Look tersimpan, hasil scan wajah, dan pengaturan privasimu bakal ada di sini.")
                        .font(.tdBody(15))
                        .foregroundStyle(Color.tdTextMuted)
                }

                Button("Lihat pembuka lagi") { hasCompletedOnboarding = false }
                    .buttonStyle(.tdSecondary)
            }
            .padding(.horizontal, 24)
            .padding(.top, 32)
            .padding(.bottom, 120)
        }
        .scrollIndicators(.hidden)
        .background(Color.tdBackground)
    }
}

#Preview {
    ProfileView()
}
