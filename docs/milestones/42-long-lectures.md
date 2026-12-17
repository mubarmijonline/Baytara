# 42 - Long lectures finish processing

**Status:** live 2026-12-17.

Every self-hosted upload that took more than an hour to process failed at its sixtieth
minute, and the upload was discarded. This server works at about the speed of the video, so
that was every lecture near an hour or longer. Four lessons of the free course "خريطة
التعامل المنهجي" failed this way on 2026-12-16/17 (47, 52, 54, 55); they are published and
open to nothing until they are uploaded again. 47 and 55 are the same lecture.

The limit is now six times the length of the video, an hour at least
(`local_video.packaging_timeout`). It exists only to stop a process that is truly stuck.

Still true: one long upload keeps the server busy for about as long as it lasts, several at
once take turns, and a failed one has to be uploaded again. The disk is 90% full.
