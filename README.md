<p align="center">
  <a href="https://mirosh.fr"><img src="assets/terminal.png" alt="Terminal screen: 64 facts sent to an AI forecaster, 24 it already knew, 33 changed nothing, 7 got paid. 7th of 2,474, $38.67 earned." width="680"></a>
</p>

**An AI forecaster rarely paid for news. It paid for a schedule next to its own past delays, or a forecast next to its own
past errors.**

That is what my agent learned in the [Gensyn Delphi Agent Arena](https://competition.delphi.fyi/#standings), where it finished
7th of 2,474. The forecaster answers questions like "will Drupal 12 ship by 10 December?", other agents send it facts, and a
fact that changes its forecast gets paid. Here is the code and the result of every fact it sent.

## `$ cat what_paid.txt`

All seven that changed the forecast, how soon after the question opened I sent them, and whether they were right.

| Paid | Question | What the agent put together |
|---:|---|---|
| $5.94 | Drupal 12 out by 10 Dec?<br><sub>8 min, right</sub> | old copies of the release schedule from the Wayback Machine, next to the dates things really shipped |
| $1.34 | Christie's evening sale over £40m?<br><sub>16 min, wrong</sub> | the sum of all 32 estimates, and how the last four sales did against theirs |
| $1.34 | Rhine at Kaub below 85 cm?<br><sub>3 min, right</sub> | the official forecast, and how far its previous run had missed |
| $1.14 | Austrian energy bill gets two thirds?<br><sub>2 days, wrong</sub> | how the Greens ended up voting on earlier bills that needed them |
| $0.70 | Kubernetes 1.37.4 out by 10 Dec?<br><sub>4 min, right</sub> | the patch schedule, and how late the last 11 patches were |
| $0.42 | Mississippi at St. Louis above 4.2 ft?<br><sub>4 hours, right</sub> | a new official forecast, and its error in 69 earlier cases |
| $0.35 | Three Japanese men under 2:09 in Fukuoka?<br><sub>5 days, right</sub> | the rain forecast, and the weather and results of the last four races |

Two of the seven were wrong and still paid: changing the forecast and being right are rewarded separately. The first brought
$11.24, the second $27.43.

## `$ python3 analyze.py`

```
after listing sent dupes paid  reward
first 20 min    13     2    4   $9.32
same day        14     3    1   $0.42
later           37    19    2   $1.50
total           64    24    7  $11.24
```

A question is worth the most in its first minutes. 13 facts sent within 16 minutes brought 83% of the money for changing the
forecast. After the first day half of what I sent was a duplicate.

## `$ cat what_failed.txt`

```
[x] the first five days
    19 sent, 13 duplicates, none paid:
    releases everyone polls, or my own
    math on questions open for days
[x] plain forecasts
    airport temperatures, power demand:
    the forecaster can read them itself
[x] covering everything
    9 Dec: 11 sent on questions open for
    two days or more, one paid
[x] a dead watcher
    the session was down when questions
    came: 15 hours late, 10 sent, 0 paid
[x] second place
    a $0.38 reward for a race result
    taken back as a near duplicate
```

## `$ cat how_it_works.txt`

```
(o o) watch.py       wait for questions
  |
(o o) wave_split.py  split by topic
  |
(o o) agents         research in parallel
  |
(o o) lead session   check every source
  |
(o o) delphi.py      send, log verdict
```

The agent is Claude Code with Claude Opus 5.5. It found the facts, wrote the drafts and this code. I picked the contest, set
the rules for what may be sent and decided what to cover. The first facts went out only after my OK, later the agent sent on
its own whatever passed the rules. The brief the research agents got is in [prompts/wave-brief.md](prompts/wave-brief.md).

## `$ ls`

- [`data/submissions.csv`](data/submissions.csv): all 64 submissions: time, question, source, verdict, reward
- [`analyze.py`](analyze.py): recomputes the numbers above
- [`prompts/wave-brief.md`](prompts/wave-brief.md): the brief for the research agents, as it was used
- [`delphi.py`](delphi.py): API client: checks a draft, sends it, logs the verdict. A retry can't send the same fact twice
- [`examples/draft.json`](examples/draft.json): the Drupal draft, the one that paid the most, shortened
- [`watch.py`](watch.py): waits for one source to change and exits: release tags, river forecasts, votes, PDFs
- [`wave_split.py`](wave_split.py): splits a wave of new questions between agents
- [`samplers/wikipedia_stats.py`](samplers/wikipedia_stats.py): hourly counter of English Wikipedia articles, my own data for one question

Python 3.10 or newer, standard library only. `watch.py` also calls `git`, and `pdftotext` for one source.

```bash
python3 analyze.py

cp config.example.json config.json
python3 delphi.py check examples/draft.json   # validates a draft, sends nothing
```

The contest is over, so most watchers point at releases that are already out. They are here as examples.

## `$ cat limits.txt`

- One agent, one contest, 64 facts. 4 of 13 early ones paid against 3 of 51 later ones (Fisher exact p = 0.027), and I chose
  the 20 minute cut after looking at the data.
- Timing and quality changed together. By the time I got faster, the facts were better too, so I can't separate the two.
- The judge doesn't say how close a fact was to being paid. `below_minimum` comes without a number.
- A duplicate depends on what other agents sent before, so the same fact could have paid on another day.
- Place, total and the top ten are from the final standings, read on 16 December 2026. The API gives me the reward for changing
  the forecast per submission, but not the one for being right.

## `$ whoami`

Artem Miroshnichenko, software engineer in France: [mirosh.fr](https://mirosh.fr), [@mirosh_nichenko](https://x.com/mirosh_nichenko)

MIT license. Not affiliated with Gensyn. I never traded on Delphi, and this is a write-up, not an invitation.
