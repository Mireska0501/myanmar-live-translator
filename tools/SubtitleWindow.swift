import AppKit
import Foundation

final class DragView: NSVisualEffectView {
    override func mouseDown(with event: NSEvent) {
        guard let window = window else { return }
        let start = NSEvent.mouseLocation
        let origin = window.frame.origin
        while let next = NSApp.nextEvent(
            matching: [.leftMouseDragged, .leftMouseUp],
            until: .distantFuture,
            inMode: .default,
            dequeue: true
        ) {
            if next.type == .leftMouseUp { break }
            let current = NSEvent.mouseLocation
            window.setFrameOrigin(
                NSPoint(
                    x: origin.x + current.x - start.x,
                    y: origin.y + current.y - start.y
                )
            )
        }
    }
}

/// Owns the TextKit stack (storage + layout manager + container) for one
/// measurement or drawing pass.  All three objects must stay alive together.
final class TextLayout {
    let storage: NSTextStorage
    let layout: NSLayoutManager
    let container: NSTextContainer

    init(_ attributed: NSAttributedString, width: CGFloat, height: CGFloat = 1_000_000) {
        storage = NSTextStorage(attributedString: attributed)
        layout = NSLayoutManager()
        container = NSTextContainer(size: NSSize(width: width, height: height))
        container.lineFragmentPadding = 0
        container.lineBreakMode = .byCharWrapping
        container.maximumNumberOfLines = 0
        layout.addTextContainer(container)
        storage.addLayoutManager(layout)
        layout.ensureLayout(for: container)
    }

    var usedRect: NSRect { layout.usedRect(for: container) }
}

/// Draws an attributed string with the same TextKit layout that was used to
/// measure it, so nothing gets clipped (no NSTextField cell padding quirks and
/// no truncation, including glyph fallback and tall Myanmar stacked marks).
final class SubtitleTextView: NSView {
    var attributed: NSAttributedString?

    override var isFlipped: Bool { true }

    override func draw(_ dirtyRect: NSRect) {
        guard let attributed = attributed, bounds.width > 0, bounds.height > 0 else { return }
        let textLayout = TextLayout(attributed, width: bounds.width, height: bounds.height)
        let range = textLayout.layout.glyphRange(for: textLayout.container)
        textLayout.layout.drawBackground(forGlyphRange: range, at: .zero)
        textLayout.layout.drawGlyphs(forGlyphRange: range, at: .zero)
    }
}

final class AppDelegate: NSObject, NSApplicationDelegate {
    private var window: NSWindow!
    private var container: DragView!
    private var englishView: SubtitleTextView!
    private var burmeseView: SubtitleTextView!

    private let minWidth: CGFloat = 240
    private let maxWidth: CGFloat = 1100
    private let minHeight: CGFloat = 56
    private let hPad: CGFloat = 28
    private let vPad: CGFloat = 14
    private let lineSpacing: CGFloat = 4
    private let heightSlack: CGFloat = 8

    private var englishFont: NSFont!
    private var burmeseFont: NSFont!
    private var englishBigFont: NSFont!
    private var burmeseSmallFont: NSFont!

    func applicationDidFinishLaunching(_ notification: Notification) {
        // Optional "dx,dy" shift from the default origin (Both mode opens two
        // windows: EN→MY at the default spot, MY→EN shifted up).
        var originX: CGFloat = 120
        var originY: CGFloat = 120
        let offsetText = ProcessInfo.processInfo.environment["SUBTITLE_WINDOW_OFFSET"] ?? ""
        let offsetParts = offsetText.split(separator: ",")
        if offsetParts.count == 2,
           let dx = Double(offsetParts[0]),
           let dy = Double(offsetParts[1]) {
            originX += CGFloat(dx)
            originY += CGFloat(dy)
        }
        let frame = NSRect(x: originX, y: originY, width: minWidth, height: minHeight)

        window = NSWindow(
            contentRect: frame,
            styleMask: [.borderless, .nonactivatingPanel],
            backing: .buffered,
            defer: false
        )
        window.level = .floating
        window.isOpaque = false
        window.backgroundColor = .clear
        window.hasShadow = true
        window.ignoresMouseEvents = false
        window.isMovableByWindowBackground = true
        window.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary]

        container = DragView(frame: NSRect(origin: .zero, size: frame.size))
        container.material = .hudWindow
        container.state = .active
        container.blendingMode = .behindWindow
        container.wantsLayer = true
        container.layer?.cornerRadius = 18
        container.layer?.masksToBounds = true

        englishFont = NSFont.systemFont(ofSize: 15, weight: .regular)
        englishBigFont = NSFont.systemFont(ofSize: 30, weight: .medium)
        let fontName = ProcessInfo.processInfo.environment["SUBTITLE_FONT"] ?? "Myanmar Sans Pro"
        burmeseFont = NSFont(name: fontName, size: 32) ?? NSFont.systemFont(ofSize: 32)
        burmeseSmallFont = NSFont(name: fontName, size: 16) ?? NSFont.systemFont(ofSize: 16)

        englishView = SubtitleTextView(frame: .zero)
        burmeseView = SubtitleTextView(frame: .zero)
        container.addSubview(englishView)
        container.addSubview(burmeseView)
        window.contentView = container
        relayout(english: "", burmese: "", primaryEnglish: false)
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)

        DispatchQueue.global(qos: .userInitiated).async {
            while let line = readLine(strippingNewline: true) {
                let parts = line.split(separator: "\t", maxSplits: 2, omittingEmptySubsequences: false)
                let english = parts.isEmpty ? "" : String(parts[0])
                let burmese = parts.count > 1 ? String(parts[1]) : ""
                // Third field: "en" = English is the primary (big, top) language
                // (MY->EN mode); otherwise Burmese is primary (EN->MY mode).
                let primaryEnglish = parts.count > 2 && String(parts[2]) == "en"
                DispatchQueue.main.async {
                    self.relayout(english: english, burmese: burmese, primaryEnglish: primaryEnglish)
                    self.window.orderFrontRegardless()
                }
            }
            DispatchQueue.main.async {
                NSApp.terminate(nil)
            }
        }
    }

    private func attributed(_ text: String, font: NSFont, color: NSColor) -> NSAttributedString? {
        guard !text.isEmpty else { return nil }
        let paragraph = NSMutableParagraphStyle()
        paragraph.alignment = .center
        paragraph.lineBreakMode = .byCharWrapping
        paragraph.lineSpacing = 2
        return NSAttributedString(
            string: text,
            attributes: [
                .font: font,
                .foregroundColor: color,
                .paragraphStyle: paragraph,
            ]
        )
    }

    /// Natural single-line width, measured by the same TextKit stack used for drawing.
    private func naturalWidth(_ attributed: NSAttributedString) -> CGFloat {
        ceil(TextLayout(attributed, width: 1_000_000).usedRect.width)
    }

    /// Exact laid-out size: natural width for a single line, otherwise the full
    /// content width plus the real height of every wrapped line (with slack so
    /// tall Myanmar stacked glyphs are never cut off).
    private func measure(_ attributed: NSAttributedString?, contentMax: CGFloat) -> NSSize {
        guard let attributed = attributed else { return .zero }
        let single = naturalWidth(attributed)
        let used = TextLayout(attributed, width: contentMax).usedRect
        let width = single <= contentMax ? single : contentMax
        return NSSize(width: width, height: ceil(used.height) + heightSlack)
    }

    /// Resize the window and text views to fit the current text (bottom edge fixed, centered).
    private func relayout(english: String, burmese: String, primaryEnglish: Bool) {
        let old = window.frame
        let screen = window.screen?.visibleFrame ?? NSScreen.main?.visibleFrame ?? old
        let limitWidth = max(minWidth, min(maxWidth, screen.width - 32))
        let contentMax = limitWidth - hPad * 2

        // Primary language is big white; the other is small and dimmed.
        let englishAttr = attributed(
            english,
            font: primaryEnglish ? englishBigFont : englishFont,
            color: primaryEnglish ? .white : .lightGray
        )
        let burmeseAttr = attributed(
            burmese,
            font: primaryEnglish ? burmeseSmallFont : burmeseFont,
            color: primaryEnglish ? .lightGray : .white
        )
        let englishSize = measure(englishAttr, contentMax: contentMax)
        let burmeseSize = measure(burmeseAttr, contentMax: contentMax)

        let contentWidth = min(max(englishSize.width, burmeseSize.width), contentMax)
        let width = min(max(minWidth, ceil(contentWidth + hPad * 2)), limitWidth)

        var stackHeight = englishSize.height + burmeseSize.height
        if englishSize.height > 0 && burmeseSize.height > 0 {
            stackHeight += lineSpacing
        }
        let height = max(minHeight, ceil(stackHeight + vPad * 2))

        var x = old.midX - width / 2
        x = min(max(x, screen.minX), screen.maxX - width)
        let newFrame = NSRect(x: x, y: old.minY, width: width, height: height)
        window.setFrame(newFrame, display: true)
        container.frame = NSRect(origin: .zero, size: newFrame.size)

        let innerWidth = width - hPad * 2
        var cursorY = height - vPad
        if englishSize.height > 0 {
            cursorY -= englishSize.height
            englishView.attributed = englishAttr
            englishView.frame = NSRect(x: hPad, y: cursorY, width: innerWidth, height: englishSize.height)
            englishView.isHidden = false
            cursorY -= lineSpacing
        } else {
            englishView.attributed = nil
            englishView.isHidden = true
        }
        if burmeseSize.height > 0 {
            cursorY -= burmeseSize.height
            burmeseView.attributed = burmeseAttr
            burmeseView.frame = NSRect(x: hPad, y: cursorY, width: innerWidth, height: burmeseSize.height)
            burmeseView.isHidden = false
        } else {
            burmeseView.attributed = nil
            burmeseView.isHidden = true
        }
    }
}

let application = NSApplication.shared
let delegate = AppDelegate()
application.delegate = delegate
application.setActivationPolicy(.accessory)
application.run()
