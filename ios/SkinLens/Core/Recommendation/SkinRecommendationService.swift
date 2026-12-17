import Foundation
import FoundationModels

final class SkinRecommendationService {

    private let model = SystemLanguageModel.default

    func generateRecommendation(
        analysis: SkinAnalysisResult,
        profile: UserProfile
    ) async throws -> SkinRecommendation {

        switch model.availability {

        case .available:
            break

        case .unavailable(let reason):
            throw SkinRecommendationError.unavailable(reason)
        }

        let session = LanguageModelSession(
            instructions: RecommendationPolicy.instructions
        )

        let prompt = buildPrompt(
            analysis: analysis,
            profile: profile
        )

        let response = try await session.respond(
            to: prompt,
            generating: SkinRecommendation.self
        )

        return response.content
    }

    // MARK: - Prompt

    private func buildPrompt(
        analysis: SkinAnalysisResult,
        profile: UserProfile
    ) -> String {

        let age = (profile.age ?? analysis.age).map { String(Int($0)) } ?? "Unknown"
        let gender = profile.gender ?? analysis.gender ?? "Unknown"
        let skinType = profile.skinType ?? analysis.skinType ?? "Unknown"

        return """
        Generate a personalized skincare action plan.

        USER PROFILE
        Age: \(age)
        Gender: \(gender)
        Skin type: \(skinType)

        CURRENT SKIN ANALYSIS
        Acne count: \(analysis.acneCount)
        Acne severity: \(analysis.acneSeverity.rawValue)

        Based on this information, provide:
        1. One primary skincare action.
        2. Two additional practical skincare actions.

        Keep the recommendations concise, realistic, and conservative.
        Do not provide a medical diagnosis.
        """
    }
}

enum SkinRecommendationError: LocalizedError {

    case unavailable(
        SystemLanguageModel.Availability.UnavailableReason
    )

    var errorDescription: String? {

        switch self {

        case .unavailable(let reason):

            switch reason {

            case .appleIntelligenceNotEnabled:
                return "Apple Intelligence is not enabled."

            case .deviceNotEligible:
                return "This device does not support Apple Intelligence."

            case .modelNotReady:
                return "The Apple Intelligence model is not ready yet."

            @unknown default:
                return "Apple Intelligence is currently unavailable."
            }
        }
    }
}

