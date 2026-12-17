import SwiftUI

/// Aku – profile. Full screen comes later; for now it can replay onboarding for testing.
struct ProfileView: View {

    @AppStorage(AppStorageKey.hasCompletedOnboarding) private var hasCompletedOnboarding = true

    var body: some View {
        TDComingSoonView(
            title: "Aku",
            message: "Look tersimpan, hasil scan wajah, dan pengaturan privasimu bakal ada di sini.",
            actionTitle: "Lihat pembuka lagi",
            action: { hasCompletedOnboarding = false }
        )
    }
}
