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

final class AppDelegate: NSObject, NSApplicationDelegate {
    private var window: NSWindow!
    private var englishLabel: NSTextField!
    private var burmeseLabel: NSTextField!

    func applicationDidFinishLaunching(_ notification: Notification) {
        let width: CGFloat = 960
        let height: CGFloat = 190
        let frame = NSRect(x: 120, y: 120, width: width, height: height)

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

        let container = DragView(frame: frame)
        container.material = .hudWindow
        container.state = .active
        container.blendingMode = .behindWindow
        container.wantsLayer = true
        container.layer?.cornerRadius = 18
        container.layer?.masksToBounds = true

        englishLabel = NSTextField(labelWithString: "")
        englishLabel.frame = NSRect(x: 28, y: height - 54, width: width - 56, height: 26)
        englishLabel.font = NSFont.systemFont(ofSize: 15, weight: .regular)
        englishLabel.textColor = NSColor.lightGray
        englishLabel.alignment = .center
        englishLabel.lineBreakMode = .byTruncatingTail
        englishLabel.isSelectable = false

        burmeseLabel = NSTextField(labelWithString: "")
        burmeseLabel.frame = NSRect(x: 28, y: 26, width: width - 56, height: 104)
        let fontName = ProcessInfo.processInfo.environment["SUBTITLE_FONT"] ?? "Myanmar Sans Pro"
        burmeseLabel.font = NSFont(name: fontName, size: 32) ?? NSFont.systemFont(ofSize: 32)
        burmeseLabel.textColor = .white
        burmeseLabel.alignment = .center
        burmeseLabel.cell?.wraps = true
        burmeseLabel.cell?.isScrollable = false
        burmeseLabel.maximumNumberOfLines = 3
        burmeseLabel.isSelectable = false

        container.addSubview(englishLabel)
        container.addSubview(burmeseLabel)
        window.contentView = container
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)

        DispatchQueue.global(qos: .userInitiated).async {
            while let line = readLine(strippingNewline: true) {
                let parts = line.split(separator: "\t", maxSplits: 1, omittingEmptySubsequences: false)
                let english = parts.isEmpty ? "" : String(parts[0])
                let burmese = parts.count > 1 ? String(parts[1]) : ""
                DispatchQueue.main.async {
                    self.englishLabel.stringValue = english
                    self.burmeseLabel.stringValue = burmese
                    self.window.orderFrontRegardless()
                }
            }
            DispatchQueue.main.async {
                NSApp.terminate(nil)
            }
        }
    }
}

let application = NSApplication.shared
let delegate = AppDelegate()
application.delegate = delegate
application.setActivationPolicy(.accessory)
application.run()
