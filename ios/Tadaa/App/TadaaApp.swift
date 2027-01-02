import SwiftUI

@main
struct TadaaApp: App {

    @State private var router = AppRouter()
    @State private var avatar = AvatarStore()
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
            .environment(avatar)
            .preferredColorScheme(appearance.colorScheme)
            .tint(Color.tdAccent)
            #if DEBUG
            .onOpenURL { file in Task { await openTwin(file) } }
            #endif
        }
    }

    #if DEBUG
    /// Development only: `avatar.tadaa` that arrives by AirDrop or from Files opens here at once, without the file picker.
    private func openTwin(_ file: URL) async {
        router.selectedTab = .avatar
        await avatar.load()                 // or the old avatar could still appear on top of the new one
        do {
            try await avatar.useTwin(from: file)
        } catch {
            print("Twin avatar failed: \(error)")
        }
    }
    #endif
}
