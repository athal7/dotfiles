---
name: demo
description: Use when pulling, verifying, or publishing existing demo evidence for a work window — meeting prep (weekly demo, standup daily update) or a weekly demo deck.
license: MIT
---

Pull and publish existing demo evidence of what shipped and changed in a work window. Workers keep producing the same visual evidence they already attach to PR cards and PR bodies (desk media dirs and `github.com/user-attachments/assets/...` on PRs); do not ask desk workers or the PR Demo step to deploy Quick pages or make extra captures. This skill pulls that existing evidence later for meeting prep, weekly demos, or summaries. The caller names the window, requester prefix, and output; this skill stays desk-agnostic.

## Window
- Default window: the previous meeting of the same name on Google Calendar (same summary, case-insensitive, usually 7–14 days back) to the upcoming one. Start at the previous meeting's end; end at the upcoming meeting's start, or now for a demo deck.
- Find the previous instance from Google Calendar. If none exists, use the caller's start date. State the window and its source date on the output.

## Evidence precedence
1. **Desk media:** `~/.agent-of-empires/plugin-data/agent-of-empires.desks/<desk>/media/<item-id>/`. Map item ids through that desk's `desk.json` (items record title, repo, PR, issue, and current state). Base files are `<card>-<n>.png`/`.mp4`; stills (`.still.jpg`, `.small.jpg`) and clips (`.film.mp4`) are derivatives.
2. **Merged PR body media:** `https://github.com/user-attachments/assets/...` in merged PR bodies in the window. Download with `gh` auth for private repos (e.g. `curl -L -H "Authorization: Bearer $(gh auth token)" ...`, or resolve the signed image URL); store files in the page source directory.
3. **QA fallback:** `~/.local/share/qa`, `~/.firefox-mcp/output` only when desk and PR media are unavailable or insufficient.

- Include only PRs merged in the window. Verify each piece against the merged PR diff (`gh pr diff <n>`) to confirm it shows what actually shipped; state gaps instead of padding.

## Outputs
- **Quick page (default):** build a static directory and deploy with `quick deploy <dir> <site-name>`, with the site name under the requester's prefix (e.g. `<requester>-standup`). Sections: **Shipped**, **Stopped**, **Worth a conversation**. Put images or `<video>` clips inline with captions and PR/issue links; state the window and source date at the top. Keep the source directory so the page can be rebuilt.
- **Google Drive deck:** when the caller asks for slides, build native Slides per `gdrive` (`~/.agents/skills/gdrive/SKILL.md`) with the same sections and verified evidence.
- Finish with a short Slack or comment summary linking the page or deck, following `communication` (`~/.agents/skills/communication/SKILL.md`).

## Caveats
- Quick is a shared internal namespace with no per-site ACL (anyone at Mozilla can overwrite or delete) and unused sites may be cleaned; rebuild each time and keep source. Keep workgroup-confidential data off Quick.
- Slack MCP has no file upload: put images and video on the Quick page or a canvas, and link it; never try to attach media in Slack.
