# 68 - Video traffic page in the admin

**Status:** built 2027-01-01.

## Why

Asked for twice: a tracker in the admin for the videos stored on our own server only, priced with
Google's rate plus our service percent. In December it was only worked out in a report.

## What the page shows

System > Video traffic, one month at a time:
- traffic sent, the amount due in dollars and pounds, and how many people watched;
- every month since September 2026, each lecture's share and each student's share.

Counted: HLS video requests answered by this server. Not counted: VdoCipher videos (their bytes never
pass through here), pictures, the site itself, disk and backups.

The accounts named in `VIDEO_TRAFFIC_OWNERS` also see how the amount is made up. Other admins get the
amount due, labelled as including the service fee; the API does not send them the parts.

## How

- nginx already logs each video request with the bytes it really sent, and the request carries a token
  we signed with the lecture and the student. `flask video-traffic` adds those lines up by day, lecture
  and student into `video_traffic_days`; `deploy/baytara-traffic.timer` runs it every ten minutes.
- A line counts only if our signature on its token is right, so nobody can add to the bill by making up
  addresses. The log is shared with the server's other sites.
- nginx keeps 14 days. After a gap of more than a day the command reads all of them by itself.
- A day is only ever replaced by a bigger count: reading part of the logs cannot lose traffic.
- Days older than nginx's logs came once from the API's own log (`--history`), which has no byte
  counts, so each request counts as its whole file (about 8% too high, measured in December), and a file
  deleted since counts as the average piece at its quality. Those months are marked as estimates.
- Google's price (Premium tier, Americas to EMEA, as billed): $0.12 per GiB to 1 TiB a month, $0.11 to
  10 TiB, $0.085 above. Pounds use the rate in `services/usd_rate.py`, today's, for every month.

## Settings (backend/.env, never in this repository)

- `VIDEO_TRAFFIC_PERCENT`: the service percent. Without it no amount is shown, rather than a wrong one.
- `VIDEO_TRAFFIC_OWNERS`: user ids, separated by commas.

## Acceptance check

- [x] Tests: `backend/tests/test_video_traffic.py`, `frontend/admin/tests/video-traffic.test.jsx`.
- [x] The same days as the December report agree with it: 1 to 17 December 2.276 GB against 2.279.
- [x] Live 2027-01-01: page published, past months filled in, the service reads the log, and the report
  built for another admin holds neither the cost nor the percent. Not checked: opening it signed in.
