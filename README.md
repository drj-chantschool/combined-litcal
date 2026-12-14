# combined-litcal

Calendar subscriptions with **one all-day event per day** that combine three Catholic calendars:

| Tag | Calendar | Source |
| --- | --- | --- |
| **New** | Modern Roman calendar (General Roman, USA or Canada) | [Liturgical Calendar API](https://github.com/Liturgical-Calendar/LiturgicalCalendarAPI) |
| **Trad.** | 1962 Roman Missal | [Missale Meum](https://www.missalemeum.com) API |
| **Hist.** | Butler's *Lives of the Saints* | `data/butler.json`, from the CC0 corrected text of the Benziger 1894 edition ([ajmc/butler-lives-of-the-saints-1894](https://github.com/ajmc/butler-lives-of-the-saints-1894), DOI [10.5281/zenodo.24762075](https://doi.org/10.5281/zenodo.24762075)) |

When you subscribe, you choose which calendar supplies the event **title**. The title has a liturgical-color circle and the rank, for example
`⚪ St. Francis Xavier, P | Memorial`. The description lists the day's saints and non-movable feasts with the calendars that keep them
(`• Saint Francis Xavier, Priest (New, Trad., Hist.)`). It then gives each calendar's day in full: rank, optional memorials and
commemorations, the modern weekday readings and Butler's reflection, followed by links to the daily readings and the 1962 propers.

**Site:** https://drj-chantschool.github.io/combined-litcal/ has subscribe buttons (Google, Apple, Outlook.com, Microsoft 365, or the
raw feed URL) and yearly `.ics`, `.csv` and `.json` downloads.

## Feeds

`feeds/{title}-{modern}.ics`, where `title` is `new`, `trad` or `hist` and `modern` is `general`, `us` or `ca`. That makes nine feeds. Each one
covers last year, this year and next year. Yearly files are under `downloads/{year}/` and the raw data under `data/{year}-{modern}.json`.

## Building

Needs Python 3.10+ only (no packages to install) and network access to the two APIs.

```sh
python -m generator.build --out _site --cache .cache    # --years 2027-2030 to choose the years
python -m http.server -d _site
```

A GitHub Actions workflow (`.github/workflows/pages.yml`) runs the build and deploys to GitHub Pages on every push to `main`, on the
first of every month, and on demand.

## Passcode copy on Cloudflare

The same source is also deployed to Cloudflare Pages behind a passcode (`.github/workflows/cloudflare.yml`); GitHub Pages is unaffected.
`functions/_middleware.js` is the gate, driven by the Cloudflare secrets `PASSCODE` and `FEED_KEY`. Calendar apps cannot type a passcode,
so feed addresses there contain `FEED_KEY` (`/k/<key>/feeds/...`). Deploying needs the repository secrets `CLOUDFLARE_API_TOKEN`
(Pages edit) and `CLOUDFLARE_ACCOUNT_ID`.

Notes:
- The 1962 calendar comes from Missale Meum. There is no pre-1955 (1950) option. Missale Meum has only the universal 1962 calendar, so the USA feeds add the American local feasts from `data/trad_local.json` (St. John Neumann, St. Peter Claver, the North American Martyrs, St. Frances Cabrini, Our Lady of Guadalupe). The list was checked against the FSSP seminary's 1962 calendar and Divinum Officium's USA calendar; sources are in the file.
- The 1894 one-volume Butler has no March 24 entry, so that day uses Butler's St. Irenaeus of Sirmium. In common years, the Feb 29 saint is shown on Feb 28.
- Saints are matched across calendars by name, so an occasional saint may be listed twice under different spellings.
