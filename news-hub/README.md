# न्युज बेल · News Bell

A news website that runs itself. Every 15 minutes it:

1. **Collects** headlines from Nepali and world news feeds (16 to start with, in
   `feeds.yaml`), plus the official USGS earthquake and GDACS disaster feeds,
   and the notices on government offices' and political parties' own websites.
2. **Sorts** them into Nepal / World and seven sections: politics, economy,
   disaster & weather, sports, technology, health and entertainment. It uses
   English and Nepali keywords, or Claude when an API key is set. Claude also
   writes a short summary in English and Nepali for each story.
3. **Posts the news in digests** to Facebook and Instagram. At 06:30, 16:00,
   19:30 and 21:00 Nepal time (`digest.times`), 3 or 4 of the stories that at
   least two different outlets carry go out as a short Nepali video (a Reel
   of about 35 seconds, the headlines read aloud). If the video fails, they go out as one photo: a
   numbered list of headlines, each with a short detail. The post's text has
   each story's headline and detail, short and clear. From today's news only,
   none overnight. With the two full videos that makes 6 videos a day, as many
   as Facebook shows people (`config.yaml` has the numbers). Settings: `digest:` and `cards:` in
   `config.yaml` (`digest.format: photo` for photos; `digest.enabled: false`
   posts each story as its own card).
4. **Posts breaking news immediately**, as the same kind of post marked
   ताजा खबर. Breaking news is an emergency that two sources, or an official
   feed (a strong quake near Nepal, a GDACS red or orange alert), confirm.
5. **Posts government and party notices** from the offices' and parties' own
   websites, as cards labelled सरकारी सूचना or पार्टी विज्ञप्ति that name who
   issued them ("Government and party notices" below).
6. **Makes two full news videos a day**, at 14:00 and 18:00 Nepal time, 5 to
   8 minutes long. Each gathers today's news since the last one, never
   repeating a story, and the voice reads each story's headline and its detail
   in full (`bulletins.narrate: full`). Stories are added until the video is
   about 6.5 minutes (`target_minutes`), never more than 8 (`max_minutes`).
   They are in Nepali, vertical 1080×1920, and go to the Facebook Page as
   videos (Reels are at most 90 seconds) and to Instagram as Reels (and
   TikTok and YouTube once connected). Each video has:
   - an intro sting;
   - a live clock and the Bikram Sambat date;
   - the headline and summary, and a scrolling ticker;
   - a natural Nepali narrating voice over a music bed.
7. **Writes captions for each platform.** The Facebook post carries every
   story in full. TikTok gets the headlines and "विस्तृत विवरण: फेसबुकमा
   'News Bell' पेज हेर्नुहोस्" (full details: see the News Bell page on
   Facebook).
8. **Rebuilds the website.** The site is in English and नेपाली with a
   one-tap switch and a page per section, and it shows the latest videos and a
   JSON feed.

![Video frames: bulletin intro, a story, UP NEXT, an alert, and a Nepali bulletin](examples/video-frames.jpg)

The site shows headlines, short summaries and links to the original articles.
It never copies whole articles or photos. The videos use text only, with no
footage from news sites.

## Try it on your computer

```bash
sudo apt install ffmpeg fonts-noto-core espeak-ng libraqm0     # macOS: brew install ffmpeg espeak-ng libraqm
pip install -r requirements.txt

python -m newshub run --samples --bulletin    # made-up sample news; no internet needed
python -m newshub run --bulletin              # real feeds
```

Open `site/index.html` in a browser. Videos are written to `data/videos/`.
Nothing is posted unless you add `--publish`; without it, each post is printed.

Other options:
- `--no-video`: skip the videos (fast).
- `--no-ai`: keyword rules only.

## Put it online (free, on GitHub)

The news hub runs from this repository (`silent4-u/Manish8u`), in the
`news-hub/` folder. Its website becomes this repository's GitHub Pages site,
`https://silent4-u.github.io/Manish8u/`.

1. **Turn on Pages.** Go to the repository's Settings > Pages >
   Build and deployment and set Source to **GitHub Actions**.
2. **Add the workflow.** Copy `news-hub/deploy/news-hub.yml` to
   `.github/workflows/news-hub.yml`. Then merge it into the default branch,
   because GitHub runs scheduled workflows only from there.
3. **Edit `config.yaml`.**
   - `site.base_url`: the Pages address. It is already set for this repository.
   - `site.name` and `name_ne`: the channel's name.
   - `video.handles`: your social handle.
4. **Add the secrets** for the platforms you want (below) under
   Settings > Secrets and variables > Actions. A platform without its
   secrets is skipped.
5. **Test it.** Go to Actions > News Hub > Run workflow, tick "Make a bulletin
   now" and untick "Really post". The log shows each post it would make, and the
   site appears at your Pages address.

From then on it runs every 15 minutes by itself. Two things to know:
- GitHub often starts scheduled runs 5–30 minutes late. A bulletin is made by the
  first run up to 60 minutes after its time.
- GitHub pauses scheduled workflows in a repository with no commits for 60 days,
  and sends you an email first. Re-enable the workflow from the Actions tab.

## Connecting the platforms

Run the login helpers **on your own computer**. They print the tokens there.
Paste them only into the repository's secrets.

### YouTube (Shorts)

1. In [Google Cloud Console](https://console.cloud.google.com/), create a project
   and enable **YouTube Data API v3**.
2. Under APIs & Services > OAuth consent screen, set it up as External and add
   the `youtube.upload` scope. Then set the publishing status to **In production**.
   In "Testing", the login stops working after 7 days.
3. Under Credentials, create an OAuth client ID of type **Desktop app**.
4. Run `python -m newshub auth youtube` and log in with the channel's account.
5. Save these secrets: `YT_CLIENT_ID`, `YT_CLIENT_SECRET`, `YT_REFRESH_TOKEN`.

Limits:
- Uploads from a new, unverified API project are **private** until Google's API
  audit approves the project. Apply for it from the console.
- The default quota of 10,000 units a day covers about 6 uploads (check the
  current costs). Ask for more in the console if you add bulletins.

### TikTok

No computer setup is needed; the login runs on GitHub.

1. At [developers.tiktok.com](https://developers.tiktok.com/), create an app
   with **Login Kit** and the **Content Posting API**.
2. Add the scopes `user.info.basic`, `video.upload` and `video.publish`.
3. Add the redirect URI from `publish.tiktok.redirect_uri` in `config.yaml`
   (`https://silent4-u.github.io/Manish8u/auth.html`).
4. While the app is in sandbox, add your TikTok account as a **target user**.
5. Save the app's keys as the secrets `TIKTOK_CLIENT_KEY` and `TIKTOK_CLIENT_SECRET`.
6. Log in:
   1. Go to **Actions > TikTok login > Run workflow** and leave the box empty.
      The log prints a login link.
   2. Open the link, log in and allow access.
   3. Copy the **whole address** of the page you land on. It may show 404;
      that's fine.
   4. Run the workflow again with that address in the box, within a few
      minutes.

   The login is stored encrypted with the client secret, renews itself on
   each post, and lasts a year. To log in again, rerun the workflow.

TikTok gets a short caption: the headlines, then "for details, see the News
Bell page on Facebook" (`site.facebook`). TikTok captions can't hold the
full stories, and their links aren't clickable.

Choose a mode in `config.yaml`:
- **`mode: direct`** posts at once, with the caption. Until TikTok audits
  the app, those posts are visible **only to you**. The audit checks how
  creators review posts, and a fully automatic poster may not pass it.
- **`mode: draft`** sends each video to the TikTok app's inbox, where you add
  a caption and tap post. It needs no audit.

### Facebook Page and Instagram (Reels)

You need a Facebook **Page**. For Instagram, you also need an Instagram
**professional** account (Business or Creator) linked to that Page.

1. At [developers.facebook.com](https://developers.facebook.com/), create an app
   of type Business.
2. In the [Graph API Explorer](https://developers.facebook.com/tools/explorer/),
   pick your app and generate a user token with these permissions:
   - `pages_show_list`
   - `pages_read_engagement`
   - `pages_manage_posts`
   - `publish_video`
   - `business_management`
   - for Instagram: `instagram_basic` and `instagram_content_publish`
3. Run `python -m newshub auth facebook` and paste in the app ID, the app
   secret and that token.
4. Save these secrets: `FB_PAGE_ID` and `FB_PAGE_TOKEN` (the Page's own token
   from `me/accounts`, not the user token).

**Instagram** posts the same as the Page: the videos as Reels, and breaking
news and notices as photo posts. Instagram takes media only by web address:
- a photo is posted on the Page first, and Instagram gets that photo's address;
- a video is put on News Bell's GitHub Pages site at the end of the run, and the
  next run (about 15 minutes later) gives Instagram its address there.
  Instagram refuses Reels fetched from Facebook's own copy (error 2207076) and
  its direct upload, so **GitHub Pages must be on** for Instagram videos:
  Settings, Pages, Build and deployment, Source: **GitHub Actions**. Pages then
  serves only those videos, the TikTok login page and a plain front page; the
  full website only when `site.website` is true.

To turn Instagram on:
- make the Instagram account a professional account (Instagram app: Settings,
  Account type and tools, Switch to professional account);
- link it to the Page (the Page's Settings, Linked accounts, Instagram);
- make the Page token with `instagram_basic` and `instagram_content_publish`
  as well.

The linked account is found from the Page by itself (`IG_USER_ID` only overrides
it). Captions are cut to Instagram's 2,200 characters at a whole story, ending
with where to read the rest. Instagram limits how many posts an account can
publish through the API each day.

The Page token doesn't expire. While the app is in development mode it can post
to Pages you manage; Meta's app review is needed only to post for other people.
Instagram caps how many posts an account can publish through the API each day.

### The narrating voice

Videos are narrated by a natural-sounding voice, never a robotic one:

- **Piper** (free, the default) downloads its voices from Hugging Face on the
  first run and keeps them cached. English uses `en_US-ryan-high` and Nepali uses
  `ne_NP-google-medium`. You can change them under `video.voice.piper` in
  `config.yaml`; the [voice samples](https://rhasspy.github.io/piper-samples/)
  page lets you listen first.
- **Azure neural voices** sound the most like a TV newsreader and include
  real Nepali voices: `ne-NP-SagarNeural` (male) and `ne-NP-HemkalaNeural`
  (female). Azure has a free monthly allowance that easily covers four
  bulletins a day.
  1. In the [Azure portal](https://portal.azure.com/), create a **Speech**
     resource. The free F0 tier is enough.
  2. Save its key and region (e.g. `centralindia`) as the secrets
     `AZURE_SPEECH_KEY` and `AZURE_SPEECH_REGION`.

  When those secrets are set, Azure is used automatically.

If no natural voice is available, the video has music and on-screen text only.
Set `video.voice.allow_robotic: true` to use the robotic espeak-ng voice instead.

### Optional

- **Telegram**: create a bot with @BotFather and add it to your channel as an
  admin. Then set `telegram.enabled: true` and save `TELEGRAM_BOT_TOKEN` and
  `TELEGRAM_CHAT_ID` (e.g. `@yourchannel`). `TELEGRAM_ADMIN_CHAT_ID` is where
  review mode sends alerts.
- **X**: set `x.enabled: true` and save `X_API_KEY`, `X_API_SECRET`,
  `X_ACCESS_TOKEN` and `X_ACCESS_SECRET`. Posting through X's API may need a
  paid plan.
- **Claude** (the short detail under each headline): save `ANTHROPIC_API_KEY`
  (from [console.anthropic.com](https://console.anthropic.com/), which needs a
  little prepaid credit). Claude then writes News Bell's own short Nepali detail
  for each of today's stories, its Nepali headline, and keywords for its photo.
  It also sorts stories and judges emergencies. It uses the low-cost Haiku model
  and only today's stories that can be posted, never a party's own statement.
  Without it, keyword rules sort the stories, and the detail is the news site's
  own short teaser (`posts.outlet_summaries`; `false` shows the headline only).
  Settings are under `ai:` in `config.yaml`.
- **Photos** (Pexels): save `PEXELS_API_KEY` (free, from
  [pexels.com/api](https://www.pexels.com/api/)). A card whose story has no
  photo of its own then gets a stock photo of the subject, credited to its
  photographer and marked **प्रतीकात्मक तस्बिर** (symbolic photo) on the card and
  in the caption. Party statements never get one. Settings are under `photos:`.

## Settings worth knowing (`config.yaml`)

| Setting | What it does |
| --- | --- |
| `bulletins.times` | When the full news videos go out (Nepal time). Add more for more videos. |
| `bulletins.stories`, `nepal_stories` | How many stories a video may choose from, and how many of them from Nepal. |
| `bulletins.narrate`, `target_minutes`, `max_minutes` | `full`: each story's detail read aloud, the video about `target_minutes` long; `titles`: headlines only. |
| `emergency.mode` | `auto`: post confirmed alerts at once. `review`: send them to the admin Telegram chat for a person to check. |
| `emergency.min_sources` | How many different sources must report an event before it is posted. |
| `emergency.usgs_nepal_magnitude` | Quakes near Nepal at least this strong are alerted. |
| `video.language` | `ne` (the default) or `en`: narration and on-screen text. Without Claude, a Nepali bulletin uses Nepali-language stories. |
| `site.website` | `false` while there is no website: videos say "read the details in the post" and each post carries every story in full. Set `true` once GitHub Pages is on. |
| `cards` | News cards: on/off, language, how many sources must confirm a story, spacing and daily limit. |
| `digest` | Digests (several stories in one photo): on/off, how often, 3 to 10 stories, daily limit, detail length. |
| `notices` | Government and party notices: on/off, parties on/off, daily limits (the same for every office and party), and the title words that mark a notice as not news (tenders, job notices, greetings). |
| `video.voice` | Which voice narrates (Azure or Piper), its speed, and whether a robotic fallback is allowed. |
| `video.formats` | `vertical` (Reels, Shorts, TikTok) and/or `horizontal` (1920×1080). |
| `categories` | Sections and their English/Nepali keywords. |

Feeds are listed in `feeds.yaml`. To add one, give it a name, URL, region
(`nepal` or `world`) and language (`en` or `ne`).

## Government and party notices

Some sources in `feeds.yaml` are notice lists on official websites rather than
news feeds (`issuer: gov` or `issuer: party`):

- **Government offices**: the Home Ministry, the Foreign Ministry and the Prime
  Minister's Office (cabinet decisions). A notice from them is an official
  source. It also counts as one of the two sources that confirm a news story.
  A newsworthy notice is posted on its own as a **सरकारी सूचना** card naming the
  office.
- **Political parties**: the Rastriya Swatantra Party, Nepali Congress and
  CPN (UML), the parties in parliament with news on their websites. Their news is
  the party's own statement, so it is posted only as a **पार्टी विज्ञप्ति** card
  that names the party and says it is the party's view, not News Bell's. It never
  counts as confirming a story, never goes in a bulletin, and every party gets
  the same daily limit.

Who issued a notice is always named, even with `posts.show_sources: false`: it is
their statement. Tenders, purchases, job and transfer notices and greetings are
skipped (`notices.skip_words`). A notice whose title only says "प्रेस विज्ञप्ति" is
posted with its own text, or skipped when it has none.

A notice card shows the notice's own text in small letters under the headline.
When the website gives the notice a photo (Congress, UML and RSP do; the
ministries' pages show only their logo), the card shows it at the top, credited
("तस्बिर: नेपाली कांग्रेस"). A tall picture, such as a scanned letter, is shown
whole. News outlets' photos are never used: they belong to the outlets and their
photographers.

These sites have no RSS feeds, so `kind: page` reads the web page itself with a
pattern (`item`) for one notice; RSP's site has a JSON API (`kind: json`). A
site that changes its layout shows `0 stories` in the run log: its pattern then
needs updating. Facebook pages can't be read this way. Facebook allows apps to
read only Pages they manage, and its terms forbid scraping.

## Post a video by hand

The **Post a video** workflow posts a video you hand in, framed in News Bell's
style: a vertical 1080×1920 picture with the News Bell bar and our headline
above the video, the credit and a short detail below it, and the Facebook and
Instagram names at the foot. It goes to the Facebook Page as a video and to
Instagram as a Reel, with the headline, detail and credit in the caption.

1. **Releases → Draft a new release.** Give it a tag such as `video-1`, attach
   the video file (up to 2 GB), and press **Save draft**. A draft is private.
2. **Actions → Post a video → Run workflow.** Give the tag, our headline, a short
   detail and the credit (for example "भिडियो: प्रधानमन्त्री कार्यालय"). Untick
   **Really post** to only make the framed video: it is kept as a download on
   the run's page for 7 days.

Only post a video News Bell may use: its own, or one its maker shares for others
to use, credited. Another news outlet's video brings copyright claims, and
Facebook restricts Pages that collect them.

## How emergency alerts work

A story becomes a candidate in either of these cases:
- its headline names an emergency (earthquake, flood, landslide, भूकम्प, बाढी,
  पहिरो…), or Claude judges it one;
- USGS or GDACS reports it.

Candidates that describe the same event are grouped: they share headline words,
or they report a quake in the same region, even across languages.

A group is posted when either:
- at least `min_sources` different sources carry it, or
- an official feed is in it.

Each event is posted once. A single unconfirmed report waits for a second
source. Use `mode: review` if every alert should be checked by a person first.

## Before going live

- **Respect publishers.** Use headlines, short summaries and links only, which
  this does. Read each feed's terms, and remove any source that objects.
- **Register as online media.** Online news media operating in Nepal are
  expected to register with the Department of Information and Broadcasting.
  Check the current rules before you publish under a channel name.
- **Check the alerts.** Automatic emergency posts can be wrong. Start with
  `emergency.mode: review` until you trust them, and never add facts the
  sources don't state.
- **Follow platform rules.** Each platform has rules on automated and
  news content. Keep the accounts' contact details and the "about" text honest.

## Files

```
newshub/collect.py   fetch and parse the feeds (RSS/Atom, USGS, GDACS, web pages, JSON)
newshub/notices.py   government and party notices: screening and their labelled cards
newshub/manual.py    a video handed in: framed with our headline and posted (Post a video)
newshub/classify.py  sections, Nepal/World, emergency detection, ranking
newshub/ai.py        Claude: categories, emergency judgement, summaries (optional)
newshub/video.py     the news-channel videos (Pillow frames + ffmpeg)
newshub/tts.py       narration: Azure or Piper neural voices
newshub/publish.py   YouTube, TikTok, Facebook, Instagram, Telegram, X
newshub/site.py      the website (templates in newshub/templates/)
newshub/auth.py      one-time logins that print the tokens
deploy/news-hub.yml  the GitHub Actions workflow
```
