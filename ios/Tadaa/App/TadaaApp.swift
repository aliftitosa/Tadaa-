import SwiftUI

@main
struct TadaaApp: App {

    @State private var router = AppRouter()
    @AppStorage(AppStorageKey.hasCompletedOnboarding) private var hasCompletedOnboarding = false
    @AppStorage(AppStorageKey.appearance) private var appearance = AppearanceMode.system
    @State private var isShowingSplash = true

    init() {
        TadaaFont.registerAll()
    }

    var body: some Scene {
        WindowGroup {
            ZStack {
                Group {
                    if hasCompletedOnboarding {
                        MainTabView()
                    } else {
                        OnboardingView {
                            hasCompletedOnboarding = true
                        }
                    }
                }

                if isShowingSplash {
                    SplashView {
                        withAnimation(.easeOut(duration: 0.35)) { isShowingSplash = false }
                    }
                    .transition(.opacity.combined(with: .scale(scale: 1.12)))
                    .zIndex(1)
                }
            }
            .environment(router)
            .preferredColorScheme(appearance.colorScheme)
            .tint(Color.tdAccent)
        }
    }
}
