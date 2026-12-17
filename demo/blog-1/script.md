# One-minute walkthrough: "52 Ways I Specify and Verify Agents"

> Page: https://www.s-anand.net/blog/52-ways-i-specify-and-verify-agents/ (local copy in `index.html`, CC0).
> Presenters: Anand and Trump, each with a cloned voice (OmniVoice) and a lip-synced face (MuseTalk), labelled AI-generated.
> The presenter is never named. `demo/tools/narrate.py` reads the **Say** lines (Anand at `--speed 1.25`, Trump at `--speed 0.95`: his cloned voice is much faster); `scenes.js` does what the **Show** lines describe.
> Numbers are written as words so the voice reads them cleanly. About 115 words: 46 s with Anand, 35 s with Trump.

## 1. What this is

### intro-1
Say: This post ranks fifty-two ways to tell A.I. agents what to do, and to check their work.
Show: Spotlight on the title, then title and summary. Marker on "52 techniques". Callout counts to 52: "30 to specify, 22 to verify".

### intro-2
Say: They come from eleven thousand real prompts.
Show: Scroll to the method paragraph. Marker on "searched over 11,000 prompts". Callout counts to 11,000.

## 2. Telling it what to do

### specify-1
Say: Thirty ways to specify. The top three: say where to save it, give the output format, point to the right source.
Show: The specification chart grows to fill the screen. A ring on each of the top three cards (#1, #2, #3) as it is named.

### specify-2
Say: Each one removes a guess.
Show: Back on the page: spotlight on the top-three list, each title marked.

### specify-3
Say: Further down: just say continue, so you can review each step.
Show: Spotlight on item 30, "Just say “Continue”", marked.

## 3. Checking the work

### verify-1
Say: Twenty-two ways to verify. Run it for real, stage before it's irreversible, and check the checker.
Show: The verification chart grows to fill the screen. A ring on "Run it for real" (#1), "Stage before it's irreversible" (#2), then "Check the checker" (#3).

### verify-2
Say: That last one is the surprise: a wrong test makes agents break working code.
Show: Back on the page: spotlight on the paragraph after the top three. Marker on "#3 was initially a surprise to me", then "break correct code" in red.

### verify-3
Say: Also: flag the guesses, and fail loudly.
Show: Spotlight on "Flag the guesses", then on "Fail loudly" in red, each marked.

## 4. Try it

### close-1
Say: Best tip? Paste this prompt into your agent, and it tells you which ones you miss.
Show: Spotlight on the prompt to paste, with a callout. End card.
