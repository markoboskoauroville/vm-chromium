# LESSONS

- 7.12.2026: scrcpy (also 5.0.1) writes the computer clipboard into the PHONE's clipboard before every Ctrl+V it forwards
  ("synchronizes the computer clipboard to the device clipboard before injecting Ctrl+v"). Through the Mac viewer that
  means ⌘V silently replaced what Marko had copied on the phone, and the phone's own Paste then gave the Mac's text.
  `--legacy-paste` types the text instead and leaves the phone's clipboard alone (`--no-clipboard-autosync` would also stop
  phone -> Mac). Test (Pixel 2, scrcpy on a private Xvnc :9, adb + xdotool): phone copies A, computer clipboard B, Ctrl+V,
  then the phone's own Paste (KEYCODE_PASTE). Before: field B, Paste B. After: field B, Paste A.

1. (2.11.2026) Oracle Always Free has 200 GB of block storage in all: replace a boot volume at the same size, then grow it.

- 2.11.2026: Ubuntu 24.04 sets kernel.apparmor_restrict_unprivileged_userns=1, so the xtradeb Chromium (.deb) dies
  with "No usable sandbox!" in a loop. Fix: an AppArmor profile for /usr/lib/chromium/chromium with `userns,`
  (stage1/apparmor/chromium-vm, loaded by setup.sh). Never --no-sandbox.
- 2.11.2026: the repo is private and the VM has no GitHub login: copy stage1 over with `tar | ssh`, don't clone.
- 2.11.2026: plain Chromium (xtradeb, Debian keys in /etc/chromium.d/apikeys) signs into Google websites but never
  into the browser profile or Sync: Google limited that to Google Chrome in March 2021. Google Chrome for Linux
  arm64 exists (stable 156.0.8078.79, dl.google.com repo), so chromium-vm runs Google Chrome
  (`setup.sh --chromium chrome`, the default now). Ubuntu's /etc/apparmor.d/chrome already allows its sandbox.
  The profile was copied ~/.config/chromium → ~/.config/google-chrome once; tabs and cookies came along
  (both use --password-store=basic).
- 2.11.2026: Chrome 136+ ignores --remote-debugging-port on the default profile folder; give it --user-data-dir.
- 2.11.2026: `xclip` setting the clipboard forks and keeps the SSH channel open: redirect its stdout/stderr.
- 2.11.2026: claude.ai DOM: composer `div[contenteditable].ProseMirror` (tiptap), answers
  `[data-testid=assistant-message]` with the text in `.prose`, streaming flag `[data-is-streaming=true]`,
  send `button[aria-label="Send message"]`. insertText through execCommand works on the composer.
  A new chat's url changes after the first send: follow the tab by its DevTools id, not its url.
- 2.11.2026: Stream.getStreamsToHost streams that are not scheduled on a run loop open in the background: writing
  before `.open` fails silently and Xvnc logs "reading version failed: not an RFB client". Wait for `.open`.
- 2.11.2026: `pkill -f "<words>"` inside `ssh host '…'` kills the ssh shell itself (its command line holds the
  words): use `pkill -x rclone`.
- 2.11.2026: rclone 1.60 can stay after an upload is done; vm-agent gives it a deadline by size and then checks
  Drive with lsjson (same size = done). The /json/new DevTools endpoint needs the whole url percent-encoded.
- 2.11.2026: the Claude extension's side panel is a DevTools target (chrome-extension://fcoeoabgfenejglbffodgkkbkcdhcgfn/
  sidepanel.html): it can be driven like a claude.ai tab.
- 2.11.2026: the Claude extension's chat is the frame `claude.ai/cic/new?surface=cic_sidepanel` (DevTools type
  iframe) inside sidepanel.html: composer `[contenteditable]` ("Write your prompt to Claude"), button "Start task".
  Driven from the Mac it answered in ~20 s. It cannot touch Chrome's own UI (bookmarks bar, saved tab groups):
  only web pages. Its tools also failed once with "anchor tab group not established".
- 2.11.2026: saved tab groups deleted with the VM's own pointer (xdotool on :1): right-click chip → Delete group →
  dialog button checked by its colour (#035F6A at 783,273 in a 1280×798 screen) before the click. Deleting one
  deletes it on every device of the account. 11 "Claude" groups were removed; BRAIN BRAKE kept.
- 2.11.2026: Chrome prefs set through chrome.settingsPrivate on a chrome://settings tab (DevTools):
  auto_pin_new_tab_groups=false, bookmark_bar.show_tab_groups=false, so the extension's task groups no longer pile
  up on the bookmarks bar.
- 2.11.2026: dark everywhere = Chrome flags `--force-dark-mode --enable-features=WebContentsForceDark` (session
  script) + Preferences browser.theme.color_scheme2=2 (Mode Dark; not in settingsPrivate). Checked: Google Search,
  Gmail, Drive, Docs, Sheets all dark. The session script holds its flags in memory: restart the service, not Chrome.
- 2.11.2026: rewriting Preferences with json.dump adds spaces, so the crash-flag sed missed and Chrome showed
  "Restore pages?" with the old tabs gone; Ctrl+Shift+T brought them back. The sed now allows the space.
- 2.11.2026 status bar: on this Xvnc screen a depth-32 (RGBA) GTK window is shown opaque even with xcompmgr running
  (-n or -c), and a SHAPE cut-out leaves black because Chrome does not repaint what the shape gives back. What works:
  pseudo-transparency: with xcompmgr on, Gdk.pixbuf_get_from_window on Chrome's (redirected) window returns the strip
  under the bar; paint it, then black at 50%, then the text. Redraw every 400 ms.
- 2.11.2026 router: vm-agent's `tabs` gives no ids; the router reads `Target.getTargets` through `cdp` on `browser`.
  `Target.createTarget {background: true}` opens a tab without taking the front from another session's tab, and
  `Page.captureScreenshot` works on a background tab.
- 2.11.2026 router: a tab argument must be checked before "this session has no tab": the first self-test answered a
  stranger's call on another session's tab with 409 instead of 403.
- 2.11.2026 Gemini: a result is an `<img>` inside `<generated-image>` and its src is blob:, exactly like a pasted
  reference preview (inside user-query-file-preview): tell them apart with closest('generated-image'), never by blob:.
- 2.11.2026 router app: OFF quits only the window's app, not the router: relaunch after a build presses OFF, and a
  build must never cut the sessions' running jobs.
- 2.11.2026: Gemini on the VM: the pasted references are 1024×1024 `img` in `user-query`; take the result only from
  `generated-image img` / `model-response img`. A background tab never finishes the picture: bring the tab to front.
  "Your limit resets at H:MM PM" (Chrome's clock = UTC on the VM) is the limit; ~37 images per window, free account.
- 2.11.2026: never `pkill -f`/`pgrep -f` with words that are in your own command line (ssh shell, zsh -c): it hits
  itself; and zsh does not split `$(pgrep …)` into several pids. Use `ps ax -o pid,args | grep -E "python3? …[x]"`.
- 2.11.2026: the session's resize watcher matched every window whose class contained "chromium" and stretched the
  status bar over the screen: match Chrome's class exactly, give helpers their own prgname.
- 2.11.2026: Chrome 156 (headful) ignores --remote-debugging-address and binds DevTools to "localhost", which came up
  as [::1]:9222 after a restart; Ubuntu's /etc/hosts gives Python only 127.0.0.1 for localhost (curl tries both, so
  curl worked and the agent did not). Ask 127.0.0.1 and [::1].
- 2.11.2026: matchbox's default kbdconfig binds Alt+Tab, Alt+n, F11 …; openbox with an own rc.xml binds only what is
  in it. openbox `<margins><bottom>22</bottom>` keeps maximized windows above an override-redirect status bar.
- 2.11.2026: a Mac app never sees ⌘Tab (the Dock takes it) nor another app's global hotkeys (Rectangle's ⌃⌥←):
  CGSSetGlobalHotKeyOperatingMode(CGSMainConnectionID(), 1) while the app is active, 0 when it resigns; the mode
  belongs to the app's connection, so a crash gives the hotkeys back. ⌃⌥ + letter composes nothing on the Mac: send
  it as Ctrl+Alt+letter.
- 2.11.2026: Claude Desktop for Linux (Electron) on a desktop-less VM: "session will not persist" unless a keyring
  answers; gnome-keyring will not create an empty-password keyring by itself (`--unlock` with empty stdin does
  nothing), but a plain keyring file ([keyring] display-name=login …, ~/.local/share/keyrings/login.keyring + default)
  is always unlocked; launch with --password-store=gnome-libsecret. First start takes ~30 s on 2 cores (white window).
- 2.11.2026: xdg-open on the VM sent sign-in links to the old plain Chromium (chromium.desktop was the default
  browser): a .desktop file with the session's --user-data-dir makes the session's Chrome the default.
- 2.11.2026: with xcompmgr (composite) running, XGetImage of an obscured window returns its full content, so live
  thumbnails of the windows behind work; the dock reads the root window under itself BEFORE it maps (static band).
- 2.11.2026: testing switching keys while Marko works on the same screen takes his focus away mid-typing: look first
  (passive screenshot + getactivewindow), test when the screen is idle, give the focus back at once.

- 2.11.2026 (viewer v10): with the Mac's global hotkeys suspended (CGSSetGlobalHotKeyOperatingMode, for ⌘Tab on the
  VM) Carbon hotkeys like Voice to Text's F2 never fire; the viewer re-presses the key with the hotkeys given back for
  0.25 s. Speechify also has its own event tap and gets the real press, so re-pressing F1 turns it straight off: only
  swallow F1. Dictation apps write by Accessibility into the focused text field: a remote-screen view must be an
  AXTextArea (settable AXSelectedText, readable AXValue) or the text lands nowhere. A program's ⌘V has no ⌘
  flagsChanged before it: read the Mac clipboard at once and paste on the VM via vm-agent `paste_text`;
  xfce4-terminal pastes on Ctrl+Shift+V (Claude Code takes Ctrl+V as image paste).
- 2.11.2026: test dictation without his mic: input → BlackHole 2ch, `say -a 125 "..."` (by device number; `say -a
  "BlackHole 2ch"` crashes), key presses by CGEvent, paste into a scratch `xfce4-terminal -x sh -c "cat > /tmp/f"`
  on the VM; input back to External Microphone. Speechify ignores the system input and records its own microphone.

- 5.11.2026: a button in the very corner of a resizable window never gets the click; macOS uses it for resizing. Keep controls 12 pt in.
- 5.11.2026: a Swift app with its own main menu needs an Edit menu, or ⌘C/⌘V/⌘A do nothing in its text fields.

## 5.11.2026
- The Mac's own corner resize took the bottom-right grip: a borderless window that should move from that corner must not
  be `.resizable`; lend `.resizable` only for full screen (toggleFullScreen needs it) and take it back on exit.
- "Stretched" was not the viewer: scrcpy 5 locks its window to the phone's shape, so in a wide slot it grew 3413 px tall
  on a 1440 px screen. `--no-window-aspect-ratio-lock --render-fit=letterbox` keeps it inside its slot.
- The viewer sends ⌘ as Ctrl (copy/paste on the VM), so a lone ⌘ never reached the VM as Super: the dock's Super watcher
  needs the viewer to tap Super for a lone ⌘.
- A layer-backed NSView that also implements draw(_:) gets its layer contents scaled on both axes during live resize:
  put the picture on its own sublayer with contentsGravity resizeAspect.
- xdotool clicks at fixed rows in an Electron list drift as soon as a group folds: read the screen before each click,
  and never send a menu's shortcut letter blind (three "a" landed in a chat box, cleared before sending).
- 5.11.2026: a snapped (not maximized) window does not follow a new Xvnc size; chromium-vm-refit re-places them by slot.
- 5.11.2026: the green button is greyed on a window without .resizable; keep it and refuse live resizes in windowWillResize.
- 5.11.2026: the hotkey suspension for ⌘Tab also silenced Rectangle; Rectangle's own keys are re-posted to the Mac (v24).
- 5.11.2026: GTK's screen width goes stale after xrandr; the Pixel bar asks X for it.

## 5.11.2026
- `cvm type` types into whatever window has focus: it landed in the Pixel 7 window and opened SwiftKey settings. Focus
  the target first (`xdotool windowactivate --sync <id>` over Tailscale SSH, ids from `xdotool search --name`), then
  look at a `cvm shot` before pressing Return.
- A push GitHub rejected ("fatal error in commit_refs_rules") and then accepted started no workflow run: check
  `gh run list` after every push and dispatch it by hand when missing.

## 9.11.2026
- Never test a mouse fix with synthetic CGEvent moves: they merge with Marko's real pointer and take it. Ask the app (door `hit_test`) instead; the debug entry is cheaper and safe.
- A hidden Mac arrow (CGDisplayHideCursor + SetsCursorInBackground) survives a window covering the viewer: decide per event whether the point is the viewer's own pixels, and add a global monitor for moves the viewer never receives.

## 9.11.2026 (idle reaper)
- Stop the scrcpy mirror before the container: with Restart=always it loops on `adb wait-for-device` and burns CPU. 30 fps software mirrors of idle phones put the 2-core VM at load 12.
- "Is anyone looking" = VNC client on :5901 + its window mapped + (it is the front window or X input within the idle time); X idle comes from python-xlib screensaver_query_info (no xprintidle on the VM).
- redroid takes ~40 s to boot_completed: on-demand callers (pixel7d, jobs) must wait; a request to a stopped phone takes ~30 s the first time.
- Disabled units (scrcpy x2, bar) stay disabled; docker restart policy unless-stopped keeps a stopped container stopped across reboot.

## 14.11.2026: the updater (update at start)
- The app asks gh / GitHub for the Latest release; tag vN must equal the app's version number or it never sees itself as current.
- Test it with two releases: vN with the updater installed by hand once, then vN+1 as a bump only; the question must come.
- Emulator taps only by text (uiautomator dump): blind coordinates answered Play Protect wrong once and opened the Pixel 7 row
  (connected to the real phone) once.
- Android asks "Allow from this source" once; without the onResume hook the install waited for the next start (fixed in v50).
- Mac: sign the new copy "Mantra Apps" before swapping, or Accessibility is lost; failures reopen the old copy.
- From now on: MANTRA_MANIFEST modules/update-at-start.md, kits mac-updater / android-updater, skill update-at-start.

## 14.11.2026: core-only boot (vmctl)
- A dash in a slice name is a level: `vm-core.slice` lives under `vm.slice`. Top-level slices: `vmcore.slice`, `vmsvc.slice`.
- Test a priority drop-in for a live service on a throwaway copy first (`systemd-run -p ...` on another port), never by
  restarting the real one; the drop-in then takes effect at the reboot.
- Never ask `docker` while docker.service is off: docker.socket starts the daemon. Check `systemctl is-active docker` first.
- A program started by a long-running service with Popen lives in that service's cgroup and dies with it (Firefox from the
  dock): programs are started through their own unit (vmctl), never as children of the dock.
- Chrome moves its browser process into a user scope (app-com.google.Chrome-*.scope); stopping its unit still ended it.
- `pgrep -o -f <pattern>` over ssh finds the ssh shell first (its command line contains the pattern): read the unit's CGroup.
- A `--auto` (dependency) start of a service that already runs must not mark it "by hand", or gc never stops it.
- The Mac reached :8896 only after a few seconds on the first try (Tailscale path warming): retry before blaming the firewall.

## 15.11.2026: the Studio ladder
- The VM has TWO cores (nproc 2), not four. Plan any ffmpeg job against that: the ladder takes ~1 core with superfast.
- MediaMTX's HLS muxer keeps one video and one audio track ("skipping track"): alternate audio renditions need ffmpeg's own HLS.
- ffmpeg 6.1 writes NAME="audio_N" for audio renditions whatever `name:` says: rewrite the master playlist when serving it.
- `ffmpeg -listen 1` as an RTMP server: one publisher, ends when it leaves; systemd Restart=always gives the next listener.
- A quick public test server on the VM (python -m http.server on 0.0.0.0) was refused by the permission check: test over Tailscale.
- (16.11.2026) "Frankfurt is banning us" was never a ban: the Mac's Tailscale was OFF (BackendState Stopped) after the
  morning boot, so 100.102.86.30:8897 timed out and Voice to Text fell back direct. macOS quits Tailscale.app at every
  shut-down and the app turns its connection off as it quits (WantRunning false). ttt-relay's jobs.log (686 jobs since
  14.11) has no 403/429 and no retry; the only failures were ElevenLabs with no key on the relay. Before calling the relay
  down or banned: `tailscale-ensure-up --check` on the Mac, then `curl -m 5 http://100.102.86.30:8897/health`, then
  `sudo grep -v " ok " /var/lib/ttt-relay/jobs.log | tail` on the VM. The relay costs ~0.15 s over direct (Groq turbo,
  7.5 s WAV: 0.80 s via Frankfurt, 0.64 s direct, Mac in Croatia, tailscale ping 43 ms direct UDP to 130.61.181.83:41641).
- 17.11.2026, the dock "gone": nothing was broken or overwritten. The core-only boot of 14.11.2026 (tools/vmctl) made the dock
  (chromium-vm-dock + chromium-vm-refit) an optional service, disabled at boot; the VM rebooted on 14.11 08:13 UTC and the dock
  never came back (journal: last stop 14.11 08:12). The santoshi-hls stop (c4894bf) touched nothing else. Fix: `dock` is
  `core: true` in services.json, enabled at boot by install.sh, no optional drop-in. Marko's desktop pieces (dock, refit,
  status bar) belong in the core: a "core only" sweep must ask which visible pieces he uses before switching them off at boot.
  Test the Super key as a TAP (press + release alone): it toggles the pinned dock; a held key shows nothing yet.

- 19.11.2026 (viewer v39-v42): ScreenCaptureKit asks the TCC prompt itself on macOS 15 when Screen Recording is missing, so
  the server checks CGPreflightScreenCaptureAccess() after the password and answers the viewer "Screen Recording not
  allowed on that Mac yet" instead of starting a capture; only the PERMISSIONS button (Marko's click) calls
  CGRequestScreenCaptureAccess. The permission survives a new release because the app is re-signed "Mantra Apps".
- 19.11.2026: a viewer pointed at its own Mac's server sends its pointer back into the same Mac and the arrow jumps
  (scaled picture): self-view is picture only (RFB.viewOnly).
- 19.11.2026: macOS's /opt/homebrew openssl (3.x) refuses des-ecb without the legacy provider; /usr/bin/openssl (LibreSSL)
  does VNC's DES for a test client. In Swift, `if let (a, b) = dict[k]` is not allowed (bind, then destructure), and `try`
  cannot sit inside a ternary's branch (`try (c ? f() : x)`).
- 13.12.2026, the old Santoshi relay recordings on Drive ("In the past, I had the problems with this"): santoshi-rec-upload put 1-minute
  pieces on Drive and NEVER joined them (608 pieces, 13.6 GB for one stream); its stream grouping went wrong: the same pieces of
  15.11.2026 03:43-03:57 UTC were uploaded AGAIN into five later folders (05-59, 10-17, 13-49, 16-26, 17-01), and the folder "17-01"
  holds pieces from 03:43 to 16:06 UTC (many streams in one folder); 27 pieces under 1 MB (reconnect fragments). Nothing was zero
  length. The new stream-rec-assemble avoids each: one file per stream, pieces deleted only after the Drive MD5 matches (they cannot be
  uploaded twice), every handled piece in state.json, a stream ends after GAP_MIN of silence, the file is decoded end to end.

## 13.12.2026 mantra-hls: caching MediaMTX's HLS at Cloudflare
- MediaMTX 1.21.3 HLS: first GET → 302 to ?cookieCheck=1 + Set-Cookie cookieCheck; second → 200 + Set-Cookie hlsSession; media
  playlists without hlsSession → 401. The old ?session= URL parameter is gone (the 15.11 proxy looked for it). A shim keeps one
  session and drops the cookies; everything it gives out is the same for everyone, so it caches.
- Do not change hlsVariant/hlsSegmentDuration on the live relay to get "plain" HLS: the shim removes the LL lines instead, and the
  segment length is the encoder's GOP anyway (2 s). MediaMTX untouched = existing paths untouched.
- Cloudflare: .m3u8 is not cached without a Cache Rule; a rule with edge TTL "respect origin" honours s-maxage=1 on the Free plan
  (HIT, then EXPIRED → refresh). Browser TTL "respect origin" in the rule keeps the zone's 4 h Browser Cache TTL off the playlists.
- The tunnel's own catch-all 404 (no cache-control) was cached as HIT until the rules got status_code_ttl 400-599 = -1 (never store).
- Smart Tiered Cache is what keeps origin fetches at one per piece when viewers sit behind many Cloudflare locations (15.11 lesson).
- The Mac's SIM resolver failed one DNS lookup in ~6,000 requests: count it as the client's, not the door's.
- ffmpeg drawtext: colons inside %{localtime} are hell inside systemd-run/ssh quoting; use a -filter_script file and %H.%M.%S.
- Terms: serving video through the plain CDN on a non-Enterprise zone is outside Cloudflare's Service-Specific Terms (CDN section);
  Stream or R2 are the compliant ways. Same caveat for lessons.markobosko.org.
