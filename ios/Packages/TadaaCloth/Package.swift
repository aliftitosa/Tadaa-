// swift-tools-version: 6.0
import PackageDescription

// The cloth simulation of Tadaa! (F8, F9). A package of its own for one reason: these loops have to be optimised even in a
// debug build of the app, or getting dressed would take minutes.
let package = Package(
    name: "TadaaCloth",
    platforms: [.iOS(.v18), .macOS(.v15)],
    products: [.library(name: "TadaaCloth", targets: ["TadaaCloth"])],
    targets: [
        .target(name: "TadaaCloth", swiftSettings: [.unsafeFlags(["-O"])]),
        .testTarget(name: "TadaaClothTests", dependencies: ["TadaaCloth"]),
    ]
)
