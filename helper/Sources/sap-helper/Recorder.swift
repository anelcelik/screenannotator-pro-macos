// Screen recording: ScreenCaptureKit in, AVAssetWriter out.
//
// What the app asks for is an area of the screen (a whole display, a dragged
// area or a window's frame) in global points. The drawing layer is a real
// window on screen and stays in the capture — that is how the marks get into
// the video — while every other window of the app (the dock, toasts, the
// recording bar) is left out. The app's windows come and go during a take, so
// the exclusion list is refreshed every second.
//
// Video is H.264 (HEVC above 4096×2304, where H.264 stops) on the Mac's own
// encoder. The Mac's sound is one AAC track and the microphone another; the
// app mixes the two into one track after the take, because most players only
// ever play the first audio track of an MP4.
//
// Pause keeps the stream running and drops what arrives; everything after it
// is shifted back by the time spent paused, so the file has no gap.

import AVFoundation
import CoreMedia
import Foundation
import ScreenCaptureKit

final class Recorder: NSObject, SCStreamOutput, SCStreamDelegate,
                      AVCaptureAudioDataOutputSampleBufferDelegate {
    static let shared = Recorder()

    /// All sample handling happens here, and the state below belongs to it.
    private let queue = DispatchQueue(label: "sap.recorder", qos: .userInteractive)
    private var writer: AVAssetWriter?
    private var videoInput: AVAssetWriterInput?
    private var adaptor: AVAssetWriterInputPixelBufferAdaptor?
    private var systemInput: AVAssetWriterInput?
    private var micInput: AVAssetWriterInput?
    private var micClock: CMClock?
    private var sessionStarted = false
    private var paused = false
    private var pausedAt: CMTime?
    private var offset = CMTime.zero          // time spent paused so far
    private var stopping = false
    private var firstTime = CMTime.invalid
    private var lastTime = CMTime.invalid     // last video frame, after the offset
    private var lastFrame: CVPixelBuffer?
    private var frames = 0
    private var reportedFailure = false

    // Owned by the main actor.
    private var stream: SCStream?
    private var micSession: AVCaptureSession?
    private var outputURL: URL?
    private var displayID: CGDirectDisplayID = 0
    private var excludePID: Int?
    private var keepTitles: [String] = []
    private var excludedIDs: Set<CGWindowID> = []
    private var refreshTask: Task<Void, Never>?

    // ── start ───────────────────────────────────────────────────────────────

    @MainActor
    func start(_ a: [String: Any]) async throws -> [String: Any] {
        if stream != nil { throw HelperError("A recording is already running.") }
        guard let rect = a.rect("rect"), rect.width >= 16, rect.height >= 16 else {
            throw HelperError("The selected area is too small to record.")
        }
        let out = a.string("out")
        guard !out.isEmpty else { throw HelperError("no output file given") }
        let fps = max(1, min(120, a.int("fps") ?? 30))
        let wantSystem = a.bool("system_audio")
        let wantMic = a.bool("mic")

        let content = try await Capture.content()
        let center = CGPoint(x: rect.midX, y: rect.midY)
        guard let display = content.displays.first(where: { $0.frame.contains(center) })
                ?? content.displays.first(where: { $0.frame.intersects(rect) }) else {
            throw HelperError("That area isn't on any screen.")
        }
        // A capture is one display: an area that runs over the edge is cut there.
        let area = display.frame.intersection(rect)
        let scale = Capture.scale(of: display.displayID)
        let width = max(16, Int((area.width * scale).rounded()) & ~1)
        let height = max(16, Int((area.height * scale).rounded()) & ~1)
        let hevc = width > 4096 || height > 2304

        let config = SCStreamConfiguration()
        config.sourceRect = area.offsetBy(dx: -display.frame.minX, dy: -display.frame.minY)
        config.width = width
        config.height = height
        config.scalesToFit = false
        config.minimumFrameInterval = CMTime(value: 1, timescale: CMTimeScale(fps))
        config.showsCursor = a.bool("cursor", true)
        config.pixelFormat = kCVPixelFormatType_420YpCbCr8BiPlanarVideoRange
        config.colorMatrix = CGDisplayStream.yCbCrMatrix_ITU_R_709_2
        config.colorSpaceName = CGColorSpace.sRGB
        config.queueDepth = 6
        if wantSystem {
            config.capturesAudio = true
            config.sampleRate = 48_000
            config.channelCount = 2
            config.excludesCurrentProcessAudio = true
        }

        // ── the file ──
        let url = URL(fileURLWithPath: out)
        try? FileManager.default.removeItem(at: url)
        let writer = try AVAssetWriter(outputURL: url, fileType: .mp4)
        writer.shouldOptimizeForNetworkUse = true

        let bitsPerPixel: Double
        switch a.string("quality") {
        case "high": bitsPerPixel = 0.12
        case "small": bitsPerPixel = 0.04
        default: bitsPerPixel = 0.07
        }
        let bitrate = Int(min(150_000_000, max(1_500_000,
                                               Double(width * height * fps) * bitsPerPixel)))
        var compression: [String: Any] = [
            AVVideoAverageBitRateKey: bitrate,
            AVVideoExpectedSourceFrameRateKey: fps,
            AVVideoMaxKeyFrameIntervalKey: fps * 2,
        ]
        if !hevc { compression[AVVideoProfileLevelKey] = AVVideoProfileLevelH264HighAutoLevel }
        let videoSettings: [String: Any] = [
            AVVideoCodecKey: hevc ? AVVideoCodecType.hevc : AVVideoCodecType.h264,
            AVVideoWidthKey: width,
            AVVideoHeightKey: height,
            AVVideoCompressionPropertiesKey: compression,
            AVVideoColorPropertiesKey: [
                AVVideoColorPrimariesKey: AVVideoColorPrimaries_ITU_R_709_2,
                AVVideoTransferFunctionKey: AVVideoTransferFunction_ITU_R_709_2,
                AVVideoYCbCrMatrixKey: AVVideoYCbCrMatrix_ITU_R_709_2,
            ],
        ]
        let videoInput = AVAssetWriterInput(mediaType: .video, outputSettings: videoSettings)
        videoInput.expectsMediaDataInRealTime = true
        guard writer.canAdd(videoInput) else {
            throw HelperError("The video encoder can't record \(width)×\(height).")
        }
        writer.add(videoInput)
        let adaptor = AVAssetWriterInputPixelBufferAdaptor(assetWriterInput: videoInput,
                                                           sourcePixelBufferAttributes: nil)

        func audioInput(channels: Int, bitrate: Int) -> AVAssetWriterInput {
            let input = AVAssetWriterInput(mediaType: .audio, outputSettings: [
                AVFormatIDKey: kAudioFormatMPEG4AAC,
                AVSampleRateKey: 48_000,
                AVNumberOfChannelsKey: channels,
                AVEncoderBitRateKey: bitrate,
            ])
            input.expectsMediaDataInRealTime = true
            return input
        }
        var systemInput: AVAssetWriterInput?
        if wantSystem {
            let input = audioInput(channels: 2, bitrate: 160_000)
            if writer.canAdd(input) { writer.add(input); systemInput = input }
        }

        // ── the microphone ──
        var micInput: AVAssetWriterInput?
        var session: AVCaptureSession?
        if wantMic {
            guard let device = Devices.microphone(id: a.string("mic_id"),
                                                  name: a.string("mic_name")) else {
                throw HelperError("No microphone was found. Plug one in, or turn off "
                                  + "“Record the microphone” in Settings → Recording.")
            }
            var allowed = AVCaptureDevice.authorizationStatus(for: .audio) == .authorized
            if AVCaptureDevice.authorizationStatus(for: .audio) == .notDetermined {
                allowed = await AVCaptureDevice.requestAccess(for: .audio)
            }
            guard allowed else {
                throw HelperError("Screen Annotator Pro isn't allowed to use the microphone. "
                                  + "Turn it on in System Settings → Privacy & Security → "
                                  + "Microphone, or record without it.", permission: "mic")
            }
            let capture = AVCaptureSession()
            let input = try AVCaptureDeviceInput(device: device)
            guard capture.canAddInput(input) else {
                throw HelperError("The microphone “\(device.localizedName)” couldn't be opened.")
            }
            capture.addInput(input)
            let output = AVCaptureAudioDataOutput()
            output.audioSettings = [
                AVFormatIDKey: kAudioFormatLinearPCM,
                AVSampleRateKey: 48_000,
                AVNumberOfChannelsKey: 1,
                AVLinearPCMBitDepthKey: 32,
                AVLinearPCMIsFloatKey: true,
                AVLinearPCMIsNonInterleaved: false,
                AVLinearPCMIsBigEndianKey: false,
            ]
            output.setSampleBufferDelegate(self, queue: queue)
            guard capture.canAddOutput(output) else {
                throw HelperError("The microphone couldn't be recorded.")
            }
            capture.addOutput(output)
            let track = audioInput(channels: 1, bitrate: 128_000)
            if writer.canAdd(track) { writer.add(track); micInput = track }
            session = capture
        }

        // ── the stream ──
        let pid = a.int("exclude_pid")
        let keep = a.strings("keep_titles")
        let skip = Capture.excluded(content, pid: pid, keep: keep)
        let filter = SCContentFilter(display: display, excludingWindows: skip)
        let stream = SCStream(filter: filter, configuration: config, delegate: self)
        try stream.addStreamOutput(self, type: .screen, sampleHandlerQueue: queue)
        if systemInput != nil {
            try stream.addStreamOutput(self, type: .audio, sampleHandlerQueue: queue)
        }

        guard writer.startWriting() else {
            throw HelperError("The recording file couldn't be created: "
                              + (writer.error?.localizedDescription ?? "unknown error"))
        }
        let clock = session?.synchronizationClock
        queue.sync {
            self.writer = writer
            self.videoInput = videoInput
            self.adaptor = adaptor
            self.systemInput = systemInput
            self.micInput = micInput
            self.micClock = clock
            self.sessionStarted = false
            self.paused = false
            self.pausedAt = nil
            self.offset = .zero
            self.stopping = false
            self.firstTime = .invalid
            self.lastTime = .invalid
            self.lastFrame = nil
            self.frames = 0
            self.reportedFailure = false
        }
        self.stream = stream
        self.micSession = session
        self.outputURL = url
        self.displayID = display.displayID
        self.excludePID = pid
        self.keepTitles = keep
        self.excludedIDs = Set(skip.map { $0.windowID })

        do {
            try await stream.startCapture()
        } catch {
            self.stream = nil
            self.micSession = nil
            queue.sync { self.stopping = true }
            writer.cancelWriting()
            try? FileManager.default.removeItem(at: url)
            throw error
        }
        if let session {
            // startRunning blocks until the device is open: not on the main thread.
            DispatchQueue.global(qos: .userInitiated).async { session.startRunning() }
        }
        refreshTask = Task { @MainActor [weak self] in
            while !Task.isCancelled {
                try? await Task.sleep(nanoseconds: 1_000_000_000)
                await self?.refreshExclusions()
            }
        }
        return ["path": out, "width": width, "height": height,
                "codec": hevc ? "hevc" : "h264", "display": Int(display.displayID),
                "audio_tracks": (systemInput != nil ? 1 : 0) + (micInput != nil ? 1 : 0)]
    }

    /// Windows of the app appear and disappear during a take (a toast, the
    /// dock collapsing to its puck): keep every one of them out of the video.
    @MainActor
    private func refreshExclusions() async {
        guard let stream, excludePID != nil,
              let content = try? await Capture.content(),
              let display = content.displays.first(where: { $0.displayID == displayID }) else {
            return
        }
        let skip = Capture.excluded(content, pid: excludePID, keep: keepTitles)
        let ids = Set(skip.map { $0.windowID })
        guard ids != excludedIDs else { return }
        excludedIDs = ids
        try? await stream.updateContentFilter(SCContentFilter(display: display,
                                                              excludingWindows: skip))
    }

    // ── samples (on `queue`) ────────────────────────────────────────────────

    func stream(_ stream: SCStream, didOutputSampleBuffer buffer: CMSampleBuffer,
                of type: SCStreamOutputType) {
        guard buffer.isValid, !stopping else { return }
        switch type {
        case .screen:
            video(buffer)
        case .audio:
            audio(buffer, into: systemInput, clock: nil)
        default:
            break
        }
    }

    func captureOutput(_ output: AVCaptureOutput, didOutput buffer: CMSampleBuffer,
                       from connection: AVCaptureConnection) {
        guard buffer.isValid, !stopping else { return }
        audio(buffer, into: micInput, clock: micClock)
    }

    private func video(_ buffer: CMSampleBuffer) {
        // Only complete frames carry a picture; idle ones just mean "no change".
        guard let attachments = CMSampleBufferGetSampleAttachmentsArray(
                buffer, createIfNecessary: false) as? [[SCStreamFrameInfo: Any]],
              let raw = attachments.first?[.status] as? Int,
              let status = SCFrameStatus(rawValue: raw), status == .complete,
              let pixels = CMSampleBufferGetImageBuffer(buffer),
              let writer, let videoInput, let adaptor else {
            return
        }
        if paused { return }
        checkWriter()
        guard writer.status == .writing else { return }
        let time = CMSampleBufferGetPresentationTimeStamp(buffer)
        if !sessionStarted {
            writer.startSession(atSourceTime: time)
            sessionStarted = true
            firstTime = time
        }
        let shifted = time - offset
        if lastTime.isValid && shifted <= lastTime { return }
        guard videoInput.isReadyForMoreMediaData else { return }
        if adaptor.append(pixels, withPresentationTime: shifted) {
            lastTime = shifted
            lastFrame = pixels
            frames += 1
        } else {
            checkWriter()
        }
    }

    private func audio(_ buffer: CMSampleBuffer, into input: AVAssetWriterInput?, clock: CMClock?) {
        guard sessionStarted, !paused, let input, let writer,
              writer.status == .writing, input.isReadyForMoreMediaData else { return }
        var time = CMSampleBufferGetPresentationTimeStamp(buffer)
        // The microphone runs on its own clock; screen frames on the host's.
        var shift = CMTime.zero
        if let clock {
            let host = CMSyncConvertTime(time, from: clock, to: CMClockGetHostTimeClock())
            if host.isValid { shift = host - time; time = host }
        }
        if time < firstTime { return }
        if let moved = retimed(buffer, by: shift - offset) {
            input.append(moved)
        }
    }

    private func retimed(_ buffer: CMSampleBuffer, by delta: CMTime) -> CMSampleBuffer? {
        if delta == .zero { return buffer }
        var count: CMItemCount = 0
        CMSampleBufferGetSampleTimingInfoArray(buffer, entryCount: 0, arrayToFill: nil,
                                               entriesNeededOut: &count)
        guard count > 0 else { return nil }
        var timing = [CMSampleTimingInfo](repeating: CMSampleTimingInfo(), count: count)
        CMSampleBufferGetSampleTimingInfoArray(buffer, entryCount: count, arrayToFill: &timing,
                                               entriesNeededOut: &count)
        for i in 0..<count {
            timing[i].presentationTimeStamp = timing[i].presentationTimeStamp + delta
            if timing[i].decodeTimeStamp.isValid {
                timing[i].decodeTimeStamp = timing[i].decodeTimeStamp + delta
            }
        }
        var moved: CMSampleBuffer?
        CMSampleBufferCreateCopyWithNewTiming(allocator: nil, sampleBuffer: buffer,
                                              sampleTimingEntryCount: count,
                                              sampleTimingArray: &timing,
                                              sampleBufferOut: &moved)
        return moved
    }

    /// A writer that failed (disk full, encoder gone) is reported once; the
    /// app then cancels the take and says why.
    private func checkWriter() {
        guard let writer, writer.status == .failed, !reportedFailure else { return }
        reportedFailure = true
        emit("rec_error", ["error": "The recording stopped: "
                           + (writer.error?.localizedDescription ?? "the file couldn't be written")])
    }

    // ── pause / resume ──────────────────────────────────────────────────────

    @MainActor
    func pause() -> [String: Any] {
        queue.sync {
            if !paused {
                paused = true
                pausedAt = CMClockGetTime(CMClockGetHostTimeClock())
            }
        }
        return ["paused": true]
    }

    @MainActor
    func resume() -> [String: Any] {
        queue.sync {
            if paused, let at = pausedAt {
                offset = offset + (CMClockGetTime(CMClockGetHostTimeClock()) - at)
                paused = false
                pausedAt = nil
            }
        }
        return ["paused": false]
    }

    // ── stop ────────────────────────────────────────────────────────────────

    @MainActor
    func stop() async throws -> [String: Any] {
        guard let stream, let url = outputURL else {
            throw HelperError("No recording is running.")
        }
        let now = CMClockGetTime(CMClockGetHostTimeClock())
        teardown()
        try? await stream.stopCapture()

        // Finish on the sample queue: nothing else may touch the inputs now.
        let (writer, end, tracks, frameCount, started, first):
            (AVAssetWriter?, CMTime, Int, Int, Bool, CMTime) = queue.sync {
            stopping = true
            var end = now - offset
            if paused, let at = pausedAt { end = at - offset }
            // A still screen sends no new frames: repeat the last one at the
            // end, or the video would stop at the last change, not at Stop.
            if sessionStarted, let last = lastFrame, let adaptor, let videoInput,
               lastTime.isValid, end > lastTime, videoInput.isReadyForMoreMediaData {
                adaptor.append(last, withPresentationTime: end)
            }
            if !lastTime.isValid || end < lastTime { end = lastTime }
            if sessionStarted {
                videoInput?.markAsFinished()
                systemInput?.markAsFinished()
                micInput?.markAsFinished()
            }
            let tracks = (systemInput != nil ? 1 : 0) + (micInput != nil ? 1 : 0)
            return (self.writer, end, tracks, frames, sessionStarted, firstTime)
        }
        defer { reset() }
        guard let writer else { throw HelperError("No recording is running.") }
        guard started, end.isValid else {
            writer.cancelWriting()
            try? FileManager.default.removeItem(at: url)
            throw HelperError("No frames were captured.")
        }
        writer.endSession(atSourceTime: end)
        await writer.finishWriting()
        guard writer.status == .completed else {
            throw HelperError("The recording couldn't be saved: "
                              + (writer.error?.localizedDescription ?? "unknown error"))
        }
        return ["path": url.path, "duration": max(0, (end - first).seconds),
                "audio_tracks": tracks, "frames": frameCount]
    }

    @MainActor
    func cancel() async -> [String: Any] {
        guard let stream else { return ["cancelled": false] }
        let url = outputURL
        teardown()
        try? await stream.stopCapture()
        let writer: AVAssetWriter? = queue.sync { stopping = true; return self.writer }
        writer?.cancelWriting()
        if let url { try? FileManager.default.removeItem(at: url) }
        reset()
        return ["cancelled": true]
    }

    /// The app went away mid-take: save what there is.
    @MainActor
    func finishIfRunning() async {
        guard stream != nil else { return }
        if let result = try? await stop() {
            emit("rec_saved", result)
        }
    }

    @MainActor
    private func teardown() {
        refreshTask?.cancel()
        refreshTask = nil
        micSession?.stopRunning()
        micSession = nil
        stream = nil
    }

    @MainActor
    private func reset() {
        queue.sync {
            writer = nil
            videoInput = nil
            adaptor = nil
            systemInput = nil
            micInput = nil
            micClock = nil
            lastFrame = nil
        }
        outputURL = nil
    }

    // ── the stream stopped by itself ────────────────────────────────────────

    func stream(_ stream: SCStream, didStopWithError error: Error) {
        let (message, permission) = describe(error)
        Task { @MainActor in
            guard self.stream === stream else { return }
            do {
                var result = try await self.stop()
                result["reason"] = message
                emit("rec_saved", result)
            } catch {
                var payload: [String: Any] = ["error": message]
                if let permission { payload["permission"] = permission }
                emit("rec_error", payload)
            }
        }
    }
}
