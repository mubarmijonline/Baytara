# Test the Baytara app on an iPhone with xtool (Linux or Windows PC)

For trying a build on your own iPhone without a Mac. App Store builds still go through
Codemagic (`codemagic.yaml`, UPLOAD_GUIDE.md), because an App Store build needs the
publisher's Apple certificate and xtool cannot upload to App Store Connect.

Flutter can only build iPhone apps on a Mac, so GitHub's Mac builds the file and xtool
signs and installs it.

1. **Build.** Push to a `feat/ios-*` branch, or Actions > ios-sideload > Run workflow.
   Download the artifact **Baytara-unsigned-ipa** from the finished run and unzip it.
2. **Sign in once.** `xtool auth login` (a spare Apple ID is wise), then
   `xtool auth status`.
3. **Plug in the iPhone**, unlock it, tap Trust. `xtool devices` should list it. Turn on
   Settings > Privacy & Security > Developer Mode if asked.
4. **Install.** `xtool install Baytara-unsigned.ipa`
5. **First launch.** Settings > General > VPN & Device Management > your Apple ID > Trust.

With a free Apple ID the install stops opening after a while (install it again), and links
to baytara.app do not open the app, because associated domains need a paid account.

Installing xtool, Windows through WSL, and troubleshooting: the longer guide is
`docs/IPHONE_WITH_XTOOL.md` in the loayMohamedMobileApp repository.
