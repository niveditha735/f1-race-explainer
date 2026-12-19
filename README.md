# 🏁 F1 Race Explainer

**Learn Formula 1 by replaying a real race, one lap at a time.**

Drag a slider through the Bahrain Grand Prix and watch the running order change, the tyres wear and the pit stops happen, with a plain-English panel that explains what you are looking at. No F1 knowledge needed.

### 👉 [Open the live demo](https://niveditha735.github.io/f1-race-explainer/)

Works on your phone and your laptop.

<!-- Add a screenshot here: drag an image into this file on GitHub, or use ![Screenshot](screenshot.png) -->

---

## Why I made this

When I wanted to learn F1, I had to piece everything together myself, and the Wikipedia pages were dry. Race data sites show you *numbers*. I wanted a place that shows you *what is happening and why it matters*, in words a first-time viewer can follow.

## What you can do

| | |
|---|---|
| ⏪ **Scrub through the race** | Drag the lap slider, press Play, tap any bar on the race strip, or use the arrow keys. |
| 🏎️ **See the running order** | Every driver, in team colours, sliding up and down as places change. Arrows show who gained or lost places. |
| 🛞 **Read the tyres** | Each driver has a chip such as `S 12`: soft tyres, 12 laps old. |
| 🔧 **Spot the pit stops** | Stops light up in the order and are explained in the panel, with the time spent in the pit lane. |
| 🚨 **Follow the drama** | Safety cars, virtual safety cars, red flags and retirements are marked on the strip and described in plain English. |
| 💬 **Get an explanation every lap** | The "What's going on" panel tells the story of the current lap. |
| 📖 **Learn the jargon** | Words like *pole position*, *stint* and *virtual safety car* have tooltips. Hover or tap them. |
| 🏆 **Celebrate the finish** | The last lap shows the podium, race facts and some confetti. |

On a phone, the running order and the commentary sit on two tabs so each one fills the screen.

## Every sentence is rule-based, with no AI

The explanations come from fixed rules applied to the race data, for example:

> *Esteban OCON pitted on lap 19: swapped 18-lap-old hards for hards. Time in the pit lane: 23.3 s.*

That sentence is built straight from the pit-stop record, so it cannot make something up. This is deliberate: when you are learning, you need to be able to trust what you read.

## How it works

- **Plain HTML, CSS and JavaScript.** There is no framework, no build step and no server.
- **Data from [OpenF1](https://openf1.org):** laps, stints, pit stops, positions and race control messages, saved as one JSON file per race in `data/`.
- **A snapshot at the end of every lap.** The page picks the right snapshot for the lap you choose and draws it.
- **A rules engine in `app.js`** turns each snapshot into sentences. It covers the leader, pit stops, places gained, safety cars, red flags and retirements.
- **A season picker** loads other races from `data/index.json`.

```
f1-race-explainer/
├── index.html      page structure
├── style.css       layout, theme and phone tabs
├── picker.css      background, season picker and race-state styles
├── app.js          loading, drawing and the explanation rules
└── data/
    ├── index.json  list of races
    └── *.json      one file per race
```

## Run it on your computer

Browsers block local files from loading data, so start a tiny server:

```bash
git clone https://github.com/niveditha735/f1-race-explainer.git
cd f1-race-explainer
python -m http.server
```

Then open <http://localhost:8000>.

## Limits

- The data is one snapshot per lap, so changes that happen mid-lap are not shown.
- The race data comes from OpenF1, and the explanations are only as complete as that data.
- The page teaches the basics. It is not a timing screen or a strategy tool.

## What's next

- [ ] An **Ask box** that answers questions about the rules, cites its sources and says "I don't know" when the answer isn't in them. It builds on my [RAG from scratch project](https://github.com/niveditha735/f1-rag-from-scratch).
- [ ] A **tyre strategy chart**, with one bar per driver across the whole race.
- [ ] **Key moments**: jump buttons for the safety car, the lead changes and the big overtakes.
- [ ] More races and seasons.

## Related projects

- [f1-rag-from-scratch](https://github.com/niveditha735/f1-rag-from-scratch): a question-answering system over the F1 rules, built from scratch.
- [f1-tyre-degradation](https://github.com/niveditha735/f1-tyre-degradation): how much slower the tyres get as they wear, and how far you can trust that estimate.

## Credits

Race data from [OpenF1](https://openf1.org). Typeface: Barlow Semi Condensed, from Google Fonts. This is an unofficial fan project and is not associated with Formula 1, the FIA or any team.

---

Made by **Niveditha Dinesh** · [GitHub](https://github.com/niveditha735)
