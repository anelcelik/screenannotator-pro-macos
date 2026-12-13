// Displays, windows and still screenshots.
//
// Coordinates: the app speaks Qt's global coordinates, which on macOS are the
// same as Core Graphics' global display coordinates — points, origin at the
// top-left corner of the main display, y growing downwards. ScreenCaptureKit
// frames (SCDisplay.frame, SCWindow.frame) use the same space, so rectangles
// pass through untouched; only pixel sizes need each display's scale.

import CoreGraphics
import Foundation
import ScreenCaptureKit

enum Capture {
    static func content() async throws -> SCShareableContent {
        try await SCShareableContent.excludingDesktopWindows(false, onScreenWindowsOnly: true)
    }

    /// Pixels per point on a display (2 on Retina screens).
    static func scale(of id: CGDirectDisplayID) -> CGFloat {
        guard let mode = CGDisplayCopyDisplayMode(id), mode.width > 0 else { return 1 }
        return CGFloat(mode.pixelWidth) / CGFloat(mode.width)
    }

    static func displays() async throws -> [String: Any] {
        let content = try await content()
        return ["displays": content.displays.map { d -> [String: Any] in
            ["id": Int(d.displayID),
             "x": Double(d.frame.minX), "y": Double(d.frame.minY),
             "w": Double(d.frame.width), "h": Double(d.frame.height),
             "scale": Double(scale(of: d.displayID))]
        }]
    }

    /// The app's own windows to leave out of a capture: every window of
    /// `pid` except the ones whose title is in `keep` (the drawing layer while
    /// recording, the webcam bubble).
    static func excluded(_ content: SCShareableContent, pid: Int?, keep: [String]) -> [SCWindow] {
        guard let pid else { return [] }
        return content.windows.filter { window in
            Int(window.owningApplication?.processID ?? -1) == pid
                && !keep.contains(window.title ?? "")
        }
    }

    /// The screen inside `rect` as raw BGRA (premultiplied, 8 bits per
    /// channel, top row first) written to `out` — what QImage's
    /// Format_ARGB32_Premultiplied reads directly. Raw rather than PNG: a 5K
    /// screen is ~60 MB either way in memory, and skipping the encoder and
    /// decoder saves a few hundred milliseconds on every grab.
    static func shot(_ a: [String: Any]) async throws -> [String: Any] {
        guard let rect = a.rect("rect"), rect.width >= 1, rect.height >= 1 else {
            throw HelperError("no area to capture")
        }
        let out = a.string("out")
        guard !out.isEmpty else { throw HelperError("no output file given") }

        let content = try await content()
        let parts = content.displays.filter { $0.frame.intersects(rect) }
        guard !parts.isEmpty else { throw HelperError("That area isn't on any screen.") }
        let skip = excluded(content, pid: a.int("exclude_pid"), keep: a.strings("keep_titles"))

        // Several displays with different scales: everything at the sharpest.
        let maxScale = parts.map { scale(of: $0.displayID) }.max() ?? 1
        let width = max(1, Int((rect.width * maxScale).rounded()))
        let height = max(1, Int((rect.height * maxScale).rounded()))
        let info = CGImageAlphaInfo.premultipliedFirst.rawValue | CGBitmapInfo.byteOrder32Little.rawValue
        guard let space = CGColorSpace(name: CGColorSpace.sRGB),
              let context = CGContext(data: nil, width: width, height: height,
                                      bitsPerComponent: 8, bytesPerRow: width * 4,
                                      space: space, bitmapInfo: info) else {
            throw HelperError("not enough memory for a \(width)×\(height) capture")
        }
        context.interpolationQuality = .high

        for display in parts {
            let part = display.frame.intersection(rect)
            let s = scale(of: display.displayID)
            let config = SCStreamConfiguration()
            config.sourceRect = part.offsetBy(dx: -display.frame.minX, dy: -display.frame.minY)
            config.width = max(1, Int((part.width * s).rounded()))
            config.height = max(1, Int((part.height * s).rounded()))
            config.showsCursor = false
            config.captureResolution = .best
            config.colorSpaceName = CGColorSpace.sRGB
            let filter = SCContentFilter(display: display, excludingWindows: skip)
            let image = try await SCScreenshotManager.captureImage(contentFilter: filter,
                                                                   configuration: config)
            // Core Graphics draws bottom-up; the bitmap's memory is top-down.
            let target = CGRect(x: (part.minX - rect.minX) * maxScale,
                                y: (rect.maxY - part.maxY) * maxScale,
                                width: part.width * maxScale,
                                height: part.height * maxScale)
            context.draw(image, in: target)
        }

        guard let pixels = context.data else { throw HelperError("the capture came back empty") }
        let data = Data(bytes: pixels, count: context.bytesPerRow * height)
        try data.write(to: URL(fileURLWithPath: out))
        return ["width": width, "height": height,
                "bytes_per_row": context.bytesPerRow, "scale": Double(maxScale)]
    }

    /// Ordinary app windows on screen, front to back, for "record one window".
    static func windows(excludePID: Int?) -> [String: Any] {
        let options: CGWindowListOption = [.optionOnScreenOnly, .excludeDesktopElements]
        guard let list = CGWindowListCopyWindowInfo(options, kCGNullWindowID) as? [[String: Any]] else {
            return ["windows": []]
        }
        var found: [[String: Any]] = []
        for info in list {
            // Layer 0 is where app windows live; the menu bar, the Dock and
            // the wallpaper all sit on other layers.
            guard (info[kCGWindowLayer as String] as? Int ?? 1) == 0 else { continue }
            let pid = info[kCGWindowOwnerPID as String] as? Int ?? 0
            if let excludePID, pid == excludePID { continue }
            if (info[kCGWindowAlpha as String] as? Double ?? 1) <= 0.01 { continue }
            guard let bounds = info[kCGWindowBounds as String] as? NSDictionary,
                  let frame = CGRect(dictionaryRepresentation: bounds as CFDictionary) else {
                continue
            }
            if frame.width < 80 || frame.height < 50 { continue }
            let owner = info[kCGWindowOwnerName as String] as? String ?? ""
            let name = info[kCGWindowName as String] as? String ?? ""
            let title = name.isEmpty ? owner : (owner.isEmpty ? name : "\(owner) — \(name)")
            found.append(["id": info[kCGWindowNumber as String] as? Int ?? 0,
                          "pid": pid, "title": title,
                          "x": Double(frame.minX), "y": Double(frame.minY),
                          "w": Double(frame.width), "h": Double(frame.height)])
        }
        return ["windows": found]
    }
}
