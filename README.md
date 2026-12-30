<h1 align="center">Boardroom</h1>

<p align="center">
  <strong>Five executives. A $12M acquisition. Then the biggest customer walks.</strong><br>
  A multi-agent board meeting that runs in your terminal.
</p>

![Offline highlights showing the CFO challenging the CTO, the revised forecast and the board vote](assets/boardroom.gif)

<p align="center">
  Offline demo highlights &nbsp;·&nbsp;
  <a href="assets/boardroom.mp4"><strong>Watch the full meeting with Qwen3 8B (MP4)</strong></a>
</p>

## Run the demo

You need Git, Python 3.11+ and a terminal. The default simulation uses only the Python standard library and runs offline without an API key.

```sh
git clone https://github.com/thomaswongwc/Boardroom.git
cd Boardroom
python boardroom.py
```

On Windows, try `py -3 boardroom.py`. For the full dashboard, use a truecolor terminal at **108 columns × 32 rows**. The roll call takes three seconds, then the meeting plays for 40 seconds. Press **Ctrl+C** to leave.

## The decision

Atlas can buy Kite's routing engine and ship in two months. Building it in-house would take eighteen. A rival launches in six. The CEO wants to move first. The CFO wants enough cash to cover two years of payroll.

The purchase would leave Atlas with **$24M** in cash. Then a customer cancels. Monthly net burn doubles to **$2.4M** and runway drops from **20 months to 10**. Each executive gets one final vote. Three votes carry the motion.

| Offline debate | Offline verdict |
| :---: | :---: |
| [![Iris Shah challenges Eli Park on payroll](assets/debate.png)](assets/debate.png) | [![Two executives switch votes and the acquisition fails 2 to 3](assets/verdict.png)](assets/verdict.png) |

## Let a local model debate

Start Ollama with `qwen3:8b` available locally, then run the command used for the full recording.

```sh
python boardroom.py --ollama qwen3:8b
```

Both modes use the same acquisition scenario. Python calculates the forecast and tallies the votes.

- **Offline rules** use written arguments. Each seat votes to buy when the forecast meets its minimum runway. The GIF and both screenshots show this repeatable run.
- **Ollama** gives each seat a distinct mandate and lets the model write the argument and choose the vote. Every speaker sees the debate so far. After the news breaks, agents review their own positions and the updated forecast. Final votes stay private from the other agents.

Boardroom makes ten requests to `127.0.0.1:11434`. Local inference adds to playback time. Model answers can vary or misread the numbers. A timeout or invalid reply halts the meeting at that seat and prints an offline replay command. The smaller `qwen2.5:3b` also works.

## Can $1,000 change the vote?

Use `--loss` to set lost monthly revenue in thousands of dollars. The range is 0–2400, with a default of 1200. Zero means the customer renewed.

```sh
python boardroom.py --loss 0
python boardroom.py --loss 514 --fast
python boardroom.py --loss 515 --fast
```

Both 514 and 515 show **14.0 months** of runway. The COO uses the exact figures. At 514 the deal passes 3–2. At 515 the COO switches sides and the deal fails 2–3.

| Seat | Priority | Minimum runway |
| --- | --- | ---: |
| CEO | Beat the rival launch | 15 months |
| CTO | Ship the routing engine | 9 months |
| CFO | Protect payroll | 24 months |
| CRO | Win three sales prospects | 10 months |
| COO | Migrate customers safely | 14 months |

## Save a transcript or run the tests

```sh
python boardroom.py > meeting.txt
python -m unittest -v
```

`--fast` skips animation delays. Redirected output, windows smaller than 80 × 24, `TERM=dumb` and environments with `NO_COLOR` set use a plain transcript. The tests run locally with simulated model responses.

[MIT License](LICENSE)
