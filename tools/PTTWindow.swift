import AppKit
import Foundation

/// Top bar of the push-to-talk panel (like a window title bar): press and
/// drag here to move the panel anywhere on screen without starting a
/// recording.
final class DragBar: NSView {
    override func resetCursorRects() {
        addCursorRect(bounds, cursor: .openHand)
    }

    override func mouseDown(with event: NSEvent) {
        window?.performDrag(with: event)
    }

    override func draw(_ dirtyRect: NSRect) {
        // Three small centered dots as a drag hint.
        NSColor.white.withAlphaComponent(0.5).setFill()
        let dot: CGFloat = 4
        let gap: CGFloat = 5
        let totalW = dot * 3 + gap * 2
        let startX = (bounds.width - totalW) / 2
        let startY = (bounds.height - dot) / 2
        for index in 0..<3 {
            let rect = NSRect(
                x: startX + CGFloat(index) * (dot + gap),
                y: startY,
                width: dot,
                height: dot
            )
            NSBezierPath(ovalIn: rect).fill()
        }
    }
}

/// Push-to-talk button: prints "down" when pressed and "up" when released so
/// the Python side can gate the microphone (MY->EN leg) for that exact span.
final class PTTButton: NSButton {
    var onDown: (() -> Void)?
    var onUp: (() -> Void)?

    override func mouseDown(with event: NSEvent) {
        onDown?()
        super.mouseDown(with: event)  // tracks the mouse until it is released
        onUp?()
    }
}

final class AppDelegate: NSObject, NSApplicationDelegate, NSWindowDelegate {
    private enum PTTState { case idle, recording, busy }

    private var window: NSPanel!
    private var container: NSVisualEffectView!
    private var dragBar: DragBar!
    private var button: PTTButton!
    private var busyResetWork: DispatchWorkItem?
    private var saveWork: DispatchWorkItem?

    private let width: CGFloat = 244
    private let height: CGFloat = 68
    private let dragBarHeight: CGFloat = 20

    func applicationDidFinishLaunching(_ notification: Notification) {
        // Small overlay; default is the top-right corner of the main screen,
        // or the last position the user dragged it to.
        let screen = NSScreen.main?.visibleFrame
            ?? NSScreen.screens.first?.visibleFrame
            ?? NSRect(x: 0, y: 0, width: 1280, height: 800)
        let margin: CGFloat = 16
        let size = NSSize(width: width, height: height)
        let defaultOrigin = NSPoint(
            x: screen.maxX - width - margin,
            y: screen.maxY - height - margin
        )
        let frame = NSRect(
            origin: savedOrigin(size: size) ?? defaultOrigin,
            size: size
        )

        window = NSPanel(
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
        window.isMovable = true
        window.isMovableByWindowBackground = true
        window.hidesOnDeactivate = false
        window.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .stationary]
        window.delegate = self

        container = NSVisualEffectView(frame: NSRect(origin: .zero, size: frame.size))
        container.material = .hudWindow
        container.state = .active
        container.blendingMode = .behindWindow
        container.wantsLayer = true
        container.layer?.cornerRadius = 16
        container.layer?.masksToBounds = true

        // Top bar: press & drag here to move the window (does not record).
        dragBar = DragBar(
            frame: NSRect(
                x: 0,
                y: height - dragBarHeight,
                width: width,
                height: dragBarHeight
            )
        )
        dragBar.toolTip = "ဆွဲရွှေ့ရန် — drag to move"
        container.addSubview(dragBar)

        button = PTTButton(
            frame: NSRect(x: 8, y: 8, width: width - 16, height: height - dragBarHeight - 8)
        )
        button.isBordered = false
        button.wantsLayer = true
        button.layer?.cornerRadius = 11
        button.layer?.masksToBounds = true
        button.focusRingType = .none
        button.setButtonType(.momentaryPushIn)
        button.onDown = { [weak self] in self?.pressed() }
        button.onUp = { [weak self] in self?.released() }
        container.addSubview(button)
        window.contentView = container

        setState(.idle)
        window.orderFrontRegardless()

        // State lines from Python ("idle" / "busy" / "quit"); EOF closes the
        // overlay (the session ended or the GUI closed the pipe).
        DispatchQueue.global(qos: .userInitiated).async {
            while let line = readLine(strippingNewline: true) {
                let cmd = line.trimmingCharacters(in: .whitespacesAndNewlines)
                DispatchQueue.main.async {
                    if cmd == "idle" {
                        self.setState(.idle)
                    } else if cmd == "busy" {
                        self.setState(.busy)
                    } else if cmd == "quit" {
                        NSApp.terminate(nil)
                    }
                }
            }
            DispatchQueue.main.async {
                NSApp.terminate(nil)
            }
        }
    }

    // MARK: - Position persistence (PTT_POSITION_FILE env, JSON {"x","y"})

    private func savedOrigin(size: NSSize) -> NSPoint? {
        guard let path = ProcessInfo.processInfo.environment["PTT_POSITION_FILE"],
              !path.isEmpty,
              let data = FileManager.default.contents(atPath: path),
              let object = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
              let x = (object["x"] as? NSNumber)?.doubleValue,
              let y = (object["y"] as? NSNumber)?.doubleValue
        else { return nil }
        let origin = NSPoint(x: x, y: y)
        let rect = NSRect(origin: origin, size: size)
        // Accept only a position that is still (at least partly) on a
        // connected screen; clamp it fully inside that screen's visible area.
        for screen in NSScreen.screens {
            let visible = screen.visibleFrame
            if visible.intersects(rect) {
                let clampedX = min(
                    max(origin.x, visible.minX),
                    max(visible.minX, visible.maxX - size.width)
                )
                let clampedY = min(
                    max(origin.y, visible.minY),
                    max(visible.minY, visible.maxY - size.height)
                )
                return NSPoint(x: clampedX, y: clampedY)
            }
        }
        return nil
    }

    private func saveOrigin() {
        guard let path = ProcessInfo.processInfo.environment["PTT_POSITION_FILE"],
              !path.isEmpty
        else { return }
        let origin = window.frame.origin
        let payload: [String: Double] = ["x": Double(origin.x), "y": Double(origin.y)]
        guard let data = try? JSONSerialization.data(withJSONObject: payload) else { return }
        let url = URL(fileURLWithPath: path)
        try? FileManager.default.createDirectory(
            at: url.deletingLastPathComponent(),
            withIntermediateDirectories: true
        )
        try? data.write(to: url, options: .atomic)
    }

    func windowDidMove(_ notification: Notification) {
        saveWork?.cancel()
        let work = DispatchWorkItem { [weak self] in self?.saveOrigin() }
        saveWork = work
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.25, execute: work)
    }

    // MARK: - Button state

    private func pressed() {
        busyResetWork?.cancel()
        setState(.recording)
        print("down")
        fflush(stdout)
    }

    private func released() {
        print("up")
        fflush(stdout)
        setState(.busy)
        let work = DispatchWorkItem { [weak self] in self?.setState(.idle) }
        busyResetWork = work
        DispatchQueue.main.asyncAfter(deadline: .now() + 2.5, execute: work)
    }

    private func setState(_ state: PTTState) {
        busyResetWork?.cancel()
        let fontName = ProcessInfo.processInfo.environment["SUBTITLE_FONT"] ?? "Myanmar Sans Pro"
        let font = NSFont(name: fontName, size: 15)
            ?? NSFont.systemFont(ofSize: 15, weight: .semibold)
        let title: String
        let background: NSColor
        switch state {
        case .idle:
            title = "🎤 ဖိထားပြီး ပြောပါ"
            background = NSColor(calibratedRed: 0.20, green: 0.22, blue: 0.26, alpha: 0.95)
        case .recording:
            title = "● ဖမ်းနေတယ်… လွှတ်ရင် ပို့မယ်"
            background = NSColor.systemRed.withAlphaComponent(0.92)
        case .busy:
            title = "⏳ ဘာသာပြန်နေတယ်…"
            background = NSColor(calibratedRed: 0.15, green: 0.33, blue: 0.56, alpha: 0.95)
        }
        button.layer?.backgroundColor = background.cgColor
        let paragraph = NSMutableParagraphStyle()
        paragraph.alignment = .center
        button.attributedTitle = NSAttributedString(
            string: title,
            attributes: [
                .font: font,
                .foregroundColor: NSColor.white,
                .paragraphStyle: paragraph,
            ]
        )
    }
}

let application = NSApplication.shared
let delegate = AppDelegate()
application.delegate = delegate
application.setActivationPolicy(.accessory)
application.run()
