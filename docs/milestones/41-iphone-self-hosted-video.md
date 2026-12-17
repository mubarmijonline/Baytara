# 41 - Self-hosted videos play on iPhone

**Status:** fixed 2026-12-17. Waiting for a play on a real iPhone.

Found on the first iPhone test: the app showed "try again" on every self-hosted video. The
server log showed the phone fetching the master playlist over and over and nothing else. The
playlist said `RESOLUTION=x480`, with no width. ExoPlayer and hls.js ignore that; AVPlayer
refuses the playlist (CoreMediaErrorDomain -12642), so iPhone Safari would too.

New videos are packaged without the attribute, which is optional, and the server drops it
from videos packaged before. Nothing is packaged or uploaded again.

Checked with a sample clip through the real packager and endpoints, on a Mac: the old
playlist fails with the same single request the iPhone made, the new one plays.
`backend/tests/test_hls_playlists.py` holds the format.

VdoCipher videos are a separate path (FairPlay) and are not covered by this.
