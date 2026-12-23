# 47 - Upload straight into the free lectures

**Status:** live 2026-12-23 (merge 00f51d5). No app change.

The client asked how to put a video in the free lectures section without uploading it to the
general list and then hunting for it, "like choosing large animals or pets".

## What changed

- **The free lectures are in the section list**, first, on the video form and on the upload page.
  They are not a category in the database: a lecture is a video whose access type is `vet_free`,
  so the choice sets that. An optional specialty field appears beside it, so a lecture keeps its
  specialty. No migration.
- **Shortcut:** "add a free lecture for verified vets" in the video library opens the form with
  the section chosen, status published, and the file going to the Baytara server.
- **Moving an existing video in** is the same list: open it, choose the section, save.
- **Said on the form:** a lecture that is not published does not show; a video taken out of the
  section becomes free for everyone.
- **Promo strip:** `uncategorized=1` leaves out `vet_free`, so a lecture without a specialty does
  not also appear among the platform's own clips (website and app).
- **iPad advice:** an iPad calls itself a Mac by default. It was refused already, but told to use
  Chrome, which is refused there too. It now gets the iPhone message (Edge on a computer).

## Checked, not changed

- iPhone block, live, 2026-12-23: Safari, Chrome, Edge and Firefox on iPhone, and Safari on iPad
  in both modes, are refused protected video; Edge on Windows is not. The page and the playback
  endpoint run the same rules.
- The only videos in paid courses an iPhone browser still plays are the five free introductions
  (ids 5, 60, 61, 76, 77), which anyone may watch in the library.
- A Mac in Safari is still told to use Chrome, which the strict rule refuses as well.

## Acceptance check

- [x] Admin 119, website 143.
- [x] Full backend suite 1357.
- [x] Live: new admin and website bundles served, API healthy, iPhone still refused.
- [ ] Seen in a browser by the client: a lecture added with the shortcut shows on the home page.
