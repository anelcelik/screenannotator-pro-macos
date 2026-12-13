// swift-tools-version:5.9
// sap-helper — the Swift side of Screen Annotator Pro for macOS.
// Build:  swift build -c release   (macOS 14+, Xcode 15+)
import PackageDescription

let package = Package(
    name: "sap-helper",
    platforms: [.macOS(.v14)],
    targets: [
        .executableTarget(
            name: "sap-helper",
            path: "Sources/sap-helper",
            linkerSettings: [
                .linkedFramework("ScreenCaptureKit"),
                .linkedFramework("AVFoundation"),
                .linkedFramework("CoreMedia"),
                .linkedFramework("Vision"),
                .linkedFramework("IOKit"),
            ]
        ),
    ]
)
