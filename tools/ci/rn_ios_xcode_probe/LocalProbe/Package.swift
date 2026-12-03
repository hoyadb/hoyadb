// swift-tools-version: 6.0
import PackageDescription

let package = Package(
    name: "LocalProbe",
    platforms: [.iOS(.v15)],
    products: [.library(name: "ProbeValue", targets: ["ProbeValue"])],
    dependencies: [],
    targets: [.target(name: "ProbeValue")]
)
