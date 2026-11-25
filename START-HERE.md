# Sach Mein Science: Start Here

**Last updated:** 25 Nov 2026

**Current status: setup is done, but no Short has been made or uploaded yet.** Private test run #8 (commit `b559e19`) reached Google fine, but every free Gemini model answered **503 "high demand"** for about 5 minutes, so nothing was made. `gemini-2.5-flash` also answered 404 (retired for new users). Your key and request were accepted; Google was just overloaded.

## How to restart with Claude

Open Claude Code in `C:\Users\Admin\Documents\shorts-autopilot` and paste:

```text
Read START-HERE.md and continue from "Resume here". Keep uploads private until I approve going public. Do not ask me to paste keys or tokens in chat.
```

## Resume here

### Step 1: Push the pending fix

These changes are on this PC but **not on GitHub yet** (all 18 tests pass):

- `autopilot/config.py`: removed retired `gemini-2.5-flash`; busy retries now wait 1, 3 and 7 minutes (about 11 minutes in all)
- `autopilot/brain.py`: when a model answers 503 busy, the same model is tried on Google's older `generateContent` endpoint before moving on
- `tests/test_pipeline.py`: tests for that fallback
- `START-HERE.md`

Run these in the project folder:

```powershell
.venv\Scripts\python -m unittest discover -s tests -t .
```

```powershell
git add autopilot/config.py autopilot/brain.py tests/test_pipeline.py START-HERE.md
```

```powershell
git commit -m "Fall back to generateContent when Gemini is busy"
```

```powershell
git -c credential.gitHubAuthModes=browser push
```

If GitHub asks you to sign in, use **Deepakdorik**, not Deepakd008-a11y.

### Step 2: Run the private test again

1. Open [Daily Shorts on GitHub](https://github.com/Deepakdorik/shorts-autopilot/actions/workflows/daily-shorts.yml).
2. Click **Run workflow**, keep `main`, and click **Run workflow** again.
3. Open the new run, then **make-and-upload**, then **Make and upload one Short**.

### Step 3: Act on the result

| Log shows | Meaning | What to do |
|---|---|---|
| `API_KEY_INVALID` or "API key not valid" | The saved key is wrong | Create a new key in [AI Studio](https://aistudio.google.com/apikey) and update the `GEMINI_API_KEY` secret |
| `INVALID_ARGUMENT` naming a field | The request format is wrong | Fix the request in `ask()` in `autopilot/brain.py`, test, push, rerun |
| `PERMISSION_DENIED` | The key's project cannot use the model | Check the key's project in AI Studio. Do not enable billing |
| 404 or 429 on every model | Model not available or free limit reached | Update `TEXT_MODELS` in `autopilot/config.py`, or wait for the limit to reset |
| 503 "high demand" on every model, and `generateContent also failed` | Google's free models are overloaded | Not a code bug. Rerun later (early morning India time is usually quieter). If it lasts more than a day, check [AI Studio](https://aistudio.google.com) for newer free models |
| `generateContent also failed: 400 ...` | The fallback request format is wrong | Fix the fallback in `ask()` in `autopilot/brain.py` using the logged reason |
| `Voice request failed` | Script worked, voice failed | Fix `_gemini()` in `autopilot/voice.py` using the logged reason |
| `Rejected by fact-check` 3 times | Safety check blocked the script | Rerun. If it repeats, review the rejection reasons |
| `Uploaded: https://www.youtube.com/shorts/...` | **It worked** | Go to Step 4 |

### Step 4: Review, then go public

1. Watch the private Short in [YouTube Studio](https://studio.youtube.com).
2. Check the Hindi voice, caption timing, animation, facts, title and sources.
3. Only when you are happy, delete the `PRIVACY_STATUS` variable in [GitHub variables](https://github.com/Deepakdorik/shorts-autopilot/settings/variables/actions).

After that, Shorts post publicly at about **9:17 AM and 7:17 PM India time**.

## Important right now

- **Scheduled runs are already on.** Until the error is fixed, they will fail and GitHub may email you. They cannot post publicly while `PRIVACY_STATUS` is `private`.
- **To pause them:** open [Daily Shorts](https://github.com/Deepakdorik/shorts-autopilot/actions/workflows/daily-shorts.yml), click `...`, then **Disable workflow**.
- **Last failed run:** [#8, 45444952782](https://github.com/Deepakdorik/shorts-autopilot/actions/runs/45444952782): all models 503 busy.

## Progress

**Done**

- [x] Channel created: Sach Mein Science, `@SachMeinScience`
- [x] Free Gemini API key created
- [x] Google Cloud project `sach-mein-science` created with **no billing**
- [x] YouTube Data API v3 enabled
- [x] Google sign-in app published to **In production**
- [x] Home, privacy and terms pages live
- [x] YouTube connected and checked live against `@sachmeinscience`
- [x] Code pushed to the private GitHub repo (latest on GitHub: `b559e19`)
- [x] `GEMINI_API_KEY` and `YOUTUBE_TOKEN_JSON` saved in GitHub Secrets
- [x] `PRIVACY_STATUS=private` set on GitHub

**Worked in the real GitHub run**

- [x] Install, YouTube sign-in and channel lock
- [x] Popular YouTube titles and science news

**Not proven yet**

- [ ] Gemini topic, script and fact-check
- [ ] Gemini Hindi voice
- [ ] Full video render on GitHub
- [ ] Real YouTube upload
- [ ] Upload history saved back to GitHub
- [ ] Two scheduled runs in one day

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
