# Kaiku procedure for a business meeting

`kaiku process` hands a business meeting to Claude Code in the `kaiku`
session with a prompt naming the meeting folder. Its "Kaiku issue"
requests have already been handled with `procedure.md`. This procedure
covers the rest: the actions people raised, and the actions from earlier
meetings that are now done. Nobody is at the keyboard, so ask nothing:
where something is unclear, say so in what you write.

## What is in the meeting folder

- **`triggers.json`** - one entry for each time someone said "Kaiku"
  and a kind. Here only the entries whose `kind` is `action` or `done`
  matter. Each has a `number`, the meeting time `at` in seconds, the
  `speaker`, the `frame` and `frame_size` from the screen share when
  one was shared, and the `lines` from the trigger up to the next one.
- **`actions-open.json`** - every action still open in the sheet,
  from this and earlier meetings, each with its `id`, `action`, `owner`
  and `due`.
- **`transcripts/<name>.json`** - every word each person said.
- **`frames/<n>.png`** - the screen share at a trigger, when there is
  one.
- **The people map** - `~/.config/kaiku/people.json`, mapping each
  speaker's name in the call to their name in the sheet.

Leave the recordings, transcripts and frames alone.

## For each `action` trigger

1. **Decide where the action ends.** There is no closing phrase. Stop
   where the conversation moves off it.
2. **Say what is to be done**, in one short sentence in British English,
   starting with a verb: "Send the signed contract to the bank".
3. **Name the owner**: the person who is to do it, as a name in the
   people map, or `"unknown"` if nobody was named. "Kaiku action for
   Ana" makes Ana the owner. The person who said it is not the owner
   unless they took it on.
4. **Give the due date** only if one was said, as it was said, such as
   "Tuesday" or "end of December". Otherwise leave `due` empty.
5. **Crop the frame** as `procedure.md` says, when `frame` is not
   `null`, around what the action is about. Otherwise `"crop": null`.
6. **Write `actions/<n>.json`**, where `<n>` is the trigger's number:

   ```json
   {
     "number": 3,
     "action": "Send the signed contract to the bank",
     "owner": "Ana",
     "due": "Tuesday",
     "raised_by": "Bo",
     "at": 412.5,
     "crop": null,
     "transcript": [
       {"speaker": "Bo", "at": 412.5, "text": "Kaiku action for Ana, send the contract by Tuesday."}
     ]
   }
   ```

## What is done

Write `ticks.json`, a list with one entry for each open action in
`actions-open.json` that the meeting reports as finished:

```json
[
  {"id": "7", "status": "done", "quote": "the contract went to the bank yesterday"}
]
```

- **A "Kaiku done" trigger** says an action is finished. Find which open
  action it means from what was said.
- **An open action reported finished without a trigger** counts too, but
  only when what was said leaves no doubt.
- **When it is unclear**, such as "nearly done" or a guess at which
  action was meant, write `"status": "unsure"`. Kaiku notes it on the
  row for a person to decide, and leaves it open.
- **`quote` is copied word for word** from the transcript: the words that
  show it is done. `kaiku check` refuses a quote that was not said.
- **`id` must be in `actions-open.json`.** An action raised in this
  meeting cannot be ticked in it.

With nothing finished, write an empty list, `[]`.

## When everything is written

Run `uv run kaiku check <meeting folder> --business`. If it names a
problem, fix that file and run it again. Then stop: `kaiku process`
writes the sheet itself.
