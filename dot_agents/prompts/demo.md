# Weekly Demo

This demo runs weekly on Monday mornings (09:00 local time). It gathers evidence since the last demo and publishes a demo deck.

## Window
The demo runs on the window since the last demo, as defined in `vault://kb/last-demo.md`. This is typically 7 days, but can be overridden with a specific date or duration (e.g., `2w`, `10d`).

## Evidence Precedence
1. **Desks evidence** - Media files live under `~/.agent-of-empires/plugin-data/agent-of-empires.desks/<desk>/media/<item-key>/`:
   - Desk directories: `personal`, `work`
   - Item keys map to desk.json items with `key`, `title`, `repo`, `pr`, `issue`, `about/now`
   - Example files: `<card>-<n>.png`, `<card>-<n>.mp4`, `.still.jpg` (stills)

2. **QA fallback** - QA directories (`~/.local/share/qa`, `~/.firefox-mcp/output`) are used if Desks evidence is unavailable or insufficient.

3. **Verification** - Evidence is verified against merged PR diffs (`gh pr diff <n>`) to ensure it shows what actually shipped.

## Demo Deck
The demo deck is built from the collected evidence and published to Quick. The deck includes:
- Cycle or window overview
- Team or pod report-out
- One slide per issue/parent with verified evidence
- One slide per product outcome when multiple issues make sense together
- "What comes next" slide with three workstreams, owners, status, and tracker links

## How to Use
1. Read the demo prompt file (this file) to understand the current scope
2. The demo skill will read Desks evidence first, then fall back to QA directories
3. Evidence is verified against PR diffs before being included in the deck
4. The demo deck is published to Quick under the requester's prefix
