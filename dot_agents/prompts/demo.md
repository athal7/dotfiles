# Weekly Demo

This demo runs weekly on Monday mornings (09:00 local time). It gathers evidence since the last demo and publishes a demo deck. This prompt is the whole task; carry it out end to end.

## Window
The demo runs on the window since the last demo, as defined in `vault://kb/last-demo.md`. This is typically 7 days, but can be overridden with a specific date or duration (e.g., `2w`, `10d`).

## Evidence Precedence
1. **Desks evidence first:** media files live under `~/.agent-of-empires/plugin-data/agent-of-empires.desks/<desk>/media/<item-key>/`:
   - Desk directories: `personal`, `work`
   - Item keys map to items through each desk's `desk.json` (items have `key`, `title`, `repo`, `pr`, `issue`, `about/now`)
   - Example files: `<card>-<n>.png`, `<card>-<n>.mp4`, with stills named `<card>-<n>.still.jpg`
2. **QA fallback:** QA directories (`~/.local/share/qa`, `~/.firefox-mcp/output`) are used only when Desks evidence is unavailable or insufficient.
3. **Verification:** evidence is verified against merged PR diffs (`gh pr diff <n> | grep`) to ensure it shows what actually shipped.

## Demo Deck
The demo deck is built from the collected evidence and published to Quick. The deck includes:
- Cycle or window overview
- Team or pod report-out
- One slide per issue/parent with verified evidence
- One slide per product outcome when multiple issues make sense together
- "What comes next" slide with three workstreams, owners, status, and tracker links

## How to Use
1. Read this prompt file (this file) to understand the current scope.
2. Read Desks evidence first, then fall back to QA directories for anything Desks evidence does not cover.
3. Verify each piece of evidence against merged PR diffs before including it in the deck.
4. Publish the demo deck to Quick under the requester's prefix.
