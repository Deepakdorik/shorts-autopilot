# Sach Mein Science: Shorts Autopilot

Publishes 2 original Hinglish science Shorts a day, at about 9:17 AM and 7:17 PM India time, using **free services only**. After the one-time setup below, it runs on GitHub even when your PC is off.

**Suggested channel name:** Sach Mein Science (`@SachMeinScience`). The handle was unused on 22 Nov 2026.

## What it uses, all at ₹0

| Job | Free service | Card needed? |
|---|---|---|
| Science news and facts | NASA, ScienceDaily, Live Science, Science News, Wikipedia | No |
| Topic, script and fact-check | Gemini API free tier | No |
| Hindi voice | Gemini text-to-speech free tier | No |
| Animation, captions, music | Made by this code | No |
| Upload | YouTube Data API | No |
| Daily schedule | GitHub Actions, private repository | No |

**Never click "Upgrade", "Enable billing" or "Set up billing"** in Google. Without billing, Google cannot charge you. If a free limit is reached, that day's Short is skipped.

## What happens for each Short

1. Reads popular YouTube titles and current science news. It never copies a video.
2. Gemini picks a new topic that has at least 2 readable sources.
3. Gemini writes the script in one of 7 rotating formats.
4. Code checks the script, then a separate step fact-checks it against those sources.
5. If it fails 3 times, **nothing is posted** and GitHub emails you.
6. It adds the Hindi voice, a new animation, original music and captions.
7. It uploads to your channel with sources in the description.

## One-time setup (about 20 minutes)

You must do these steps yourself, because they need your own sign-in.

### 1. Create the channel

On YouTube, create a channel named **Sach Mein Science** with the handle `@SachMeinScience`.

### 2. Free Gemini key

1. Open [aistudio.google.com/apikey](https://aistudio.google.com/apikey) and sign in.
2. Click **Create API key** and keep it safe. Do not add billing.

### 3. YouTube access

In [console.cloud.google.com](https://console.cloud.google.com), **without turning on billing**:

1. Create a project.
2. Enable **YouTube Data API v3**.
3. Open **Google Auth Platform**, choose **External**, and add your email.
4. Under **Audience**, click **Publish app** so that it is **In production**. If you leave it in Testing, the sign-in expires after 7 days and uploads stop.
5. Create an **OAuth client** of type **Desktop app** and download its JSON file.
6. Save that file as `secrets/client_secret.json` in this folder.

Then run this in this folder:

```powershell
.venv\Scripts\python -m autopilot.connect
```

Sign in with the account that owns the channel and choose the channel. Google may say the app is unverified. It is your own app, so click **Advanced**, then continue.

### 4. Put it on GitHub

Create a new **private** repository on GitHub, then run:

```powershell
git init -b main
```

```powershell
git add .
```

```powershell
git commit -m "Shorts autopilot"
```

```powershell
git remote add origin https://github.com/YOUR-NAME/YOUR-REPO.git
```

```powershell
git push -u origin main
```

Your keys are in `.gitignore`, so they are not uploaded. In the repository, open **Settings > Secrets and variables > Actions** and add:

| Type | Name | Value |
|---|---|---|
| Secret | `GEMINI_API_KEY` | Your Gemini key |
| Secret | `YOUTUBE_TOKEN_JSON` | Everything inside `secrets/token.json` |
| Variable | `PRIVACY_STATUS` | `private` (for the first test only) |

### 5. Test once, then go live

1. Open **Actions > Daily Shorts > Run workflow**.
2. Watch the private video in YouTube Studio. Check the voice, captions and facts.
3. If it is good, **delete the `PRIVACY_STATUS` variable**. From then on, Shorts are public.

## Limits of the free version

- Google can change or cut free limits without notice. If that happens, Shorts are skipped until the limit resets, and you are not charged.
- Google does not publish a daily free limit for these models. Each Short uses about 3 to 9 text requests and 1 voice request.
- On the free tier, Google may use prompts and outputs to improve its products. This system sends only public science text, so keep personal details out of `config.py`.
- The free tier has no live Google Search, so facts are checked only against the collected sources.

## YouTube rules this follows

| Rule | How it is handled |
|---|---|
| [Spam policy](https://support.google.com/youtube/answer/2801973): no mass-produced similar AI content | 2 a day, one niche, rotating formats, visuals and music made per video |
| [Monetization policy](https://support.google.com/youtube/answer/1311392): no generic or reused content | No reposted clips or read-out articles; each Short has its own angle and comparison |
| Misleading titles | Fact-check compares the title with the content |
| [AI disclosure](https://support.google.com/youtube/answer/14328491) | Animations are not realistic; the description still states that AI tools were used |
| Copyright | No downloaded clips or songs |
| Sensitive topics | Health, money, politics, religion, tragedies and real people are blocked |

**No automation can guarantee views or monetization.** YouTube reviews channels for human value, and a fully hands-off AI channel can still be refused or limited. Watching a few videos each week is your best protection.

## Everyday controls

- **Pause:** Actions > Daily Shorts > `...` > Disable workflow.
- **Change times:** edit the two `cron` lines in `.github/workflows/daily-shorts.yml`. They use UTC.
- **Change topic or formats:** edit `autopilot/config.py`.
- **Failures:** GitHub emails you. A failed run posts nothing, and the next run tries again.

## Local checks

```powershell
.venv\Scripts\python -m unittest discover -s tests -t .
```
