import Foundation
import FoundationModels

@Generable
struct SkinRecommendation {

    @Guide(description: "A short summary of the user's current skin condition and main focus.")
    let summary: String

    @Guide(description: "The most important skincare action the user should prioritize.")
    let primaryAction: SkinAction

    @Guide(description: "Two additional practical skincare actions.")
    let additionalActions: [SkinAction]
}

@Generable
struct SkinAction {

    @Guide(description: "Short title of the skincare action.")
    let title: String

    @Guide(description: "A simple explanation of what the user should do.")
    let explanation: String
}
