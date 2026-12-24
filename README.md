# Daily Music Journal — Spotify → ListenBrainz → Telegram

Run a personal daily music journal in the cloud with Python. This revision replaces Last.fm (whose history-reading API now requires a paid Pro subscription) with the free, public ListenBrainz service. It runs at midnight Singapore time, summarises the previous day, and includes the winning song's available album cover and Spotify link.

**Expected additional cost: S$0** within GitHub's included Actions usage and API quotas. No paid database, server or always-on PC is needed. Set a zero-spend limit for GitHub Actions if you do not want any additional charges, and monitor your included usage.

**Privacy:** ListenBrainz publishes user listening history under CC0. Anyone may view the profile and download its data, including song titles and listening timestamps. Use a separate username if you do not want the profile to be immediately associated with your identity. This does not make it anonymous. Your Telegram bot token and GitHub secrets must remain private.

## 1. Connect Spotify to ListenBrainz

1. Open https://listenbrainz.org/ and create or log into a MusicBrainz account. ListenBrainz uses MusicBrainz accounts. Verify your email when requested.
2. Navigate to **Add Data** (https://listenbrainz.org/add-data/) and look for the Spotify account connection for automatic listen submission. You can also go to the account settings' music-services connection page: https://listenbrainz.org/settings/music-services/details/
3. Select Spotify, authorize your own Spotify account, and enable automatic import of your listening history if that is an option. You already have Spotify Premium Family, so use your individual member account.
4. Play a few songs normally and check the **Listens** tab of your ListenBrainz profile. Spotify imports can be delayed; check that the completed listens successfully appear before testing the GitHub program.
5. Note your exact MusicBrainz/ListenBrainz username. The program reads public listening history; you do not need a ListenBrainz API key, a user token, a Last.fm subscription, or a Spotify developer app.

Only connect Spotify as an automatic source for this project. Do not also import the same Spotify listening via Last.fm, because that can create duplicate records in ListenBrainz. Your separate Last.fm connection can be left alone or disconnected; this project does not read it.

## 2. Create a Telegram bot and add it to your existing channel

1. Open the official **@BotFather** in Telegram: https://t.me/BotFather.
2. Send `/newbot`.
3. Choose a display name, then a unique username ending in `bot`.
4. Copy the authentication token. Keep this token private.
5. Open your existing Telegram channel, go to the administrator settings, and add your new bot. Grant **Post Messages** permission and only other rights required by Telegram.

### Find your channel ID

- **Public channel:** use its username including the @ sign, such as `@my_music_journal`.
- **Private channel:** add the new bot as administrator and post a fresh temporary message in your channel. Open a terminal in the extracted project folder and run:

      python get_channel_id.py

  On Windows, use `py get_channel_id.py` if `python` is not recognized. Paste the bot token at the hidden prompt. The helper shows the channel title and numeric ID (commonly beginning with `-100`). Copy the entire ID. If the helper does not see the channel, check bot admin status and post a new message. This helper is intended for a fresh bot not also using a webhook or another update consumer.

Do not share your bot token with other bots or put it into a browser URL. Delete the temporary channel message after obtaining the ID if desired.

## 3. Upload the project to GitHub

Create a new **private** repository called `daily-music-journal`. Keep it separate from other projects.

Upload the contents of the extracted ZIP, including the hidden directory `.github/workflows/`. The root of your repository should look like this:

    daily-music-journal/
    ├── .github/
    │   └── workflows/
    │       └── daily-journal.yml
    ├── .gitignore
    ├── journal.py
    ├── get_channel_id.py
    ├── test_journal.py
    └── README.md

If you already downloaded the previous Last.fm version, replace its files with this revision; the project no longer uses that API.

### Option A: GitHub website

Create the private repository with a README. Upload the Python files and provided README. Create the workflow file at the exact path `.github/workflows/daily-journal.yml`, copying the included file contents. Commit all files to the default branch (usually `main`). Verify that the workflow appears in the repository's Actions tab.

### Option B: Git from your terminal

If you use Git locally, create an empty GitHub repo (no initial README), extract the ZIP, then open a terminal inside the extracted directory:

    git init
    git add .
    git commit -m "Add daily music journal"
    git branch -M main
    git remote add origin https://github.com/YOUR_USERNAME/daily-music-journal.git
    git push -u origin main

Replace YOUR_USERNAME with your GitHub username. Follow GitHub's authentication prompts if needed. Do not store credentials in the project folder.

## 4. Configure repository secrets

Open **Settings → Secrets and variables → Actions → Secrets → New repository secret**. Add these three secrets individually:

| Secret name | Value |
|---|---|
| LISTENBRAINZ_USERNAME | Your MusicBrainz/ListenBrainz username (not your email) |
| TELEGRAM_BOT_TOKEN | The token from BotFather |
| TELEGRAM_CHAT_ID | @channelusername or the numeric channel ID |

There is no Last.fm API key or Spotify developer secret. If you configured the previous version, those old secrets are no longer used and can be removed from this project's repository.

Optional: under the **Variables** tab (not Secrets), set repository variable `TOP_N` from 1 to 10 to customize the length of the top-track list. Default = 5.

Never paste tokens in public code, chat messages, screenshots, repository comments or console logs. Rotate any exposed token.

## 5. Test without posting

1. Confirm ListenBrainz recorded some Spotify listening activity. For a report with real data, use a completed calendar day with recorded activity. The program may report no data for yesterday if you connected today.
2. Open your repository → **Actions → Daily Music Journal → Run workflow**.
3. Leave report date blank to preview yesterday, or enter a completed date in YYYY-MM-DD format.
4. Keep **Actually post to Telegram** unchecked, and click Run workflow.
5. Open the completed job → **Create daily journal** to see the report and detected artwork URL (when available). The job also runs offline tests. Preview reports may appear in your private repository logs, so keep those logs private.

Once the preview works, manually run the workflow again with **Actually post to Telegram** checked. Confirm the message arrives. Scheduled runs post automatically.

## 6. Automatic daily posting

The included cron schedule runs daily at 16:00 UTC — **12:00 AM Singapore time (midnight)** the following day. It reports the completed Singapore calendar day from 00:00 inclusive to the next midnight exclusive.

A GitHub-hosted runner executes the code, so your own computer can stay off. GitHub's free scheduler can start late or occasionally drop a job, especially at the top of the hour. ListenBrainz's Spotify importer may also synchronize recent or offline listening after midnight. Consequently, the scheduled report is based on whatever records have arrived at run time; exact midnight delivery and completely up-to-the-second counts are not guaranteed.

If a daily report is missing or incomplete, check GitHub Actions and your ListenBrainz history. Preview a rerun for the completed date and check the Telegram channel before republishing. A publish rerun can create a duplicate post: the first version does not keep persistent send history. If a Telegram request timed out, it may have delivered despite the lost response.

## 7. Album cover and links

The most-played track's matched cover is obtained via the MusicBrainz Cover Art Archive using ListenBrainz metadata. The bot sends the photo with the daily summary as its caption when available, and credits the source. A catalog mapping may select a release in the same release group rather than the exact Spotify edition. If there is no usable cover or Telegram definitively rejects the photo, the report is sent as text only.

A long report beyond Telegram's 1,024-character photo-caption limit is sent as a photo and short winning-song caption followed by the full text. Direct Spotify track links are included when available in the recorded or mapped data; there is no Spotify Web API dependency.

## Example output (fictional data)

The winning song's album artwork appears above the report when available.

    🎧 Daily Music Journal | 24 Dec 2026

    🏆 Most played song
    Track A — Artist A
    12 recorded plays

    🎵 Top tracks
    1. Track A — Artist A · 12
    2. Track B — Artist B · 7
    3. Track C — Artist C · 5

    👤 Most played artist
    Artist A · 15 plays

    📊 Total recorded plays: 47
    🎶 Unique tracks: 23
    🎤 Unique artists: 15

    Source: ListenBrainz • Singapore time

The program groups tracks by case-normalized artist and title (identically named editions may be combined). A tied winner is explicitly noted; ties are displayed in a consistent alphabetical order. Counts are recorded listens, not every skipped playback, and no exact listening minutes are calculated. The intended account receives Spotify listens only; if you add another music source, those records will also be counted.

## Local testing (optional)

Requires Python 3.10+; standard library only. Open a terminal in the extracted folder.

    python -m unittest -v test_journal.py

The 16 tests use offline synthetic inputs to verify date boundaries, bounded pagination, missing/invalid histories, calculation, album art and Spotify link handling, and Telegram fallback.

Windows machines lacking IANA time zone data may need `py -m pip install tzdata` if they get ZoneInfoNotFoundError. GitHub's Ubuntu runner already has timezone data.

To do a local API dry run, set the environment variable `LISTENBRAINZ_USERNAME` to your username, then run:

    python journal.py --dry-run

With Telegram variables configured, `python journal.py` sends yesterday's report. You may choose a completed day with `--date YYYY-MM-DD`. Use the GitHub Actions preview to avoid keeping sensitive tokens in terminal history.

## Troubleshooting

| Symptom | Check |
|---|---|
| Missing username | Check the LISTENBRAINZ_USERNAME repository secret spelling; use MusicBrainz username, not email. |
| No recorded plays | Check the ListenBrainz profile and Spotify automatic imports; select a completed day after connecting. Allow time for synchronization. |
| Duplicate plays | Avoid linking or importing both Last.fm and Spotify into ListenBrainz for the same listens. |
| Telegram HTTP 400 or 403 | Verify the exact channel ID and bot Post Messages permission. |
| Telegram timeout | Check the channel before republishing; delivery may already have occurred. |
| Cover unavailable | MusicBrainz may not have artwork or metadata for that release. The journal falls back to plain text. |
| No daily run | Verify the workflow is in the default branch, Actions is enabled, your GitHub usage budget has not been exhausted, and wait for possible scheduling delays. |

## Official references

- ListenBrainz free service: https://listenbrainz.org/donate/
- ListenBrainz public-data terms: https://listenbrainz.org/terms-of-service/
- Connect listening services: https://listenbrainz.org/add-data/
- Listening history API: https://listenbrainz.readthedocs.io/en/latest/users/api/core.html
- ListenBrainz track and cover metadata: https://listenbrainz.readthedocs.io/en/latest/users/json.html
- Telegram Bot API: https://core.telegram.org/bots/api#sendphoto
- Telegram bot setup: https://core.telegram.org/bots/features#botfather
- GitHub Actions scheduling: https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule
- GitHub Actions billing: https://docs.github.com/en/billing/concepts/product-billing/github-actions
- GitHub Actions secrets: https://docs.github.com/en/actions/how-tos/write-workflows/choose-what-workflows-do/use-secrets
