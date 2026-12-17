import CoreML

/// Loads compiled Core ML models from the app bundle by name.
/// Loading by URL (instead of the Xcode-generated classes) keeps the project building
/// even when an optional model is not checked in.
nonisolated enum ModelLoader {
    static func load(_ name: String) throws -> MLModel {
        guard let url = Bundle.main.url(forResource: name, withExtension: "mlmodelc") else {
            throw SkinAnalysisError.modelMissing(name)
        }
        let configuration = MLModelConfiguration()
        configuration.computeUnits = .all
        return try MLModel(contentsOf: url, configuration: configuration)
    }
}
