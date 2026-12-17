import SwiftUI

@main
struct TadaaApp: App {

    @State private var router = AppRouter()
    @AppStorage(AppStorageKey.hasCompletedOnboarding) private var hasCompletedOnboarding = false

    init() {
        TadaaFont.registerAll()
    }

    var body: some Scene {
        WindowGroup {
            Group {
                if hasCompletedOnboarding {
                    MainTabView()
                } else {
                    OnboardingView {
                        hasCompletedOnboarding = true
                    }
                }
            }
            .environment(router)
            .preferredColorScheme(.dark)
            .tint(Color.tdLilac)
        }
    }
}
