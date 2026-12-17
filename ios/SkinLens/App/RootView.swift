import SwiftUI

struct RootView: View {

    @EnvironmentObject private var viewModel: SkinLensViewModel

    var body: some View {
        switch viewModel.currentScreen {
        case .onboarding: OnboardingView()
        case .camera: FaceCaptureView()
        case .analyzing: AnalysisView()
        case .result: ResultView()
        case .recommendation: RecommendationView()
        }
    }
}

#Preview {
    RootView()
        .environmentObject(SkinLensViewModel())
}
