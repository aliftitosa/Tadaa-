import SwiftUI

/// Skin check (F7), shown in the Kulit tab. Reuses the SkinLens v1 screens until the
/// Tadaa redesign of this flow (stage 5 in the PRD).
struct SkinCheckFlowView: View {

    @StateObject private var viewModel = SkinCheckViewModel()

    var body: some View {
        Group {
            switch viewModel.currentScreen {
            case .camera: FaceCaptureView()
            case .analyzing: AnalysisView()
            case .result: ResultView()
            case .recommendation: RecommendationView()
            }
        }
        .environmentObject(viewModel)
    }
}

#Preview {
    SkinCheckFlowView()
        .preferredColorScheme(.dark)
}
