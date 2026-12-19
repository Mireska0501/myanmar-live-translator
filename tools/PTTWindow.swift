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

final class AppDelegate: NSObject, NSApplicationDelegate {
    private enum PTTState { case idle, recording, busy }

    private var window: NSPanel!
    private var container: DragView!
    private var button: PTTButton!
    private var busyResetWork: DispatchWorkItem?

    private let width: CGFloat = 244
    private let height: CGFloat = 56

    func applicationDidFinishLaunching(_ notification: Notification) {
        // Small overlay pinned to the top-right corner of the main screen.
        let screen = NSScreen.main?.visibleFrame
            ?? NSScreen.screens.first?.visibleFrame
            ?? NSRect(x: 0, y: 0, width: 1280, height: 800)
        let margin: CGFloat = 16
        let frame = NSRect(
            x: screen.maxX - width - margin,
            y: screen.maxY - height - margin,
            width: width,
            height: height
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
        window.isMovableByWindowBackground = true
        window.hidesOnDeactivate = false
        window.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .stationary]

        container = DragView(frame: NSRect(origin: .zero, size: frame.size))
        container.material = .hudWindow
        container.state = .active
        container.blendingMode = .behindWindow
        container.wantsLayer = true
        container.layer?.cornerRadius = 16
        container.layer?.masksToBounds = true

        button = PTTButton(frame: NSRect(x: 8, y: 8, width: width - 16, height: height - 16))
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
