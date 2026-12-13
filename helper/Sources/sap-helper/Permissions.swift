// What the user has allowed, and asking for it.
//
// All of these are attributed to the app, not to this helper: macOS checks the
// "responsible process", which for a helper the app started is the app.

import AVFoundation
import CoreGraphics
import Foundation
import IOKit.hid

enum Permissions {
    static func name(_ status: AVAuthorizationStatus) -> String {
        switch status {
        case .authorized: return "granted"
        case .denied: return "denied"
        case .restricted: return "restricted"
        case .notDetermined: return "undetermined"
        @unknown default: return "unknown"
        }
    }

    static func status() -> [String: Any] {
        return [
            // Screenshots, blur/pixelate, Snip & Read, recording.
            "screen": CGPreflightScreenCaptureAccess(),
            "mic": name(AVCaptureDevice.authorizationStatus(for: .audio)),
            "camera": name(AVCaptureDevice.authorizationStatus(for: .video)),
            // "Show pressed shortcuts" reads which keys are down.
            "input": IOHIDCheckAccess(kIOHIDRequestTypeListenEvent) == kIOHIDAccessTypeGranted,
        ]
    }

    static func request(_ kind: String) async -> [String: Any] {
        switch kind {
        case "screen":
            return ["granted": CGRequestScreenCaptureAccess()]
        case "mic":
            return ["granted": await AVCaptureDevice.requestAccess(for: .audio)]
        case "camera":
            return ["granted": await AVCaptureDevice.requestAccess(for: .video)]
        case "input":
            return ["granted": IOHIDRequestAccess(kIOHIDRequestTypeListenEvent)]
        default:
            return ["granted": false]
        }
    }
}

enum Devices {
    static var microphones: [AVCaptureDevice] {
        AVCaptureDevice.DiscoverySession(deviceTypes: [.microphone, .external],
                                         mediaType: .audio,
                                         position: .unspecified).devices
    }

    static func list() -> [String: Any] {
        let fallback = AVCaptureDevice.default(for: .audio)?.uniqueID
        return ["mics": microphones.map { device -> [String: Any] in
            ["id": device.uniqueID, "name": device.localizedName,
             "default": device.uniqueID == fallback]
        }]
    }

    /// The microphone asked for by id or by name, else the system default.
    static func microphone(id: String, name: String) -> AVCaptureDevice? {
        let all = microphones
        if !id.isEmpty, let device = all.first(where: { $0.uniqueID == id }) {
            return device
        }
        if !name.isEmpty, let device = all.first(where: { $0.localizedName == name }) {
            return device
        }
        return AVCaptureDevice.default(for: .audio) ?? all.first
    }
}
