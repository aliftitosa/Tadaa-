import SwiftUI

@main
struct SkinLensApp: App {
    
    @StateObject private var viewModel = SkinLensViewModel()
    
    var body: some Scene {
        WindowGroup {
            RootView()
                .environmentObject(viewModel)
        }
    }
}
