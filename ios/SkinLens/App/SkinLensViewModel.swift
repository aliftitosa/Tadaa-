import SwiftUI
import Combine
import UIKit

final class SkinLensViewModel: ObservableObject {

    enum Screen {
        case onboarding
        case camera
        case analyzing
        case result
        case recommendation
    }

    @Published var currentScreen: Screen = .onboarding
    @Published var profile = UserProfile()
    @Published var capturedImage: UIImage?
    @Published var result: SkinAnalysisResult?
    @Published var recommendation: SkinRecommendation?
    @Published var isGeneratingRecommendation = false
    @Published var errorMessage: String?

    /// Created on first use, off the main thread: loading the models takes a moment.
    private var analysisService: SkinAnalysisService?
    private let recommendationService = SkinRecommendationService()

    // MARK: - Navigation

    func start() {
        currentScreen = .camera
    }

    // MARK: - Analysis

    func analyze(image: UIImage) {
        capturedImage = image
        currentScreen = .analyzing
        errorMessage = nil
        recommendation = nil

        Task {
            do {
                let service = try await loadAnalysisService()
                let analysis = try await Task.detached(priority: .userInitiated) {
                    try service.analyze(image: image)
                }.value
                result = analysis
                currentScreen = .result
            } catch {
                errorMessage = error.localizedDescription
                currentScreen = .camera
            }
        }
    }

    private func loadAnalysisService() async throws -> SkinAnalysisService {
        if let analysisService { return analysisService }
        let service = try await Task.detached(priority: .userInitiated) {
            try SkinAnalysisService()
        }.value
        analysisService = service
        return service
    }

    // MARK: - Recommendation

    func generateRecommendation() {
        guard let analysis = result else { return }

        // Show the screen first, then fill it in.
        currentScreen = .recommendation
        isGeneratingRecommendation = true
        errorMessage = nil
        recommendation = nil

        Task {
            do {
                recommendation = try await recommendationService.generateRecommendation(
                    analysis: analysis,
                    profile: profile
                )
            } catch {
                errorMessage = error.localizedDescription
            }
            isGeneratingRecommendation = false
        }
    }

    // MARK: - Restart

    func restart() {
        profile = UserProfile()
        capturedImage = nil
        result = nil
        recommendation = nil
        errorMessage = nil
        isGeneratingRecommendation = false
        currentScreen = .onboarding
    }
}
