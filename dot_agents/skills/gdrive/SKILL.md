---
name: gdrive
description: Use when reading, creating, updating, or verifying Google Drive files, especially native Google Slides presentations.
license: MIT
---

## Google Slides

- Use `gdrive_fetch_file` to read native Slides as slide text with speaker notes; this is not a rendering check.
- ALWAYS call `gdrive_get_metadata` before replacing a presentation.
- `gdrive_update_file` replaces the whole presentation; it does not edit individual slide objects.
- To preserve the file ID when replacing a presentation, upload base64-encoded PPTX to `gdrive_update_file` with `mimeType` set to `application/vnd.google-apps.presentation` and `isBase64` set to `true`.
- ALWAYS read the presentation back and verify the slide count, speaker notes, and required content.
- ALWAYS verify the actual Google export/PDF rendering; for nontrivial visual changes, inspect a contact sheet of the rendered slides.
- Before using `python-pptx`, verify that the chosen Python interpreter can import it; `/usr/bin/python3` was known to work in this setup.
- A roughly 99 KB base64 payload exceeded the harness native-write output limit. If the payload cannot fit, ALWAYS use a file-capable native upload path or report the blocker.
- NEVER read Runlayer credential files or route around the native tool through the shell.
