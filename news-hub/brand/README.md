# न्युज बेल · News Bell: setting up the channel's accounts

Use the same name and handle everywhere, so viewers can find the channel on
any platform.

| | |
| --- | --- |
| Name | **News Bell** (on Facebook: **News Bell · न्युज बेल**) |
| Handle | **@newsbellnepal**. If it's taken, try `@newsbell.np` or `@newsbellnp`, and use whichever one works on all four platforms. |
| Profile picture | `profile-picture.png` (all four platforms crop it to a circle) |
| YouTube banner | `youtube-banner.png` |
| Facebook cover | `facebook-cover.png` |
| Website link | https://silent4-u.github.io/Manish8u/ |

If you settle on a different handle, change `video.handles` in
`../config.yaml`, because the videos show it.

## Before you start

- **Make one email account for the channel**, e.g. a new Gmail account. It
  also gives you the YouTube channel. Use it for all four platforms, so
  the channel never depends on your personal accounts.
- **Turn on two-step verification** on every account. A news channel is a
  target for takeovers.
- **Keep it honest.** Say plainly what the channel is: an automatic summary of
  other outlets' news with links to them. Never name yourself after a
  newspaper or TV station.

## 1. Facebook Page

A Facebook Page is created from a personal Facebook profile. It's a separate
public page, and your profile stays private.

1. On Facebook, go to **Menu > Pages > Create new Page** (facebook.com/pages/create).
2. Fill in:
   - Page name: **News Bell · न्युज बेल**
   - Category: **News & media website**
   - Bio (90 characters): `Nepal & world news, every day. Breaking alerts and short bulletins in English and नेपाली 🔔`
3. Upload `profile-picture.png` and `facebook-cover.png`, and add the website link.
4. Under the Page's settings, set its username to **newsbellnepal**.

## 2. Instagram (linked to the Facebook Page)

1. Sign up in the Instagram app with the channel email. Use the username
   **newsbellnepal** and the name **News Bell**.
2. Go to **Settings > Account type and tools > Switch to professional
   account > Business**, and pick the category **News & Media Website**.
3. Link the Facebook Page: **Settings > Accounts Center**, add the Facebook
   profile that owns the Page, then connect the **News Bell** Page. Automatic
   posting to Instagram only works with this link.
4. Upload `profile-picture.png` and set the bio (114 characters):

   ```
   🔔 Nepal & world news, every day
   Breaking alerts · छोटा समाचार बुलेटिन
   English | नेपाली
   👇 Full stories with sources
   ```

5. Add the website link.

## 3. YouTube

1. Sign in to youtube.com with the channel's Google account.
2. Go to **Create a channel**. Name: **News Bell**, handle: **@newsbellnepal**.
3. Upload `profile-picture.png` and `youtube-banner.png` under
   **Customise channel > Branding**.
4. Description:

   ```
   न्युज बेल · News Bell brings Nepal and world news in short videos.
   Bulletins at 6 am, 12 pm, 5 pm and 9 pm Nepal time, and breaking alerts as soon as
   events are confirmed by more than one source.
   Every story links to the outlet that reported it: https://silent4-u.github.io/Manish8u/
   ```

5. Verify the channel with your phone at youtube.com/verify. Some features need
   it.

## 4. TikTok

1. Sign up with the channel email. Username: **newsbellnepal**, name:
   **News Bell**.
2. Upload `profile-picture.png`, and set the bio (68 characters) and website link:
   `Nepal & world news 🔔 ताजा समाचार · Breaking alerts + daily bulletins`
3. Optionally switch to a **Business account** (Settings > Account). It
   adds statistics. Business accounts can only use TikTok's commercial
   sound library, which doesn't matter here because the videos carry their
   own music.

## After the accounts exist

Connect them to the news hub so it can post. The steps are in
`../README.md` under "Connecting the platforms". You run one command per
platform on your own computer, and the keys go into the repository's
secrets.

To remake these images after renaming the channel, run `python brand/make.py`.

## Running the Facebook Page like a pro

### Set up once

1. **Photos:** upload `profile-picture.png` (camera icon on the round picture)
   and `facebook-cover.png` (**Edit cover > Upload photo**).
2. **Username:** in the Page's settings, set the username to **newsbellnepal**.
   The Page's address becomes facebook.com/newsbellnepal.
3. **Action button:** click **Add button > Visit website** and enter
   `https://silent4-u.github.io/Manish8u/`.
4. **Launch post:** post `launch-post.png` with the caption below. Then use
   **… > Pin post** (or **Feature**) so it's the first thing visitors see.
5. **Security:**
   - Turn on two-step verification on your personal Facebook account, since
     it controls the Page.
   - Under **Page access**, add one trusted person as a backup admin, so a
     locked account doesn't lose the Page.
6. **Comment moderation:**
   - Under **Settings > Privacy > Public posts** (or **Moderation**), turn
     the profanity filter to **Strong**.
   - Add a blocked-words list: slurs, and spam words like "earn money" or
     "DM me".
7. **Inbox auto-replies:** in **Meta Business Suite > Inbox > Automations**,
   set up an instant reply and the FAQs below.
8. **Link Instagram:** do this next. Automatic Reels need the link.

### Launch post caption

```
🔔 News Bell is live!
Nepal and world news, every day, in short videos.
📰 Bulletins at 6 AM, 12 PM, 5 PM and 9 PM (Nepal time)
🚨 Breaking alerts, posted only after two or more sources confirm
🔗 Every story links to the outlet that reported it

🔔 न्युज बेल सुरु भयो!
नेपाल र विश्वका ताजा समाचार, हरेक दिन छोटो भिडियोमा।
📰 बुलेटिन: बिहान ६, दिउँसो १२, साँझ ५ र राति ९ बजे
🚨 दुई वा बढी स्रोतले पुष्टि गरेपछि मात्र ताजा खबर
Follow गर्नुहोस् र 🔔 notification अन गर्नुहोस्।

#NewsBell #NepalNews #Nepal #WorldNews
```

### Auto-replies

Instant reply:

```
Namaste! Thanks for messaging News Bell 🔔 We share Nepal and world news with links
to the original reports. For a news tip, send the details and a source link.
नमस्ते! न्युज बेलमा सम्पर्क गर्नुभएकोमा धन्यवाद। समाचारको जानकारी स्रोतको लिंकसहित पठाउनुहोस्।
```

FAQs:

- **When do you post?** Bulletins at 6 AM, 12 PM, 5 PM and 9 PM Nepal time,
  plus breaking alerts when two or more sources confirm an event.
- **Where does the news come from?** From Nepali and international news
  outlets. Every story names and links to its source.

### Every week

- In the **Professional dashboard**, see which bulletin time gets the most
  views. Move or add times under `bulletins.times` in `../config.yaml`.
- Answer messages and comments within a day. Pages that reply get shown more.
- **Correct mistakes in the open.** Edit the post and add a line saying
  what changed.

### Never

- **Buy followers or likes, or use engagement bait** ("share if you agree").
  Facebook cuts the Page's reach for it.
- **Repost other channels' videos or photos.** Copyright strikes can get the
  Page removed. The automatic videos use only text, so they're safe.
- **Use clickbait headlines** that the story doesn't support.
