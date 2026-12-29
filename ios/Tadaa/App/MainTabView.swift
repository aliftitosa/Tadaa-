import SwiftUI

struct MainTabView: View {

    @Environment(AppRouter.self) private var router

    var body: some View {
        @Bindable var router = router

        Group {
            switch router.selectedTab {
            case .home: HomeView()
            case .avatar: AvatarView()
            case .skin: SkinCheckFlowView()
            case .wardrobe: WardrobeView()
            case .me: ProfileView()
            }
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .background(Color.tdBackground.ignoresSafeArea())
        .safeAreaInset(edge: .bottom) {
            TDTabBar(selection: $router.selectedTab)
                .padding(.bottom, 4)
        }
    }
}

#Preview {
    MainTabView()
        .environment(AppRouter())
        .environment(AvatarStore())
}
