import AppKit
import Foundation

/// Top bar of an overlay panel (like a window title bar): press and drag here
/// to move the panel anywhere on screen without starting a recording.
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
/// the Python side can gate the microphone for that exact span.
final class PTTButton: NSButton {
    var onDown: (() -> Void)?
    var onUp: (() -> Void)?

    override func mouseDown(with event: NSEvent) {
        onDown?()
        super.mouseDown(with: event)  // tracks the mouse until it is released
        onUp?()
    }
}

/// Panel that may become the key window (so its text field receives typing)
/// without activating the app — Chrome/OmeTV stays the active app.
final class KeyPanel: NSPanel {
    override var canBecomeKey: Bool { true }

    /// Handle the standard text-editing shortcuts (⌘A / ⌘C / ⌘V / ⌘X / ⌘Z)
    /// directly: this accessory helper has no active menu bar, so without
    /// this the field editor never receives them while the app stays
    /// inactive.  Returns false for everything else (normal typing etc.).
    override func performKeyEquivalent(with event: NSEvent) -> Bool {
        guard event.type == .keyDown,
              let chars = event.charactersIgnoringModifiers?.lowercased()
        else { return super.performKeyEquivalent(with: event) }
        let mods = event.modifierFlags.intersection([.command, .shift, .option, .control])
        let isCommand = mods == [.command] || mods == [.command, .shift]
        guard isCommand, firstResponder is NSTextView else {
            return super.performKeyEquivalent(with: event)
        }
        let selector: Selector?
        switch chars {
        case "a":
            selector = #selector(NSResponder.selectAll(_:))
        case "c":
            selector = #selector(NSText.copy(_:))
        case "v":
            selector = #selector(NSText.paste(_:))
        case "x":
            selector = #selector(NSText.cut(_:))
        case "z":
            selector = mods == [.command, .shift]
                ? Selector(("redo:"))
                : Selector(("undo:"))
        default:
            selector = nil
        }
        if let selector, NSApp.sendAction(selector, to: nil, from: self) {
            return true
        }
        return super.performKeyEquivalent(with: event)
    }
}

final class AppDelegate: NSObject, NSApplicationDelegate, NSWindowDelegate, NSTextFieldDelegate {
    private enum PTTState { case idle, recording, busy, robot }

    private var pttWindow: NSPanel?
    private var pttButton: PTTButton?
    private var pttState: PTTState = .idle
    private var busyResetWork: DispatchWorkItem?

    private var writeWindow: KeyPanel?
    private var writeField: NSTextField?
    private var writeToggle: NSButton?
    private var writeStatus: NSTextField?
    private var writeStatusWork: DispatchWorkItem?

    private var saveWork: [String: DispatchWorkItem] = [:]

    private let pttWidth: CGFloat = 244
    private let pttHeight: CGFloat = 68
    private let dragBarHeight: CGFloat = 20
    private let writeWidth: CGFloat = 300
    private let writeHeight: CGFloat = 92
    private let margin: CGFloat = 16

    /// PTT_MODE: "ptt" (default), "write" or "both".
    private var mode: String {
        (ProcessInfo.processInfo.environment["PTT_MODE"] ?? "ptt").lowercased()
    }
    private var wantsPTT: Bool { mode == "ptt" || mode == "both" }
    private var wantsWrite: Bool { mode == "write" || mode == "both" }
    private var fontName: String {
        ProcessInfo.processInfo.environment["SUBTITLE_FONT"] ?? "Myanmar Sans Pro"
    }
    private var pttPositionPath: String? {
        let path = ProcessInfo.processInfo.environment["PTT_POSITION_FILE"] ?? ""
        return path.isEmpty ? nil : path
    }
    /// My Robots mode: also ignore presses during the short "busy" state
    /// right after release (before Python reports the robot turn started).
    private var lockBusy: Bool {
        (ProcessInfo.processInfo.environment["PTT_LOCK_BUSY"] ?? "") == "1"
    }
    private var writePositionPath: String? {
        let path = ProcessInfo.processInfo.environment["WRITE_POSITION_FILE"] ?? ""
        return path.isEmpty ? nil : path
    }
    private var writeSettingsPath: String? {
        let path = ProcessInfo.processInfo.environment["WRITE_SETTINGS_FILE"] ?? ""
        return path.isEmpty ? nil : path
    }

    func applicationDidFinishLaunching(_ notification: Notification) {
        installMainMenu()
        if wantsPTT {
            let panel = makePTTWindow()
            pttWindow = panel
            panel.orderFrontRegardless()
        }
        if wantsWrite {
            let panel = makeWriteWindow()
            writeWindow = panel
            panel.orderFrontRegardless()
        }

        // State lines from Python ("idle" / "busy" / "ok" / "err" / "quit");
        // EOF closes the overlay (the session ended or the GUI closed the pipe).
        DispatchQueue.global(qos: .userInitiated).async {
            while let line = readLine(strippingNewline: true) {
                let cmd = line.trimmingCharacters(in: .whitespacesAndNewlines)
                DispatchQueue.main.async {
                    switch cmd {
                    case "idle":
                        self.setState(.idle)
                    case "busy":
                        self.setState(.busy)
                    case "robot":
                        // My Robots: stays busy until Python sends "idle"
                        // (the LLM may take longer than the 2.5 s PTT reset).
                        self.setState(.robot)
                    case "ok":
                        self.showWriteStatus("✓ ပို့ပြီး", color: .systemGreen, clearAfter: 1.8)
                    case "err":
                        self.showWriteStatus("⚠️ မပို့ရ", color: .systemOrange, clearAfter: 2.2)
                    case "quit":
                        NSApp.terminate(nil)
                    default:
                        break
                    }
                }
            }
            DispatchQueue.main.async {
                NSApp.terminate(nil)
            }
        }
    }

    // MARK: - Window construction

    /// Minimal menu bar with an Edit menu so the standard text shortcuts
    /// (⌘A/⌘C/⌘V/⌘X/⌘Z) are dispatched to the Write-to-talk field's editor
    /// (the helper runs as an accessory app without an active menu bar).
    private func installMainMenu() {
        let mainMenu = NSMenu()
        let appItem = NSMenuItem()
        mainMenu.addItem(appItem)
        let appMenu = NSMenu()
        appMenu.addItem(
            withTitle: "Quit",
            action: #selector(NSApplication.terminate(_:)),
            keyEquivalent: "q"
        )
        appItem.submenu = appMenu

        let editItem = NSMenuItem()
        mainMenu.addItem(editItem)
        let editMenu = NSMenu(title: "Edit")
        editMenu.addItem(
            withTitle: "Undo", action: Selector(("undo:")), keyEquivalent: "z"
        )
        let redo = editMenu.addItem(
            withTitle: "Redo", action: Selector(("redo:")), keyEquivalent: "z"
        )
        redo.keyEquivalentModifierMask = [.command, .shift]
        editMenu.addItem(.separator())
        editMenu.addItem(
            withTitle: "Cut", action: #selector(NSText.cut(_:)), keyEquivalent: "x"
        )
        editMenu.addItem(
            withTitle: "Copy", action: #selector(NSText.copy(_:)), keyEquivalent: "c"
        )
        editMenu.addItem(
            withTitle: "Paste", action: #selector(NSText.paste(_:)), keyEquivalent: "v"
        )
        editMenu.addItem(
            withTitle: "Select All",
            action: #selector(NSText.selectAll(_:)),
            keyEquivalent: "a"
        )
        editItem.submenu = editMenu
        NSApp.mainMenu = mainMenu
    }

    private func screenVisibleFrame() -> NSRect {
        NSScreen.main?.visibleFrame
            ?? NSScreen.screens.first?.visibleFrame
            ?? NSRect(x: 0, y: 0, width: 1280, height: 800)
    }

    private func defaultPTTOrigin(size: NSSize) -> NSPoint {
        let screen = screenVisibleFrame()
        return NSPoint(
            x: screen.maxX - size.width - margin,
            y: screen.maxY - size.height - margin
        )
    }

    private func defaultWriteOrigin(size: NSSize) -> NSPoint {
        let screen = screenVisibleFrame()
        // Below the default PTT position when both windows are shown.
        let below: CGFloat = wantsPTT ? (pttHeight + 10) : 0
        return NSPoint(
            x: screen.maxX - size.width - margin,
            y: screen.maxY - size.height - margin - below
        )
    }

    private func makePanel(frame: NSRect) -> NSPanel {
        let panel = NSPanel(
            contentRect: frame,
            styleMask: [.borderless, .nonactivatingPanel],
            backing: .buffered,
            defer: false
        )
        panel.level = .floating
        panel.isOpaque = false
        panel.backgroundColor = .clear
        panel.hasShadow = true
        panel.ignoresMouseEvents = false
        panel.isMovable = true
        panel.isMovableByWindowBackground = true
        panel.hidesOnDeactivate = false
        panel.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .stationary]
        panel.delegate = self
        return panel
    }

    private func makeContainer(size: NSSize, radius: CGFloat) -> NSVisualEffectView {
        let container = NSVisualEffectView(frame: NSRect(origin: .zero, size: size))
        container.material = .hudWindow
        container.state = .active
        container.blendingMode = .behindWindow
        container.wantsLayer = true
        container.layer?.cornerRadius = radius
        container.layer?.masksToBounds = true
        return container
    }

    private func makePTTWindow() -> NSPanel {
        let size = NSSize(width: pttWidth, height: pttHeight)
        let frame = NSRect(
            origin: savedOrigin(path: pttPositionPath, size: size)
                ?? defaultPTTOrigin(size: size),
            size: size
        )
        let panel = makePanel(frame: frame)
        let container = makeContainer(size: size, radius: 16)

        // Top bar: press & drag here to move the window (does not record).
        let dragBar = DragBar(
            frame: NSRect(
                x: 0,
                y: pttHeight - dragBarHeight,
                width: pttWidth,
                height: dragBarHeight
            )
        )
        dragBar.toolTip = "ဆွဲရွှေ့ရန် — drag to move"
        container.addSubview(dragBar)

        let button = PTTButton(
            frame: NSRect(x: 8, y: 8, width: pttWidth - 16, height: pttHeight - dragBarHeight - 8)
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
        panel.contentView = container

        pttButton = button
        setState(.idle)
        return panel
    }

    private func savedTranslate() -> Bool {
        guard let path = writeSettingsPath,
              let data = FileManager.default.contents(atPath: path),
              let object = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
              let value = object["translate"] as? Bool
        else { return true }
        return value
    }

    private func saveTranslate(_ translate: Bool) {
        guard let path = writeSettingsPath else { return }
        let payload: [String: Bool] = ["translate": translate]
        guard let data = try? JSONSerialization.data(withJSONObject: payload) else { return }
        let url = URL(fileURLWithPath: path)
        try? FileManager.default.createDirectory(
            at: url.deletingLastPathComponent(),
            withIntermediateDirectories: true
        )
        try? data.write(to: url, options: .atomic)
    }

    private func makeWriteWindow() -> KeyPanel {
        let size = NSSize(width: writeWidth, height: writeHeight)
        let frame = NSRect(
            origin: savedOrigin(path: writePositionPath, size: size)
                ?? defaultWriteOrigin(size: size),
            size: size
        )
        let panel = KeyPanel(
            contentRect: frame,
            styleMask: [.borderless, .nonactivatingPanel],
            backing: .buffered,
            defer: false
        )
        panel.level = .floating
        panel.isOpaque = false
        panel.backgroundColor = .clear
        panel.hasShadow = true
        panel.ignoresMouseEvents = false
        panel.isMovable = true
        panel.isMovableByWindowBackground = true
        panel.hidesOnDeactivate = false
        panel.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .stationary]
        panel.appearance = NSAppearance(named: .darkAqua)
        panel.delegate = self

        let container = makeContainer(size: size, radius: 14)

        // Top bar: press & drag here to move the window (does not focus the field).
        let dragBar = DragBar(
            frame: NSRect(
                x: 0,
                y: writeHeight - dragBarHeight,
                width: writeWidth,
                height: dragBarHeight
            )
        )
        dragBar.toolTip = "ဆွဲရွှေ့ရန် — drag to move"
        container.addSubview(dragBar)

        let field = NSTextField(
            frame: NSRect(
                x: 8,
                y: writeHeight - dragBarHeight - 6 - 26,
                width: writeWidth - 16,
                height: 26
            )
        )
        field.placeholderString = "စာသားရိုက်ပါ… (Enter = ပို့)"
        field.font = NSFont(name: fontName, size: 14) ?? NSFont.systemFont(ofSize: 14)
        field.isEditable = true
        field.isSelectable = true
        field.isBezeled = true
        field.bezelStyle = .roundedBezel
        field.focusRingType = .none
        field.usesSingleLineMode = true
        field.cell?.wraps = false
        field.cell?.isScrollable = true
        field.delegate = self
        field.toolTip = "Enter = ပို့ · Esc = focus လွှတ်"
        container.addSubview(field)

        let toggle = NSButton(
            checkboxWithTitle: "ဘာသာပြန်",
            target: self,
            action: #selector(toggleChanged(_:))
        )
        toggle.frame = NSRect(x: 8, y: 10, width: 150, height: 22)
        toggle.font = NSFont(name: fontName, size: 13) ?? NSFont.systemFont(ofSize: 13)
        toggle.state = savedTranslate() ? .on : .off
        toggle.toolTip = "ON = ဘာသာပြန်ပြီးဖတ် · OFF = ရိုက်တာကို တိုက်ရိုက်ဖတ်"
        container.addSubview(toggle)

        let status = NSTextField(labelWithString: "")
        status.frame = NSRect(x: writeWidth - 8 - 140, y: 10, width: 140, height: 22)
        status.alignment = .right
        status.font = NSFont(name: fontName, size: 12)
            ?? NSFont.systemFont(ofSize: 12, weight: .medium)
        status.textColor = .white
        status.lineBreakMode = .byTruncatingHead
        container.addSubview(status)

        panel.contentView = container
        writeField = field
        writeToggle = toggle
        writeStatus = status
        return panel
    }

    // MARK: - Position persistence (JSON {"x","y"}, Cocoa coordinates)

    private func savedOrigin(path: String?, size: NSSize) -> NSPoint? {
        guard let path, !path.isEmpty,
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

    private func saveOrigin(window: NSWindow, path: String?) {
        guard let path, !path.isEmpty else { return }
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
        guard let moved = notification.object as? NSWindow else { return }
        let path: String?
        let key: String
        if let ptt = pttWindow, moved === ptt {
            path = pttPositionPath
            key = "ptt"
        } else if let write = writeWindow, moved === write {
            path = writePositionPath
            key = "write"
        } else {
            return
        }
        saveWork[key]?.cancel()
        let work = DispatchWorkItem { [weak self] in
            self?.saveOrigin(window: moved, path: path)
        }
        saveWork[key] = work
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.25, execute: work)
    }

    // MARK: - Push-to-talk button state

    private func pressed() {
        // While the robot is answering (or a turn is being translated) the
        // button ignores presses: the mic must stay closed (no echo).
        if pttState == .robot || (lockBusy && pttState == .busy) { return }
        busyResetWork?.cancel()
        setState(.recording)
        print("down")
        fflush(stdout)
    }

    private func released() {
        guard pttState == .recording else { return }
        print("up")
        fflush(stdout)
        setState(.busy)
        let work = DispatchWorkItem { [weak self] in self?.setState(.idle) }
        busyResetWork = work
        DispatchQueue.main.asyncAfter(deadline: .now() + 2.5, execute: work)
    }

    private func setState(_ state: PTTState) {
        pttState = state
        guard let button = pttButton else { return }
        busyResetWork?.cancel()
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
        case .robot:
            title = "🤖 ဖြေနေတယ်… ခဏစောင့်ပါ"
            background = NSColor(calibratedRed: 0.33, green: 0.24, blue: 0.55, alpha: 0.95)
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

    // MARK: - Write-to-talk window

    @objc private func toggleChanged(_ sender: NSButton) {
        saveTranslate(sender.state == .on)
    }

    private func showWriteStatus(_ text: String, color: NSColor, clearAfter: Double) {
        writeStatusWork?.cancel()
        writeStatus?.stringValue = text
        writeStatus?.textColor = color
        guard clearAfter > 0 else { return }
        let work = DispatchWorkItem { [weak self] in
            self?.writeStatus?.stringValue = ""
        }
        writeStatusWork = work
        DispatchQueue.main.asyncAfter(deadline: .now() + clearAfter, execute: work)
    }

    private func sendTyped() {
        guard let field = writeField else { return }
        let text = field.stringValue
            .replacingOccurrences(of: "\t", with: " ")
            .replacingOccurrences(of: "\n", with: " ")
            .replacingOccurrences(of: "\r", with: " ")
            .trimmingCharacters(in: .whitespacesAndNewlines)
        if text.isEmpty { return }
        let translate = (writeToggle?.state == .on) ? "1" : "0"
        print("say\t\(translate)\t\(text)")
        fflush(stdout)
        field.stringValue = ""
        // Fallback in case Python never answers (e.g. the session is stopping).
        showWriteStatus("⏳ …", color: .white, clearAfter: 3.0)
    }

    // NSTextFieldDelegate: Enter sends, Esc releases the keyboard focus.
    func control(
        _ control: NSControl,
        textView: NSTextView,
        doCommandBy commandSelector: Selector
    ) -> Bool {
        if commandSelector == #selector(NSResponder.insertNewline(_:)) {
            // Let the input method finish its composition first (Burmese/Thai IME).
            if textView.hasMarkedText() { return false }
            sendTyped()
            return true
        }
        if commandSelector == #selector(NSResponder.cancelOperation(_:)) {
            writeWindow?.makeFirstResponder(nil)
            writeWindow?.resignKey()
            return true
        }
        return false
    }
}

let application = NSApplication.shared
let delegate = AppDelegate()
application.delegate = delegate
application.setActivationPolicy(.accessory)
application.run()
