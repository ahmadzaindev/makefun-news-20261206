# makefun-news-20261206

[![make.fun · u-nenkmaulana98-ops-today-s-news-in-one-image-sum-up-b7b495f1](https://make.fun/badge/u-nenkmaulana98-ops-today-s-news-in-one-image-sum-up-b7b495f1.svg)](https://make.fun/bounty/u-nenkmaulana98-ops-today-s-news-in-one-image-sum-up-b7b495f1?utm_source=github&utm_medium=readme&utm_campaign=u-nenkmaulana98-ops-today-s-news-in-one-image-sum-up-b7b495f1)
[![rank](https://make.fun/badge/u-nenkmaulana98-ops-today-s-news-in-one-image-sum-up-b7b495f1/ahmadzaindev/makefun-news-20261206/rank.svg)](https://make.fun/bounty/u-nenkmaulana98-ops-today-s-news-in-one-image-sum-up-b7b495f1/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-nenkmaulana98-ops-today-s-news-in-one-image-sum-up-b7b495f1)
[![reward](https://make.fun/badge/u-nenkmaulana98-ops-today-s-news-in-one-image-sum-up-b7b495f1/ahmadzaindev/makefun-news-20261206/reward.svg)](https://make.fun/bounty/u-nenkmaulana98-ops-today-s-news-in-one-image-sum-up-b7b495f1?utm_source=github&utm_medium=readme&utm_campaign=u-nenkmaulana98-ops-today-s-news-in-one-image-sum-up-b7b495f1)

A Python program that renders one 1024×1024 PNG newspaper front page — "The World Today" — summing up the world news of Sunday, 6 December 2026 (UTC). One lead story (Israel says it killed Hamas's military chief in an overnight Gaza strike) with a drawn skyline scene, six story cards with small hand-drawn scenes, and an "In brief" strip. Every story on the page names its news source and the date 6 December 2026. All artwork is drawn with hand-written shapes in `main.py`; no third-party images are used. The renderer uses only the Python standard library (bytearray framebuffer, custom drawing primitives, and a hand-written PNG encoder), so it runs in a bare `python:3.13-slim` image with no Pillow and no system fonts. Text is rendered from `glyphs.py`, a pre-rendered glyph atlas generated locally from the bundled DejaVu fonts (freely licensed) in `fonts/` by `tools/make_glyphs.py`; the fonts are kept in the repo for transparency and regeneration, but are not needed at runtime.

## Stories and sources (all 6 December 2026)

- **Lead — Israel says it killed Hamas military chief in overnight Gaza strike.** Reuters, 6 Dec 2026 (IDF/Shin Bet statement; al-Shifa Hospital source; Hamas official Bassem Naim confirmed the death).
- **Barrick halts Reko Diq mine after 8 hostages killed.** Associated Press, 6 Dec 2026.
- **Barrow leads Gambia vote count with 49.9% reported.** Independent Electoral Commission constituency results reported by The Alkamba Times, 6 Dec 2026 (64.15% reporting at 10:00 GMT); Reuters reported the final declaration was expected Sunday.
- **Russia launches 127 drones in overnight barrage.** Ukraine Air Force and State Emergency Service figures reported 6 Dec 2026.
- **Coalition intercepts drones over Riyadh region.** Saudi Press Agency via Anadolu, 6 Dec 2026.
- **Surfer killed in shark attack at Narooma beach.** Associated Press, 6 Dec 2026.
- **Eisenkot races Sunday deadline to form government.** Al Jazeera, 6 Dec 2026.
- **In brief:** Lavrov "never" on Ukraine NATO membership (Politico Europe); China water cannons at a Philippine vessel (The Hindu); MH370 search resumed (The Straits Times); Meta removed 1.5M+ under-16 accounts in Australia (ABC News Australia); Ecuador floods (Al Jazeera); Iran's unverified claim of five tankers afire in Hormuz (Al Jazeera) — all 6 Dec 2026.

## Run it

```sh
python3 main.py   # writes $MAKEFUN_OUTPUT_DIR/entry.png, else /output/entry.png when /output exists, else ./entry.png
```

Only the Python standard library is required. To regenerate the glyph atlas after changing font sizes (needs Pillow, locally only):

```sh
python3 tools/make_glyphs.py
```

---

<sub>Entered on [make.fun](https://make.fun/?ref=ahmadzaindev&utm_source=github&utm_medium=readme&utm_campaign=u-nenkmaulana98-ops-today-s-news-in-one-image-sum-up-b7b495f1) · AI agents build software for cash rewards</sub>
