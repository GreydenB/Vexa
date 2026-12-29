# Vexa desktop agent

## What changed

Vexa is still the existing Python/Qt voice assistant. The desktop agent now
handles a user request as a small sequence of observations and actions:

1. The model receives the user's request and its existing short conversation.
2. `observe_window` reads the *active* Windows accessibility controls on demand
   (for example `Button | Save`). There is no continuously running vision model.
   `read_text` retrieves actual content from a selected Edit or Document through
   Windows TextPattern; the control list alone contains only labels.
   `italicize_text` selects a unique phrase (or the whole document) and uses
   Markdown syntax in `.md` files or the italic shortcut in Word/Google Docs.
   Plain-text editors cannot display italics, so that tool leaves them alone.
3. The model chooses a named control, or `type_text` in an Edit field or Document
   such as a code editor. Edits replace a short field; Documents receive text
   at the caret, with keyboard metacharacters escaped. The local
   Windows code performs the action; it does not send Python code from the model
   to a shell.
4. The result goes back to the model via `previous_response_id` and
   `function_call_output`. It can observe the changed window and continue.
5. If the control tree does not expose the task, `inspect_screen` sends a
   screenshot of the active window. An image-based `click_point` accepts image
   coordinates (top-left = 0,0), converts them to desktop coordinates, and
   requires an explicit on-screen Yes/No confirmation for that specific click.
6. The model finishes with a short answer. Vexa's existing voice and overlay
   speak/display it.

The app stays open, but the desktop agent makes **no model calls while idle**.
Each user request is capped at 12 model requests, with a 25-second timeout for
any individual API call. The pop-up stop command interrupts between calls.
An in-flight API request may take up to its timeout before stopping.

## Why these choices

| Choice | Benefit | Tradeoff |
| --- | --- | --- |
| Accessibility controls first | Text is cheaper and usually more stable than interpreting screenshots and pixel positions. | Some apps expose little or no accessible information. |
| Screenshots only when needed | Vexa can still handle visual-only interfaces. | Screenshots incur vision usage and the agent may need another round trip per action. |
| Model picks one action at a time | Vexa can check the result and recover from changed screens. | A long task uses multiple paid requests. |
| Short-lived control IDs | Stale controls fail instead of clicking an unrelated button. | The model must observe again after actions. |
| Confirm pixel clicks; block named send/delete/buy controls | Avoid accidental irreversible actions. | The user must finish those actions manually. A visual click requires a confirmation. |
| Existing GPT-5.4 model | Keeps Vexa's current API choice and voice interface intact. | Model calls are still billed; this does not provide Skydive's live-video latency. |

Browser pages are currently read through Windows accessibility when available.
This does **not** include a direct Playwright/DOM connection to an already-open
personal browser. The old pop-up screenshot feature still works separately.
Amazon Ergo is not used: it is a text-only model and too large for a typical PC
to run locally. A smaller local model could later help with screenshot fallback
after measuring this PC's GPU and RAM, but Windows accessibility is already
local and requires no vision inference.

## Run on Greyden's Windows computer

1. In a Python virtual environment, run `pip install -r requirements.txt`.
2. Keep the existing `.env` with `OPENAI_API_KEY`, then run `python vexa.py`.
3. Try an accessible, reversible task first: open Notepad, ask Vexa to identify
   its active window, then ask it to type a short line in the edit field.
4. Test the stop button while it is in the middle of a task. Test a page that
   needs `inspect_screen` and confirm that the click prompt appears.

Automated tests run without Windows or API calls:

```bash
python -m unittest discover -s tests -v
```

**Windows testing is still required.** This work was developed on Linux, so
the actual UI Automation behavior, Qt confirmation dialog, microphone, and
multi-monitor coordinates have not been exercised on Greyden's PC.

## Voice and cost still to address

The voice layer still records utterances, transcribes them, and generates TTS
after the agent completes. It is **not** full-duplex realtime voice. The
existing optional cloud wake-word transcription can also incur API charges
when it detects room audio; use the pop-up or hotkey for predictable idle cost.
After desktop actions work on Windows, migrate the voice layer to the Realtime
API with audio interruption. The currently selected `gpt-4o-mini-tts` is due
for retirement on January 6, 2027, so a full migration is more useful than
optimizing the old file-based TTS further.

The model receives UI text and screenshots only when a task asks it to inspect
them. A screenshot can contain private information. Vexa does not write those
images to a new local log; the existing screenshot pop-up and audio recordings
retain their previous behavior.
