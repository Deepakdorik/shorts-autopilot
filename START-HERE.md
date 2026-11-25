# Sach Mein Science: Start Here

**Last updated:** 25 Nov 2026

**Current status: it works.** The first private Short was made and uploaded on 25 Nov 2026 (commit `90a1512`): [Atom jitna chota black hole poore taare ko kaise phaad sakta hai?](https://www.youtube.com/shorts/2KbrQXezD8s) (video `2KbrQXezD8s`). On 25 Nov 2026 you decided to go **public** directly.

## How to restart with Claude

Open Claude Code in `C:\Users\Admin\Documents\shorts-autopilot` and paste:

```text
Read START-HERE.md and continue from "Resume here". Do not ask me to paste keys or tokens in chat.
```

## Resume here

### Step 1: Go public

1. Delete the `PRIVACY_STATUS` variable in [GitHub variables](https://github.com/Deepakdorik/shorts-autopilot/settings/variables/actions). From the next run, Shorts post publicly at about **9:17 AM and 7:17 PM India time**.
2. The first Short is still private: in [YouTube Studio](https://studio.youtube.com), open it, set **Visibility** to **Public** and save.
3. To go back to private uploads at any time, add the variable again: name `PRIVACY_STATUS`, value `private`.

### Step 2: Read the weekly review

Every 7 days a run reads each Short's views, likes and comments, works out what the best ones share, and writes a plan for the next 7 days. Open [`state/weekly-report.md` on GitHub](https://github.com/Deepakdorik/shorts-autopilot/blob/main/state/weekly-report.md) to read it. The first one appears about **2 Dec 2026**, once at least 3 Shorts are 2 days old.

How the plan is used, and what it can never change:

- It steers topic areas, hooks and title style, and shows the best formats more often (at most every other video).
- Weak formats still appear about once in 10 videos, so the channel never looks repetitive.
- It cannot switch off the fact-check, the blocked topics, the honest-title rule or the no-repeat check.

### What stops repeats

- A news story used once is never used again.
- A topic or title sharing 60% or more of its key words with any earlier Short is rejected (`REPEAT_SIMILARITY` in `autopilot/config.py`).
- Gemini sees every past topic and title, not just recent ones.

### Titles and hashtags

- Titles: 35 to 60 characters, surprising detail and keyword first, honest, no hashtags or ALL CAPS.
- The description starts with 2 or 3 topic hashtags (for example `#BlackHole`), then `#Shorts #ScienceInHindi #SachMeinScience`. YouTube shows the first 3 above the title.

### If a run fails

Open the run, then **make-and-upload**, then **Make and upload one Short**, and read the last lines:

| Log shows | Meaning | What to do |
|---|---|---|
| `API_KEY_INVALID` or "API key not valid" | The saved key is wrong | Create a new key in [AI Studio](https://aistudio.google.com/apikey) and update the `GEMINI_API_KEY` secret |
| `INVALID_ARGUMENT` naming a field | The request format is wrong | Fix the request in `ask()` in `autopilot/brain.py`, test, push, rerun |
| `PERMISSION_DENIED` | The key's project cannot use the model | Check the key's project in AI Studio. Do not enable billing |
| 404 or 429 on every model | Model retired or free limit reached | Update `TEXT_MODELS` in `autopilot/config.py`, or wait for the limit to reset |
| 503 "high demand" on every model, and `generateContent also failed` | Google's free models are overloaded | Not a code bug. The next scheduled run usually works. If it lasts more than a day, check [AI Studio](https://aistudio.google.com) for newer free models |
| `generateContent also failed: 400 ...` | The fallback request format is wrong | Fix the fallback in `ask()` in `autopilot/brain.py` using the logged reason |
| `Voice request failed` | Script worked, voice failed | Fix `_gemini()` in `autopilot/voice.py` using the logged reason |
| `Rejected by fact-check` 3 times | Safety check blocked the script | Nothing is posted. If it repeats, review the rejection reasons |
| YouTube `invalid_grant` or token error | YouTube sign-in expired | Run `autopilot.connect` (below) and update the `YOUTUBE_TOKEN_JSON` secret |

- **To pause all runs:** open [Daily Shorts](https://github.com/Deepakdorik/shorts-autopilot/actions/workflows/daily-shorts.yml), click `...`, then **Disable workflow**.
- Each run commits `Record uploaded Short` to GitHub. Run `git pull` before changing code on this PC.

## Progress

**Done**

- [x] Channel created: Sach Mein Science, `@SachMeinScience`
- [x] Free Gemini API key created
- [x] Google Cloud project `sach-mein-science` created with **no billing**
- [x] YouTube Data API v3 enabled
- [x] Google sign-in app published to **In production**
- [x] Home, privacy and terms pages live
- [x] YouTube connected and checked live against `@sachmeinscience`
- [x] Code pushed to the private GitHub repo
- [x] `GEMINI_API_KEY` and `YOUTUBE_TOKEN_JSON` saved in GitHub Secrets
- [x] `PRIVACY_STATUS=private` set on GitHub

**Worked in the real GitHub run (25 Nov 2026)**

- [x] Install, YouTube sign-in and channel lock
- [x] Popular YouTube titles and science news
- [x] Gemini topic, script and fact-check (after Google's 503 busy spell; fallback added in `90a1512`)
- [x] Gemini Hindi voice
- [x] Full video render and private YouTube upload
- [x] Upload history saved back to GitHub (`state/history.json`)

**Not proven yet**

- [ ] Your review of voice, captions and facts
- [ ] Two scheduled runs in one day
- [ ] Public posting
- [ ] First weekly review (about 2 Dec 2026)

## What this project does

Each run makes one 35 to 50 second Hinglish science Short:

1. Reads popular YouTube titles and current science news.
2. Gemini picks a new topic with at least 2 readable sources.
3. Gemini writes the script in one of 7 rotating formats.
4. Code checks it, then a separate step fact-checks it against the sources.
5. If it fails 3 times, **nothing is posted**.
6. It adds the Hindi voice, an original animation, music and captions.
7. It uploads only to `@SachMeinScience`, with sources in the description.

## Accounts and links

| Item | Where |
|---|---|
| YouTube channel | [@SachMeinScience](https://www.youtube.com/@SachMeinScience) |
| Private code repo | [Deepakdorik/shorts-autopilot](https://github.com/Deepakdorik/shorts-autopilot) |
| Public pages repo | [Deepakdorik/sach-mein-science](https://github.com/Deepakdorik/sach-mein-science) |
| Public site | [deepakdorik.github.io/sach-mein-science](https://deepakdorik.github.io/sach-mein-science/) |
| Google Cloud project | [sach-mein-science](https://console.cloud.google.com/auth/overview?project=sach-mein-science) |
| Gemini keys | [AI Studio](https://aistudio.google.com/apikey) |
| GitHub secrets | [Actions secrets](https://github.com/Deepakdorik/shorts-autopilot/settings/secrets/actions) |

Use the Google account that owns Sach Mein Science. The older **Deepak** channel (`@bgminews7424`) must stay separate.

## Rules to keep

- **Keep it ₹0.** Never click Upgrade, Enable billing or Set up billing in Google.
- **Never share secrets.** Do not paste keys or tokens in chat, and never commit the `secrets/` folder.
- **Keep the code repo private.** The public repo holds only the 4 website files.
- **Do not touch** the existing `deepakdorik.github.io` repo.
- **Stay within YouTube's rules:** 2 Shorts a day, one niche, varied formats, no reposted clips, no misleading titles.
- **Blocked topics:** health, money, politics, religion, tragedies and real people.

Views and monetization are not guaranteed. Free Gemini limits can change, and a hands-off AI channel can still be limited by YouTube.

## Project map

| Path | Purpose |
|---|---|
| `autopilot/config.py` | Channel, topic, models, voice and sources |
| `autopilot/run.py` | Runs the full process |
| `autopilot/brain.py` | Gemini topic, script and fact-check |
| `autopilot/errors.py` | Safe Gemini error messages |
| `autopilot/sources.py` | News and Wikipedia |
| `autopilot/trends.py` | Popular YouTube titles |
| `autopilot/quality.py` | Script and topic checks |
| `autopilot/voice.py` | Hindi voice |
| `autopilot/render.py` | Animation, captions, music and video |
| `autopilot/youtube.py` | Channel lock and upload |
| `autopilot/connect.py` | One-time YouTube sign-in |
| `autopilot/history.py` | Stops repeats and double posts |
| `autopilot/strategy.py` | Weekly views review and next week's plan |
| `state/` | Upload history, weekly strategy and report (saved by each run) |
| `.github/workflows/daily-shorts.yml` | Twice-daily schedule |
| `site/` | Copy of the public pages |
| `secrets/` | Local keys, never uploaded |
| `README.md` | Full setup guide |

## Useful commands

Run the tests:

```powershell
.venv\Scripts\python -m unittest discover -s tests -t .
```

Make a silent sample video without uploading:

```powershell
$env:TTS_PROVIDER='dry'; .venv\Scripts\python -m autopilot.run --fixture fixtures/sample.json
```

Reconnect YouTube if the sign-in stops working:

```powershell
.venv\Scripts\python -m autopilot.connect
```

Copy the YouTube token for the GitHub secret, without displaying it:

```powershell
Get-Content "C:\Users\Admin\Documents\shorts-autopilot\secrets\token.json" -Raw | Set-Clipboard
```
