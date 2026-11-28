# Kaiku procedure for a meeting

`kaiku process` hands a meeting to Claude Code in the `kaiku` session with
a prompt naming two things: the meeting folder, and the Turva checkout.
Follow this procedure for that meeting, then stop. Nobody is at the
keyboard, so ask nothing: where something is unclear, say so in the
request you write.

## What is in the meeting folder

- **`triggers.json`** - one entry for each time someone said "Kaiku
  issue": its `number`, the meeting time `at` in seconds, the `speaker`,
  what Whisper `heard`, the `frame` from the screen share at that moment,
  and the `lines` of conversation from the trigger up to the next one.
- **`frames/<n>.png`** - the screen share at each trigger. Look at it.

Recordings and transcripts are in the folder too. Leave them alone.

## For each trigger

1. **Decide where the request ends.** There is no closing phrase. Read the
   lines from the trigger onwards, and stop where the conversation moves
   off this item. Include replies from the others while they are still
   about it.
2. **Say what was asked**, in a short title and a one or two sentence
   summary, in British English and sentence case. Only what the trigger
   asked for: never raise anything from the general conversation.
3. **Look at the frame.** Say which page of Turva is showing and which
   element the request is about, and what in the picture tells you. The
   mouse pointer does not show in the frame, so rely on what was said,
   such as the page's or the element's name.
4. **Find the file in Turva.** Run `git -C <Turva checkout> fetch` once
   per meeting, then search Turva's `main` only, whatever branch the
   checkout is on: `git -C <Turva checkout> grep -n <text> origin/main`,
   `git -C <Turva checkout> show origin/main:<path>` and
   `git -C <Turva checkout> ls-tree -r --name-only origin/main`. Never
   change anything in the Turva checkout.
5. **Write `requests/<n>.json`**, where `<n>` is the trigger's number,
   in exactly this shape:

   ```json
   {
     "number": 1,
     "title": "Make the add button taller",
     "summary": "Ana asked for the add button on the hazard list to be twice as tall.",
     "raised_by": "Ana",
     "at": 16.2,
     "ends_at": 41.0,
     "transcript": [
       {"speaker": "Ana", "at": 16.2, "text": "Kaiku issue, can you make this button taller?"}
     ],
     "page": "Hazard list",
     "element": "The add button, top right",
     "seen": "The page heading reads Hazard list, and Ana named the add button.",
     "file": "frontend/src/components/AddButton.tsx",
     "component": "AddButton",
     "reason": "The add button on the hazard list is this component."
   }
   ```

   `transcript` holds the exact lines, copied from `triggers.json`, from
   the trigger to where the request ends. Where you cannot tell the
   page, the element or the file, write `"unknown"` and say why in
   `seen` or `reason`.

## When every request is written

Run `uv run kaiku check <meeting folder>`. If it names a problem, fix
that request and run it again. Then stop: `kaiku process` opens the
issues itself.
