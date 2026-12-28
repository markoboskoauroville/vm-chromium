// Chromium Virtual Machine (Mantra): the Mac's window onto chromium-vm (Oracle Cloud, Tailscale 100.102.86.30).
// The VM's screen (RFB, RFB.swift), the clipboard shared both ways and files dropped on the window go to the VM
// (vm-agent, Agent.swift), and a remote door on 127.0.0.1 (MANTRA_MANIFEST remote-door.md, Door.swift).
// Marko, 2.11.2026: "let's build the Swift viewer for the Chromium virtual machine ... clipboard and drag-and-drop".
import AppKit
import Security

let VERSION = 46
let APP_NAME = "Remote Viewing (Mantra)"
let VNC_HOST = Agent.host, VNC_PORT = 5901

/// v21: the green button and a double-click on the title bar zoom the classic way (fill the screen's visible frame and back),
/// never full screen
final class VMWindow: NSWindow {
    var onZoom: (() -> Void)?
    override func zoom(_ sender: Any?) { onZoom?() }
    override func performZoom(_ sender: Any?) { onZoom?() }
}

@main
final class App: NSObject, NSApplicationDelegate, RFBDelegate, NSWindowDelegate {
    static func main() {
        if CommandLine.arguments.contains("--print-bar-colour") { print(BarMark.drawnColour()); exit(0) }
        let a = NSApplication.shared; let d = App(); a.delegate = d; a.run()
    }

    var window: VMWindow!
    var frameBeforeZoom: NSRect?
    let screen = ScreenView(frame: NSRect(x: 0, y: 0, width: 1280, height: 800))
    var overlay: SettingsOverlay!
    // the keys held for the Mac (never sent to the VM): F1 Speechify, F2 Voice to Text (Marko, 2.11.2026)
    // F2 (Voice to Text, a Carbon hotkey) is pressed again into the Mac while the viewer suspends the hotkeys; F1
    // (Speechify) also hears keys through its own event tap, so it already got the real press: pressing it again toggled
    // its dictation straight off (test 2.11.2026). For F1 the viewer only keeps the key from the VM.
    static let pressAgain: Set<UInt16> = [120]
    static var heldKeys: Set<UInt16> {
        get { Set((UserDefaults.standard.array(forKey: "heldKeys") as? [Int] ?? [122, 120]).map { UInt16($0) }) }
        set { UserDefaults.standard.set(newValue.map { Int($0) }, forKey: "heldKeys") }
    }
    let agent = Agent()
    var rfb: RFB?
    var connected = false
    var resizeTimer: Timer?
    var lastPushedChange = NSPasteboard.general.changeCount
    var lastClipText = ""
    var door: Door?
    var peersMenu: PeersMenu?
    // v6 (Marko, 2.11.2026): "I don't need anything from the top bar ... in the upper left corner one setting button":
    // no title bar, no button bar; the gear (Settings.swift) floats over the picture's top-left corner
    var downloadsTimer: Timer?
    var fetching = false
    static let downloadsFolder = URL(fileURLWithPath: NSHomeDirectory() + "/Downloads/Chromium Downloads")

    func applicationDidFinishLaunching(_ n: Notification) {
        NSApp.setActivationPolicy(.regular)
        buildMenu()
        buildWindow()
        door = Door(app: self)
        peersMenu = PeersMenu(app: self)   // v34: the Tailscale machines in the menu bar
        // v39: Share this Mac (VNC), the app's own RFB server on :5901 (VNCServer.swift), back on if it was on
        VNCServer.shared.onChange = { [weak self] in self?.peersMenu?.rebuild(); self?.overlay.refreshShare() }
        if Share.on { VNCServer.shared.start() }
        try? FileManager.default.createDirectory(at: App.downloadsFolder, withIntermediateDirectories: true)
        // Since 2.11.2026 downloads go to Google Drive only and are deleted from the VM; nothing comes to the Mac by
        // itself (Marko: "don't transfer anything to my computer ... We are saving the SIM"). fetch_downloads on the
        // door still brings them when asked.
        connect()
        NSApp.activate(ignoringOtherApps: true)
        Updater.checkAtStart()   // v31 (Marko, 14.11.2026): a newer release is downloaded, then he is asked
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ s: NSApplication) -> Bool { false }
    func applicationShouldHandleReopen(_ s: NSApplication, hasVisibleWindows: Bool) -> Bool {
        window.makeKeyAndOrderFront(nil); return true
    }
    // v5 (Marko, 2.11.2026): ⌘Tab switches the VM's screens and ⌃⌥ + key snaps its windows like Rectangle. macOS
    // takes ⌘Tab (and Rectangle on the Mac takes ⌃⌥←…) before any app sees them, so while this app is the active one
    // the Mac's global hotkeys are suspended (CGSSetGlobalHotKeyOperatingMode: per connection, the WindowServer
    // gives them back when the app resigns, quits or dies). Mac-wide ⌘Tab/Spotlight work again as soon as another
    // app is in front.
    func applicationDidBecomeActive(_ n: Notification) { RectangleKeys.load(); HotKeys.capture(true); pushClipboard {}; overlay.refreshShare() }
    func applicationDidResignActive(_ n: Notification) { HotKeys.capture(false); screen.releaseAll() }
    func applicationWillTerminate(_ n: Notification) { HotKeys.capture(false); screen.showMacCursor() }

    // MARK: window

    func buildMenu() {
        let main = NSMenu()
        let appItem = NSMenuItem(); main.addItem(appItem)
        let m = NSMenu()
        m.addItem(withTitle: "Hide \(APP_NAME)", action: #selector(NSApplication.hide(_:)), keyEquivalent: "h")
        m.addItem(withTitle: "Quit \(APP_NAME)", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        appItem.submenu = m
        // v12 (Marko, 5.11.2026: "Why can't I paste a simple password?"): an Edit menu, without it ⌘V/⌘C/⌘A do nothing in
        // the gear's fields. The VM picture still takes ⌘V first (ScreenView.performKeyEquivalent), so the VM keeps it.
        let editItem = NSMenuItem(); main.addItem(editItem)
        let ed = NSMenu(title: "Edit")
        ed.addItem(withTitle: "Cut", action: #selector(NSText.cut(_:)), keyEquivalent: "x")
        ed.addItem(withTitle: "Copy", action: #selector(NSText.copy(_:)), keyEquivalent: "c")
        ed.addItem(withTitle: "Paste", action: #selector(NSText.paste(_:)), keyEquivalent: "v")
        ed.addItem(withTitle: "Select All", action: #selector(NSText.selectAll(_:)), keyEquivalent: "a")
        editItem.submenu = ed
        let viewItem = NSMenuItem(); main.addItem(viewItem)
        let v = NSMenu(title: "View")
        let fs = v.addItem(withTitle: "Full Screen", action: #selector(toggleFull), keyEquivalent: "f"); fs.target = self
        fs.keyEquivalentModifierMask = [.command, .control]
        let wm = NSMenuItem(); main.addItem(wm)
        let wmenu = NSMenu(title: "Window")
        wmenu.addItem(withTitle: "Minimize", action: #selector(NSWindow.performMiniaturize(_:)), keyEquivalent: "w")   // ⌘W (v23)
        let z = wmenu.addItem(withTitle: "Zoom", action: #selector(zoomClicked), keyEquivalent: ""); z.target = self
        wm.submenu = wmenu; NSApp.windowsMenu = wmenu
        v.addItem(withTitle: "Reconnect", action: #selector(reconnect), keyEquivalent: "")
        viewItem.submenu = v
        NSApp.mainMenu = main
    }

    func button(_ title: String, _ action: Selector) -> NSButton {
        let b = NSButton(title: title, target: self, action: action)
        b.bezelStyle = .recessed; b.isBordered = false
        b.font = .systemFont(ofSize: 12, weight: .semibold)
        b.contentTintColor = .secondaryLabelColor
        b.setAccessibilityLabel(title)
        return b
    }

    func buildWindow() {
        // v21 (Marko, 5.11.2026: "add at the top of the window a normal Mac OS thing ... close, minimize, maximize without
        // taking over the desktop"): a normal title bar again, the picture below it; green = classic zoom, not full screen
        window = VMWindow(contentRect: NSRect(x: 0, y: 0, width: 1280, height: 830),
                          styleMask: [.titled, .closable, .miniaturizable, .resizable], backing: .buffered, defer: false)
        window.acceptsMouseMovedEvents = true
        window.title = APP_NAME
        window.minSize = NSSize(width: 480, height: 360)
        window.collectionBehavior = [.fullScreenNone]
        window.onZoom = { [weak self] in self?.zoomClassic() }
        window.delegate = self
        window.setFrameAutosaveName("ChromiumVMWindow")

        // the picture fills the whole window; the bar floats over its top edge, below the (transparent) title bar
        let root = NSView()
        window.contentView = root
        screen.translatesAutoresizingMaskIntoConstraints = false
        root.addSubview(screen)
        NSLayoutConstraint.activate([screen.leadingAnchor.constraint(equalTo: root.leadingAnchor),
                                     screen.trailingAnchor.constraint(equalTo: root.trailingAnchor),
                                     screen.topAnchor.constraint(equalTo: root.topAnchor),
                                     screen.bottomAnchor.constraint(equalTo: root.bottomAnchor)])
        overlay = SettingsOverlay(app: self)
        root.addSubview(overlay)
        NSLayoutConstraint.activate([overlay.leadingAnchor.constraint(equalTo: root.leadingAnchor),
                                     overlay.topAnchor.constraint(equalTo: root.topAnchor),
                                     overlay.trailingAnchor.constraint(equalTo: root.trailingAnchor),
                                     overlay.bottomAnchor.constraint(equalTo: root.bottomAnchor)])
        screen.heldForMac = App.heldKeys
        screen.onMacKey = { [weak self] code in self?.passToMac(code) }
        screen.onRectangleKey = { [weak self] e in self?.passRectangle(e) }
        screen.isOverControls = { [weak self] p in
            guard let o = self?.overlay else { return false }
            return o.hitTest(o.superview!.convert(p, from: nil)) != nil }
        screen.onClick = { [weak self] in self?.overlay.close() }
        screen.onWake = { [weak self] in self?.saverWoke() }
        screen.onTypeText = { [weak self] text in self?.typeOnVM(text) }
        screen.onDropFiles = { [weak self] in self?.upload($0) }
        screen.beforePaste = { [weak self] go in self?.pushClipboard(go) ?? go() }
        window.center()
        window.makeKeyAndOrderFront(nil)
        window.makeFirstResponder(screen)
        wireZoomButton()
    }

    /// the green button: enabled (a window without .resizable greys it out) and pointed at the classic zoom
    func wireZoomButton() {
        guard let b = window.standardWindowButton(.zoomButton) else { return }
        b.isEnabled = true; b.target = self; b.action = #selector(zoomClicked)
        b.setAccessibilityLabel("ZOOM")
    }
    @objc func zoomClicked() { zoomClassic() }

    /// fill the visible frame of the window's screen (menu bar and Dock stay), or go back to the size before
    func zoomClassic() {
        guard !window.styleMask.contains(.fullScreen), let vis = (window.screen ?? NSScreen.main)?.visibleFrame else { return }
        if let back = frameBeforeZoom, window.frame.equalTo(vis) || abs(window.frame.width - vis.width) < 2 && abs(window.frame.height - vis.height) < 2 {
            frameBeforeZoom = nil; window.setFrame(back, display: true, animate: true)
        } else {
            frameBeforeZoom = window.frame; window.setFrame(vis, display: true, animate: true)
        }
    }
    /// v22: macOS greys the green button out on a window without .resizable, so the window is resizable again, but a drag
    /// on its edges or corners changes nothing (v18 rule): only the bottom-left grip (setFrame) and the zoom change its size
    func windowWillResize(_ sender: NSWindow, to size: NSSize) -> NSSize {
        sender.inLiveResize && !sender.styleMask.contains(.fullScreen) ? sender.frame.size : size
    }

    /// A key held for the Mac (F1, F2) was pressed in the viewer. While the viewer is in front the Mac's global hotkeys
    /// are suspended (HotKeys.swift, for ⌘Tab on the VM), so Speechify and Voice to Text never saw it: give the hotkeys
    /// back for a moment, press the same key again into the Mac's own key stream, and take them again.
    func passToMac(_ code: UInt16) {
        guard CGPreflightPostEventAccess() else {
            overlay.refreshKeys()
            flash("F-key held for the Mac: allow \(APP_NAME) in Accessibility (PERMISSIONS)"); return
        }
        guard App.pressAgain.contains(code) else { return }
        HotKeys.capture(false)
        let src = CGEventSource(stateID: .hidSystemState)
        for down in [true, false] {
            let e = CGEvent(keyboardEventSource: src, virtualKey: CGKeyCode(code), keyDown: down)
            e?.setIntegerValueField(.eventSourceUserData, value: ScreenView.ownMark)
            e?.post(tap: .cghidEventTap)
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.25) { if NSApp.isActive { HotKeys.capture(true) } }
    }

    /// v24: a Rectangle shortcut pressed in the viewer: the Mac's hotkeys on for a moment, the same combination pressed
    /// again into the Mac's key stream, so Rectangle (a global hotkey) gets it and moves this window
    func passRectangle(_ e: NSEvent) {
        guard CGPreflightPostEventAccess() else {
            overlay.refreshKeys(); flash("Rectangle keys: allow \(APP_NAME) in Accessibility (PERMISSIONS)"); return
        }
        HotKeys.capture(false)
        let src = CGEventSource(stateID: .hidSystemState)
        var flags = CGEventFlags()
        let m = e.modifierFlags
        if m.contains(.control) { flags.insert(.maskControl) }
        if m.contains(.option) { flags.insert(.maskAlternate) }
        if m.contains(.command) { flags.insert(.maskCommand) }
        if m.contains(.shift) { flags.insert(.maskShift) }
        for down in [true, false] {
            let k = CGEvent(keyboardEventSource: src, virtualKey: CGKeyCode(e.keyCode), keyDown: down)
            k?.flags = flags
            k?.setIntegerValueField(.eventSourceUserData, value: ScreenView.ownMark)
            k?.post(tap: .cghidEventTap)
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.25) { if NSApp.isActive { HotKeys.capture(true) } }
    }

    @objc func reconnect() { rfb?.close(); rfb = nil; connected = false; connect() }

    /// v39: Share this Mac (VNC) on or off; remembered, so it comes back on at the next start
    func setShare(_ on: Bool) {
        Share.on = on
        if on { _ = Share.password; VNCServer.shared.start() } else { VNCServer.shared.stop() }
        peersMenu?.rebuild(); overlay.refreshShare(); overlay.refreshKeys()
    }

    // v18 (Marko, 5.11.2026: "the right gripper is still resizing. You need to limit the right gripper to only move"): macOS's
    // own edge and corner resizing took the bottom-right corner, so the window is not .resizable any more; only the
    // bottom-left grip resizes it (Grips.swift). Full screen needs .resizable: it is lent for full screen and taken back.
    @objc func toggleFull() {
        if !window.styleMask.contains(.fullScreen) { window.collectionBehavior = [.fullScreenPrimary] }
        window.toggleFullScreen(nil)
    }
    func windowDidExitFullScreen(_ n: Notification) {
        window.collectionBehavior = [.fullScreenNone]; wireZoomButton(); showGrips(true)
    }
    func windowDidFailToEnterFullScreen(_ w: NSWindow) {
        window.collectionBehavior = [.fullScreenNone]; wireZoomButton()
    }
    func windowWillEnterFullScreen(_ n: Notification) { showGrips(false) }
    /// the move and resize corners (Grips.swift) mean nothing in full screen
    func showGrips(_ on: Bool) { overlay.moveGrip.isHidden = !on; overlay.resizeGrip.isHidden = !on }
    func windowDidResignKey(_ n: Notification) { screen.releaseAll() }
    func windowDidMiniaturize(_ n: Notification) { screen.showMacCursor() }
    func windowDidResize(_ n: Notification) { scheduleResize() }

    // MARK: the connection

    // v13 (Marko, 5.11.2026: "this password is only read from this setting dialog, not connected to any text file on my
    // computer"): the password is typed under the gear (LOGIN) and kept in the Mac's Keychain, nothing else
    static let keychainService = "community.auroville.chromiumvm.vnc"
    var password: String? {
        let q: [String: Any] = [kSecClass as String: kSecClassGenericPassword, kSecAttrService as String: App.keychainService,
                                kSecReturnData as String: true, kSecMatchLimit as String: kSecMatchLimitOne]
        var out: AnyObject?
        guard SecItemCopyMatching(q as CFDictionary, &out) == errSecSuccess, let d = out as? Data else { return nil }
        return String(data: d, encoding: .utf8)
    }
    static var username: String {
        get { UserDefaults.standard.string(forKey: "vmUser") ?? "ubuntu" }
        set { UserDefaults.standard.set(newValue, forKey: "vmUser") }
    }
    func savePassword(_ pw: String) {
        let q: [String: Any] = [kSecClass as String: kSecClassGenericPassword, kSecAttrService as String: App.keychainService]
        SecItemDelete(q as CFDictionary)
        var add = q; add[kSecValueData as String] = Data(pw.utf8); add[kSecAttrAccount as String] = App.username
        SecItemAdd(add as CFDictionary, nil)
    }

    func connect() {
        let pw: String
        if Target.isVM {
            guard let p = password, !p.isEmpty else {
                setStatus("no password yet: enter it under the gear, LOGIN", .systemOrange)
                overlay.openLogin(); return
            }
            pw = p
        } else {
            pw = Target.peerPassword   // v34: another machine: ~/Downloads/API/vnc-<name>.txt, may be empty
        }
        setStatus("connecting to \(Target.name)…", .secondaryLabelColor, tip: false)
        screen.clearPicture()   // v36: never the previous machine's last frame
        let r = RFB(); r.delegate = self; rfb = r; screen.rfb = r
        r.viewOnly = Target.isSelf   // v42: this Mac's own server: a picture only, never input looping into the Mac
        r.connect(host: Target.host, port: Target.port, password: pw, user: Target.isVM ? "" : Target.peerUser)
    }

    func rfbConnected(name: String, width: Int, height: Int) {
        connected = true
        setStatus("● \(Target.isVM ? "CHROMIUM VM" : Target.name.uppercased())  \(Target.host)", .systemGreen, tip: false)
        if overlay.tip.textColor == .systemOrange { overlay.setTip("") }   // v38: an old failure note never outlives a good connection
        window.makeFirstResponder(screen)
        startSaver()
        scheduleResize(delay: 0.2)
        pushClipboard {}
    }

    // MARK: bandwidth saver (v30)
    /// seconds without a click, key, scroll or pointer move before the picture freezes; 0 = off. Default 60.
    var saverIdle: Int {
        get { UserDefaults.standard.object(forKey: "saverIdle") as? Int ?? 60 }
        set { UserDefaults.standard.set(newValue, forKey: "saverIdle") }
    }
    var saverTimer: Timer?
    func startSaver() {
        saverTimer?.invalidate()
        saverTimer = Timer.scheduledTimer(withTimeInterval: 2, repeats: true) { [weak self] _ in self?.saverTick() }
    }
    func saverTick() {
        guard connected, let rfb, saverIdle > 0, !rfb.isFrozen else { return }
        if Date().timeIntervalSince(rfb.lastInput) >= Double(saverIdle) { freezeNow() }
    }
    func freezeNow() {
        guard let rfb else { return }
        rfb.freeze(); screen.showFrozen(true)       // the small snowflake top left is the only sign
    }
    func saverWoke() { screen.showFrozen(false) }

    func rfbFrame() { screen.refresh() }
    func rfbResized(width: Int, height: Int) { screen.refresh() }

    func rfbClosed(reason: String) {
        connected = false; screen.showFrozen(false)
        if !Target.isVM {   // v36: another machine: the picture is cleared, a plain sentence, no retry loop, no VM login
            screen.clearPicture()
            if reason.hasPrefix(RFB.notSharing) {   // v44: nothing answers on that port
                let who = Target.displayName
                setStatus(Target.os == "android"
                    ? "\(who) is not sharing: open Mantra Remote Viewing on the phone and turn on SHARE THIS PHONE"
                    : "\(who) is not sharing (nothing answers on port \(Target.port)): turn its screen sharing on", .systemOrange)
                return
            }
            if reason == RFB.needsUser {   // v44: a Mac that offers only its Apple login: now, and only now, the user name
                Target.askUser = true
                setStatus("\(Target.displayName) is a Mac that asks for its user name: enter it and the password under the gear", .systemOrange)
                overlay.openLogin(); return
            }
            if reason.hasPrefix("VNC password refused") {
                let why = reason.dropFirst("VNC password refused".count).trimmingCharacters(in: CharacterSet(charactersIn: ": "))
                if why.contains("Screen Recording") {   // v40: the other Mac has not allowed its picture yet: no login to fix
                    setStatus("\(Target.name): \(why)", .systemOrange); return
                }
                // v39: a refused login: the login of that machine opens under the gear
                setStatus("\(Target.displayName): wrong password\(why.isEmpty || why == "wrong password" ? "" : " (\(why))") · enter it under the gear", .systemOrange)
                overlay.openLogin(); return
            }
            setStatus("\(Target.name) \(Target.host):\(Target.port): \(reason). No VNC server there; choose another machine in the menu bar.", .systemOrange)
            return
        }
        if reason.hasPrefix("VNC password refused") {   // v36: only a wrong VNC password (not "Connection refused")   // a wrong password: no retry loop, the login opens under the gear
            setStatus("password refused: enter it under the gear, LOGIN", .systemOrange); overlay.openLogin(); return
        }
        let tail = " (is Tailscale on?)"
        setStatus("not connected: \(reason.replacingOccurrences(of: RFB.notSharing, with: ""))\(tail) · trying again", .systemOrange)
        DispatchQueue.main.asyncAfter(deadline: .now() + 3) { [weak self] in
            guard let self, !self.connected else { return }
            self.connect()
        }
    }

    /// v19 (Marko, 5.11.2026: "under setting menu please give me remote session screen resolution options based on
    /// available remote hardware settings"): the VM's screen size is either FOLLOW WINDOW (empty, the default: the VM
    /// takes the window's size in points) or one of the sizes its display offers (vm-agent screen_modes), "WxH".
    static var fixedSize: String {
        get { UserDefaults.standard.string(forKey: "vmScreenSize") ?? "" }
        set { UserDefaults.standard.set(newValue, forKey: "vmScreenSize") }
    }
    func setScreenSize(_ wh: String) { App.fixedSize = wh; scheduleResize(delay: 0.05) }

    /// The VM follows the window (its size in points; Chrome at 96 dpi looks like the Mac's own size), or the fixed size.
    func scheduleResize(delay: TimeInterval = 0.35) {
        resizeTimer?.invalidate()
        resizeTimer = Timer.scheduledTimer(withTimeInterval: delay, repeats: false) { [weak self] _ in
            guard let self, let rfb = self.rfb, self.connected else { return }
            var w: Int, h: Int
            let parts = App.fixedSize.split(separator: "x").compactMap { Int($0) }
            if parts.count == 2 { w = parts[0]; h = parts[1] }
            else { let s = self.screen.bounds.size; w = Int(s.width) & ~1; h = Int(s.height) & ~1 }
            if w != rfb.width || h != rfb.height { rfb.setDesktopSize(w, h) }
        }
    }

    // MARK: the clipboard, both ways (UTF-8 through vm-agent)

    /// Mac → VM: the Mac clipboard, if it changed since the last push. Then `then`.
    func pushClipboard(_ then: @escaping () -> Void) {
        let pb = NSPasteboard.general
        guard pb.changeCount != lastPushedChange, let text = pb.string(forType: .string) else { return then() }
        lastPushedChange = pb.changeCount
        guard text != lastClipText else { return then() }
        lastClipText = text
        agent.clipSet(text) { _ in then() }
    }

    /// VM → Mac: the VM said its clipboard changed; fetch the text.
    func rfbClipboardChanged() {
        agent.clipGet { [weak self] text in
            guard let self, let text, !text.isEmpty, text != self.lastClipText else { return }
            self.lastClipText = text
            let pb = NSPasteboard.general
            pb.clearContents(); pb.setString(text, forType: .string)
            self.lastPushedChange = pb.changeCount
            self.flash("copied on the VM: \(text.count) characters on the Mac clipboard")
        }
    }

    // MARK: Chromium Downloads: every finished download on the VM lands in ~/Downloads/Chromium Downloads
    // (Marko, 2.11.2026). The VM numbers them (vm-agent `downloads`); the last number fetched is kept here, so
    // what was downloaded while this app was closed comes in when it opens.

    func fetchDownloads() {
        guard !fetching else { return }
        fetching = true
        let since = UserDefaults.standard.integer(forKey: "downloadsSeq")
        agent.call("downloads", ["since": since]) { [weak self] r, _ in
            guard let self, let r = r as? [String: Any], let files = r["files"] as? [[String: Any]], !files.isEmpty else {
                self?.fetching = false; return }
            var queue = files
            func next() {
                guard !queue.isEmpty else { self.fetching = false; return }
                let f = queue.removeFirst()
                guard let name = f["name"] as? String, let seq = f["seq"] as? Int else { return next() }
                self.overlay.setTip("↓ \(name)")
                self.agent.get(name, to: App.downloadsFolder.appendingPathComponent(name)) { err in
                    if let err { self.flash("↓ \(name): \(err)"); self.fetching = false; return }   // tried again in 3 s
                    UserDefaults.standard.set(seq, forKey: "downloadsSeq")
                    self.flash("↓ \(name) → Downloads/Chromium Downloads")
                    next()
                }
            }
            next()
        }
    }

    // MARK: files dropped on the window → ~/Downloads on the VM

    func upload(_ urls: [URL]) {
        var queue = urls.filter { !$0.hasDirectoryPath }
        if queue.count < urls.count { flash("folders are not sent yet: zip them first") }
        func next() {
            guard !queue.isEmpty else { return }
            let f = queue.removeFirst()
            overlay.setTip("↑ \(f.lastPathComponent) 0%")
            agent.put(f, progress: { [weak self] p in
                self?.overlay.setTip("↑ \(f.lastPathComponent) \(Int(p * 100))%")
            }, done: { [weak self] path, err in
                if let err { self?.flash("\(f.lastPathComponent): \(err)") }
                else { self?.flash("\(f.lastPathComponent) → Downloads on the VM") }
                _ = path; next()
            })
        }
        next()
    }

    /// text a Mac app (Voice to Text, Speechify) wrote into the picture: on the VM's clipboard, then ⌃V there
    func typeOnVM(_ text: String) {
        lastClipText = text
        // vm-agent v12 paste_text: the clipboard, then Ctrl+Shift+V into a terminal (Claude Code), Ctrl+V elsewhere
        agent.call("paste_text", ["text": text]) { [weak self] _, err in
            if let err { DispatchQueue.main.async { self?.flash("dictation not pasted on the VM: \(err)") } } }
    }

    /// the connection line in the panel; when it is bad, also the note beside the gear
    func setStatus(_ s: String, _ c: NSColor, tip: Bool = true) {
        overlay.statusLine.stringValue = s; overlay.statusLine.textColor = c
        if tip { overlay.setTip(s) }
    }

    func flash(_ s: String) {
        overlay.setTip(s)
        let now = s
        DispatchQueue.main.asyncAfter(deadline: .now() + 6) { [weak self] in
            if self?.overlay.tip.stringValue == now { self?.overlay.setTip("") }
        }
    }
}
