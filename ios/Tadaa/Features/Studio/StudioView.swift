import SwiftUI

/// F3 – Studio. Live makeup arrives in stage 2–3 of the PRD timeline.
struct StudioView: View {

    @Environment(AppRouter.self) private var router

    var body: some View {
        TDComingSoonView(
            title: "Studio",
            message: "Makeup live di wajahmu lagi disiapin. Sambil nunggu, cek kondisi kulitmu dulu yuk.",
            actionTitle: "Cek kulitku",
            action: { router.selectedTab = .skin }
        )
    }
}
