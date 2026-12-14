# Mac App Store — Screen Annotator Pro

Everything needed to put the app on the Mac App Store at **$4.99, paid up
front** (price confirmed 14 December 2026): what to set up once at Apple, the
listing, the review notes, and how a release goes. No Mac is needed: CI
builds, signs and uploads; the signing files are made on Linux.

| | |
|---|---|
| Bundle ID | `com.casultra.screenannotatorpro` |
| Platform | macOS 14.0+, Apple silicon (arm64) |
| Price | $4.99 (one-time purchase) — Apple's Small Business Program takes 15 % → about $4.24 per sale |
| Category | Productivity (secondary: Graphics & Design) |
| Age rating | 4+ |
| SKU | `SAP-MAC-1` |
| App Store Connect | app ID `6847147179`; bundle ID record `2YK5QUY8QZ`; profile "Screen Annotator Pro App Store" (certificates and profile valid until 14 Dec 2027) |
| Version | 1.0.0 (`SAP_VERSION`), build = CI run number (`SAP_BUILD`) |

## 1. Once, at Apple

Same Apple Developer team as the iPhone apps (team ID `6N552YY277`).

**Only the account holder can do these (web, a few minutes each):**

1. **Agreements**: App Store Connect → Business → the **Paid Apps** agreement
   is *Active*, with tax and bank info (it already is if a paid app or a
   subscription is on sale).
2. **Small Business Program**: enrolled? developer.apple.com/app-store/small-business-program
   — 15 % commission instead of 30 %. It covers all the team's apps.
3. **App record** (the API can't create apps): App Store Connect → Apps → + →
   New App → platform **macOS**, name **Screen Annotator Pro**, language
   English (U.S.), bundle ID `com.casultra.screenannotatorpro` (register it
   first, step 4, or it isn't in the list), SKU `SAP-MAC-1`, user access full.

**Through the App Store Connect API** (the key the iPhone apps use,
`~/.config/playground-signing`) **or by hand at developer.apple.com:**

4. **Identifier**: Certificates, IDs & Profiles → Identifiers → + → App IDs →
   App → platform macOS, bundle ID `com.casultra.screenannotatorpro`
   (explicit), description "Screen Annotator Pro". No capabilities.
5. **Certificates**, made on Linux:
   ```
   bash macos/signing-from-linux.sh csr
   ```
   Upload `dist.csr` as **Apple Distribution** and `installer.csr` as **Mac
   Installer Distribution** (Certificates → +), download each and save them
   as `dist.cer` / `installer.cer` in `~/.config/screenannotator-signing`, then
   ```
   bash macos/signing-from-linux.sh p12
   ```
   Back up `~/.config/screenannotator-signing`: the private keys exist only
   there.
6. **Provisioning profile**: Profiles → + → **Mac App Store Connect** → App ID
   above → the Apple Distribution certificate → name "Screen Annotator Pro
   App Store". Download the `.provisionprofile`.
7. **GitHub secrets**, in one go:
   ```
   bash macos/signing-from-linux.sh secrets PROFILE.provisionprofile 6N552YY277 KEY_ID ISSUER_ID AuthKey_KEY_ID.p8
   ```
8. **Price and listing**: Pricing and Availability → **$4.99** (USD base,
   other countries follow), all countries; the text, URLs, review notes and
   privacy answers below.

### GitHub secrets (set by step 7)

| Secret | Value |
|---|---|
| `MAC_DIST_CERT_P12` | Apple Distribution certificate + key, base64 |
| `MAC_INSTALLER_CERT_P12` | Mac Installer Distribution certificate + key, base64 |
| `MAC_CERT_PASSWORD` | the .p12 password (`password.txt`) |
| `MAC_PROVISIONING_PROFILE` | the `.provisionprofile`, base64 |
| `APPLE_TEAM_ID` | `6N552YY277` |
| `ASC_KEY_ID`, `ASC_ISSUER_ID` | the App Store Connect API key |
| `ASC_KEY_P8` | the contents of `AuthKey_KEY_ID.p8` |

### A release

GitHub → Actions → *Build and test the Mac app* → Run workflow → tick
*upload* (or `gh workflow run macos.yml -f upload=true`). CI builds, signs,
validates and uploads; the build shows up in App Store Connect → the app →
TestFlight after processing (about 15 minutes). Then: the version page →
Build → choose it → Add for Review → Submit.

Testing before review needs a Mac (TestFlight for Mac). Without one, CI's
self-test, helper smoke test and launch screenshot are the checks, and
App Review is the first person to click through it.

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
> marks stay, clicks go to the app underneath). The built-in Guide is in the
> menu-bar icon's menu, and opens with ⌘? while drawing.
>
> Permissions:
> • Screen & System Audio Recording — explained in one dialog at first launch,
>   then macOS asks (drawing works without it). Used for screenshots (Capture
>   on the dock), Snip & Read (J), Find private info (B) and recording (Record
>   on the dock).
> • Microphone — only when "Record the microphone" is on in Settings → Recording.
> • Camera — only for the webcam bubble (Presenter menu on the dock → Webcam
>   bubble).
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
