# Mac App Store — Screen Annotator Pro

Everything needed to put the app on the Mac App Store at **$4.99, paid up
front**: what to set up once at Apple, the listing, the review notes, and how
a release goes. None of the Apple-side steps are done yet.

| | |
|---|---|
| Bundle ID | `com.casultra.screenannotatorpro` |
| Platform | macOS 14.0+, Apple silicon (arm64) |
| Price | $4.99 (one-time purchase) — Apple's Small Business Program takes 15 % → about $4.24 per sale |
| Category | Productivity (secondary: Graphics & Design) |
| Age rating | 4+ |
| SKU | `SAP-MAC-1` |
| Version | 1.0.0 (`SAP_VERSION`), build = CI run number (`SAP_BUILD`) |

## 1. Once, at Apple

1. **Apple Developer Program** membership (the same team as the iPhone apps is
   fine).
2. **Small Business Program**: enrol at developer.apple.com/app-store/small-business-program
   so the commission is 15 %, not 30 %.
3. **Identifier**: Certificates, IDs & Profiles → Identifiers → App IDs →
   `com.casultra.screenannotatorpro`, platform macOS. No extra capabilities.
4. **Certificates** (Keychain Access → Certificate Assistant → Request a
   Certificate from a CA, then upload the CSR):
   - *Apple Distribution* — signs the app
   - *Mac Installer Distribution* ("3rd Party Mac Developer Installer") — signs the .pkg
   Export each with its private key as a .p12 (same password).
5. **Provisioning profile**: Profiles → Mac App Store Connect (Distribution)
   → the App ID above → the Apple Distribution certificate. Download the
   `.provisionprofile`.
6. **App Store Connect API key**: Users and Access → Integrations → Keys →
   App Manager role. Note the Key ID and Issuer ID; download the `.p8` (only
   once).
7. **App record**: App Store Connect → Apps → + → New App → macOS, name
   "Screen Annotator Pro", bundle ID above, SKU above. Pricing: $4.99. App
   Privacy: **Data Not Collected**.

### GitHub secrets (Settings → Secrets and variables → Actions)

| Secret | Value |
|---|---|
| `MAC_DIST_CERT_P12` | `base64 -i AppleDistribution.p12` |
| `MAC_INSTALLER_CERT_P12` | `base64 -i MacInstaller.p12` |
| `MAC_CERT_PASSWORD` | the .p12 password |
| `MAC_PROVISIONING_PROFILE` | `base64 -i ScreenAnnotatorPro.provisionprofile` |
| `APPLE_TEAM_ID` | the 10-character team ID |
| `ASC_KEY_ID`, `ASC_ISSUER_ID` | from step 6 |
| `ASC_KEY_P8` | the contents of `AuthKey_XXXX.p8` |

Then Actions → *Build and test the Mac app* → Run workflow → tick *upload*.
The build appears in App Store Connect → TestFlight after processing (about
15 minutes); install it with TestFlight on a Mac to test, then add it to the
version and submit.

(On a Mac instead of CI: `SIGN_IDENTITY="Apple Distribution: …" TEAM_ID=…
PROVISIONING_PROFILE=… bash macos/build.sh`, then
`INSTALLER_IDENTITY="3rd Party Mac Developer Installer: …" bash
macos/package-appstore.sh "dist/Screen Annotator Pro.app" --upload`.)

## 2. The listing (en-US)

**Name** (30): Screen Annotator Pro

**Subtitle** (30): Draw on screen, blur & record

**Promotional text** (170):
Draw right on top of any app, hide private info before you share, copy text
from anything on screen — and record it all with every mark in the video.

**Description**:

> **Draw on your screen, hide what's private, and record it all — right on top of any app.**
>
> Screen Annotator Pro puts a transparent drawing layer over your Mac. Circle a button, add numbered steps, type a label exactly where it belongs, blur an email address before anyone sees it, point with a laser dot — then press Record: every mark is in the video, at full resolution. No second app, no editing afterwards: stop, and the MP4 is already saved, with one-click GIF and WebM export.
>
> In click-through mode your marks stay on screen while the mouse and keyboard go back to the app underneath, so you can keep presenting, typing and switching apps. It works over full-screen apps and on every Space.
>
> Snip & Read copies text from anything you can see — a video, an image, a shared screen — with the text recognition built into macOS. Find private info spots email addresses, phone numbers, card numbers, IBANs, API keys and passwords on screen and hides them all in one go.
>
> Made for presentations, video calls, tutorials, teaching, support and bug reports. Lives in the menu bar, starts in a second, and everything stays on your Mac: no account, no cloud, no tracking.
>
> FEATURES
> • Pen, line, arrow, rectangle, circle, highlighter, text, callouts, numbered steps, stamps and a ruler
> • Record the screen, an area or a window to MP4 — with your marks, the Mac's sound and the microphone; pause, trim, export to GIF or WebM
> • The dock and the app's panels are never in your recordings, so the dock stays where it is while you record
> • Blur, pixelate or black out anything — or let Find private info do it for you
> • Snip & Read: copy text from anything on screen, offline; translate it in one click
> • Screenshots of an area or a whole display, with your marks — copy or save
> • Whiteboard, spotlight, magnifier, laser pointer, cursor halo, click ripples and pressed-shortcut captions
> • Webcam bubble for your recordings
> • Fading ink that disappears by itself while you present
> • Undo anything, even Clear all; save your marks and open them again
> • Global shortcuts you can change; hold a key to draw
> • Light and dark appearance, a dock that shrinks to one icon
>
> One purchase, no subscription.

**Keywords** (100): `annotate,draw on screen,screen pen,presentation,blur,redact,screen recorder,ocr,whiteboard,markup`

**Support URL**: https://products.celikovic.xyz/screenannotator.html#support
**Marketing URL**: https://annotator.pro
**Privacy Policy URL**: https://products.celikovic.xyz/screenannotator.html#privacy
(the same page the Microsoft Store links to; one policy for Windows and Mac.
Short forms annotator.pro/privacy, /terms and /support redirect there.)

**When the app goes live**: swap "Coming soon to the Mac App Store" for the
store link on products.celikovic.xyz/screenannotator.html and annotator.pro.

**Copyright**: 2026 Casultra

**Screenshots**: 16:10, at least 1280×800 (2880×1800 is best), 1–10 of them.
The Windows listing's scenes (docs/screenshots in anelcelik/annotate) are the
model — retake them on a Mac with the menu bar in view.

## 3. App Review notes

> Screen Annotator Pro is a menu-bar app (LSUIElement): after launch it shows a
> pen icon in the menu bar and a floating toolbar ("the dock") at the bottom of
> the screen — there is no Dock icon and no app menu.
>
> To try it: press ⌃⇧A (Control-Shift-A) or click "Drawing OFF" on the dock and
> draw anywhere with the mouse; press Esc to go back to click-through mode (the
> marks stay, clicks go to the app underneath). The ⓘ button on the dock opens
> the built-in Guide.
>
> Permissions, all requested only when the feature is first used:
> • Screen & System Audio Recording — screenshots (camera icon on the dock),
>   Snip & Read (J), Find private info (B) and recording (Record on the dock).
> • Microphone — only when "Record the microphone" is on in Settings → Recording.
> • Camera — only for the webcam bubble (Presenter menu → Webcam bubble).
>
> The app bundles two helper programs in Contents/MacOS, both sandboxed with
> com.apple.security.inherit: sap-helper (ScreenCaptureKit, Vision and the
> microphone) and ffmpeg (LGPL build, for GIF/WebM export and trimming).
> No data leaves the Mac; there is no account and no network use except opening
> Google Translate in the browser when the user asks for it.

## 4. App Privacy answers

Data collection: **No, we do not collect data from this app.**

## 5. Things to check on a real Mac before submitting

- Draw toggle from a hotkey while another app is in front: the drawing layer
  must get the keyboard (tool letters, Esc) — `activateIgnoringOtherApps:` is
  deprecated on macOS 14 and may be refused by cooperative activation.
- The dock and drawing layer over a full-screen app (Keynote, a full-screen
  browser), and on a second display.
- First-run permission flow; that a recording has the marks and the webcam
  bubble but not the dock.
- Export to GIF/WebM/MP4, trim, Copy; Save as… into a folder outside Movies.
- Open at login (System Settings → General → Login Items).
- The sandbox: settings live in
  `~/Library/Containers/com.casultra.screenannotatorpro/Data/Library/Application Support/ScreenAnnotatorPro/`.

## 6. Licences inside the app

FFmpeg is built LGPL 2.1+ (`macos/build-ffmpeg-mac.sh` refuses to produce a
GPL build); its licence and source links ship in the app
(`Contents/Resources/licenses/`). Qt/PySide6 are LGPL v3 and ship as separate,
replaceable frameworks. The PyInstaller bootloader is GPL with an exception
that allows any app. Some people hold that LGPL and the App Store's usage rules
don't mix well; many App Store apps ship LGPL Qt and FFmpeg as separate
libraries, as this one does.
