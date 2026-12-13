// sap-helper — the part of Screen Annotator Pro that only Swift can do well.
//
// The app itself is Python + Qt. Everything that needs a macOS framework with
// no sane Python binding lives here instead: ScreenCaptureKit (screenshots,
// recording with the Mac's own sound), Vision (text recognition) and
// AVFoundation (microphones). The app starts one helper and talks to it over
// stdin/stdout, one JSON object per line:
//
//   → {"id": 7, "cmd": "shot", "rect": [0, 0, 800, 600], "out": "/tmp/x.raw"}
//   ← {"id": 7, "ok": true, "width": 1600, "height": 1200, ...}
//   ← {"event": "rec_error", "error": "..."}            (no id: unprompted)
//
// One-shot mode for tests and CI:  sap-helper call '{"cmd": "hello"}'
//
// The helper is a child of the app, so macOS attributes its screen, microphone
// and camera access to the app (the "responsible process"): there is one
// Screen Annotator Pro entry in System Settings, not two. In the Mac App Store
// build it runs in the app's sandbox (com.apple.security.inherit).

import Foundation
import ScreenCaptureKit

let helperVersion = "1.0.0"

struct HelperError: LocalizedError {
    let message: String
    var permission: String? = nil
    init(_ message: String, permission: String? = nil) {
        self.message = message
        self.permission = permission
    }
    var errorDescription: String? { message }
}

let screenPermissionHelp =
    "Screen Annotator Pro isn't allowed to capture the screen yet. Turn it on in "
    + "System Settings → Privacy & Security → Screen & System Audio Recording, "
    + "then try again."

/// A friendly message (and the permission it is about, if any) for any error.
func describe(_ error: Error) -> (String, String?) {
    if let e = error as? HelperError {
        return (e.message, e.permission)
    }
    let ns = error as NSError
    if ns.domain == SCStreamErrorDomain {
        switch ns.code {
        case -3801:     // userDeclined: no Screen Recording permission
            return (screenPermissionHelp, "screen")
        case -3817:     // userStopped: stopped from the menu bar indicator
            return ("The recording was stopped from the menu bar.", nil)
        default:
            break
        }
    }
    return (error.localizedDescription, nil)
}

func errorPayload(_ error: Error) -> [String: Any] {
    let (message, permission) = describe(error)
    var out: [String: Any] = ["ok": false, "error": message]
    if let permission { out["permission"] = permission }
    return out
}

// ── Output: one JSON object per line, never interleaved ────────────────────

final class Output {
    static let shared = Output()
    private let queue = DispatchQueue(label: "sap.output")

    func send(_ object: [String: Any]) {
        queue.async {
            guard JSONSerialization.isValidJSONObject(object),
                  var data = try? JSONSerialization.data(withJSONObject: object) else {
                log("could not encode a reply")
                return
            }
            data.append(0x0A)
            FileHandle.standardOutput.write(data)
        }
    }

    func flush() { queue.sync {} }
}

func emit(_ name: String, _ payload: [String: Any] = [:]) {
    var object = payload
    object["event"] = name
    Output.shared.send(object)
}

func log(_ text: String) {
    FileHandle.standardError.write(Data((text + "\n").utf8))
}

// ── Arguments ──────────────────────────────────────────────────────────────

extension Dictionary where Key == String, Value == Any {
    func string(_ key: String) -> String { self[key] as? String ?? "" }
    func int(_ key: String) -> Int? { (self[key] as? NSNumber)?.intValue }
    func bool(_ key: String, _ fallback: Bool = false) -> Bool {
        (self[key] as? NSNumber)?.boolValue ?? fallback
    }
    func strings(_ key: String) -> [String] { self[key] as? [String] ?? [] }
    func rect(_ key: String) -> CGRect? {
        guard let v = self[key] as? [NSNumber], v.count == 4 else { return nil }
        return CGRect(x: v[0].doubleValue, y: v[1].doubleValue,
                      width: v[2].doubleValue, height: v[3].doubleValue)
    }
}

// ── Commands ───────────────────────────────────────────────────────────────

enum Dispatcher {
    static func handle(_ message: [String: Any], reply: @escaping ([String: Any]) -> Void) {
        let cmd = message.string("cmd")
        Task { @MainActor in
            do {
                var result = try await run(cmd, message)
                result["ok"] = true
                reply(result)
            } catch {
                reply(errorPayload(error))
            }
        }
    }

    @MainActor
    static func run(_ cmd: String, _ a: [String: Any]) async throws -> [String: Any] {
        switch cmd {
        case "hello":
            return ["version": helperVersion,
                    "os": ProcessInfo.processInfo.operatingSystemVersionString]
        case "permissions":
            return Permissions.status()
        case "request":
            return await Permissions.request(a.string("kind"))
        case "displays":
            return try await Capture.displays()
        case "windows":
            return Capture.windows(excludePID: a.int("exclude_pid"))
        case "shot":
            return try await Capture.shot(a)
        case "ocr":
            // Seconds of work on a big snip: off the main actor, so a running
            // recording can still be paused or stopped meanwhile.
            return try await Task.detached(priority: .userInitiated) {
                try OCR.recognize(a)
            }.value
        case "ocr_languages":
            return OCR.languages()
        case "mics":
            return Devices.list()
        case "rec_start":
            return try await Recorder.shared.start(a)
        case "rec_pause":
            return Recorder.shared.pause()
        case "rec_resume":
            return Recorder.shared.resume()
        case "rec_stop":
            return try await Recorder.shared.stop()
        case "rec_cancel":
            return await Recorder.shared.cancel()
        case "quit":
            await Recorder.shared.finishIfRunning()
            Output.shared.flush()
            exit(0)
        default:
            throw HelperError("unknown command: \(cmd)")
        }
    }
}

// ── Entry point ────────────────────────────────────────────────────────────

let arguments = CommandLine.arguments

if arguments.count >= 2 && arguments[1] == "--version" {
    print(helperVersion)
    exit(0)
}

if arguments.count >= 3 && arguments[1] == "call" {
    guard let data = arguments[2].data(using: .utf8),
          let message = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else {
        log("usage: sap-helper call '{\"cmd\": \"hello\"}'")
        exit(2)
    }
    Dispatcher.handle(message) { result in
        Output.shared.send(result)
        Output.shared.flush()
        exit((result["ok"] as? Bool ?? false) ? 0 : 1)
    }
    dispatchMain()
}

// Serve: read requests until the app closes our stdin (it quit, or crashed).
Thread.detachNewThread {
    while let line = readLine() {
        guard let data = line.data(using: .utf8),
              let message = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else {
            continue
        }
        let id = message["id"]
        Dispatcher.handle(message) { result in
            var reply = result
            reply["id"] = id ?? NSNull()
            Output.shared.send(reply)
        }
    }
    // A recording in progress is saved, not lost, when the app goes away.
    Task { @MainActor in
        await Recorder.shared.finishIfRunning()
        Output.shared.flush()
        exit(0)
    }
}

dispatchMain()
