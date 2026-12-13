// Snip & Read and "find private info": the text recognition built into macOS.
//
// Vision runs on the Mac itself, offline, in every language Apple ships a
// model for. The app gets lines, and the words of each line with their boxes
// in the image's own pixels (top-left origin), which is the same shape the
// Windows build gets from Windows.Media.Ocr — redact_finder.py works on both.

import CoreGraphics
import Foundation
import ImageIO
import Vision

enum OCR {
    static func recognize(_ a: [String: Any]) throws -> [String: Any] {
        let path = a.string("path")
        guard !path.isEmpty,
              let source = CGImageSourceCreateWithURL(URL(fileURLWithPath: path) as CFURL, nil),
              let image = CGImageSourceCreateImageAtIndex(source, 0, nil) else {
            throw HelperError("The snip couldn't be read.")
        }
        let width = Double(image.width), height = Double(image.height)

        let request = VNRecognizeTextRequest()
        request.recognitionLevel = a.bool("fast") ? .fast : .accurate
        request.usesLanguageCorrection = true
        let languages = a.strings("languages").filter { !$0.isEmpty }
        if languages.isEmpty {
            request.automaticallyDetectsLanguage = true
        } else {
            request.recognitionLanguages = languages
        }
        try VNImageRequestHandler(cgImage: image, options: [:]).perform([request])

        func box(_ r: CGRect) -> [Double] {
            // Vision: normalised, origin bottom-left. The app: pixels, top-left.
            [Double(r.minX) * width, (1 - Double(r.maxY)) * height,
             Double(r.width) * width, Double(r.height) * height]
        }

        var lines: [[String: Any]] = []
        for observation in request.results ?? [] {
            guard let candidate = observation.topCandidates(1).first else { continue }
            let text = candidate.string
            // Words split on whitespace, like Windows does it: an email
            // address or an IBAN group stays one word, which is what the
            // private-info finder expects.
            var words: [[String: Any]] = []
            var index = text.startIndex
            while index < text.endIndex {
                while index < text.endIndex, text[index].isWhitespace {
                    index = text.index(after: index)
                }
                guard index < text.endIndex else { break }
                var end = index
                while end < text.endIndex, !text[end].isWhitespace {
                    end = text.index(after: end)
                }
                let range = index..<end
                if let rect = try? candidate.boundingBox(for: range)?.boundingBox {
                    words.append(["text": String(text[range]), "box": box(rect)])
                }
                index = end
            }
            lines.append(["text": text, "box": box(observation.boundingBox), "words": words])
        }
        return ["lines": lines, "width": width, "height": height]
    }

    static func languages() -> [String: Any] {
        let request = VNRecognizeTextRequest()
        request.recognitionLevel = .accurate
        return ["languages": (try? request.supportedRecognitionLanguages()) ?? []]
    }
}
