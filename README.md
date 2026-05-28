# Cadence

> A brand-voice-aware social content generator for small marketing agencies.

Cadence reads a structured brand voice configuration and produces on-voice social content across platforms and content pillars. It's built for the team at a small agency managing 20–50 client accounts who currently spend their Monday mornings writing the same kinds of posts over and over.

The team still reviews and approves everything before it ships. Cadence removes the typing, not the judgment.

---

## Why this exists

Most "AI social content tools" generate generic copy that sounds like every other brand on LinkedIn. The reason is simple: they take a brand name and a topic, then ask an LLM to write something. There's no encoding of who the client actually is.

Cadence inverts that. Every client gets a structured `voice.yaml` that captures:

- Tone attributes, do's, and don'ts
- Audience definition (primary and secondary)
- Content pillars with weighting
- Banned topics and compliance constraints
- Reference posts the model uses as voice anchors

The result is content that sounds like a particular client, not like ChatGPT.

---

## Demo

![Cadence demo](docs/cadence-demo.gif)

*30-second walkthrough: load a brand config → generate posts → export to CSV for the team's scheduling tool.*

The Streamlit demo ships with mock mode, so you can play with the UI without an API key:

```bash
streamlit run app.py
```

---

## Quick start

```bash
git clone https://github.com/Quasie1/cadence.git
cd cadence
pip install -r requirements.txt
cp .env.example .env  # add your ANTHROPIC_API_KEY
```

Generate 10 Instagram posts for the included example client:

```bash
python -m cadence generate \
  --config configs/tvpd.yaml \
  --platform instagram \
  --count 10 \
  --output out/tvpd-week.csv
```

No API key? Add `--mock` for canned responses:

```bash
python -m cadence generate --config configs/tvpd.yaml --mock
```

List available configs and platforms:

```bash
python -m cadence configs
python -m cadence platforms
```

---

## How a brand voice config works

The schema is the actual product. Here's a trimmed `configs/tvpd.yaml`:

```yaml
client:
  name: Tennessee Valley Pediatric Dental
  industry: healthcare / pediatric dental
  location: Madison County, AL

voice:
  attributes: [warm, reassuring, playfully professional]
  do:
    - Speak to parents, not children
    - Lead with reassurance when discussing first visits
    - Mention team members by name when appropriate
  dont:
    - Use clinical jargon ("cavity" not "caries")
    - Make absolute health claims ("helps maintain" not "prevents")
    - Sound corporate or stiff

audience:
  primary: Parents 28–45 with kids 2–12 in North Alabama
  secondary: Local pediatricians who refer

pillars:
  - { name: educational,    weight: 0.40, description: "Practical tips for parents" }
  - { name: team_spotlight, weight: 0.25, description: "Behind-the-scenes, staff features" }
  - { name: community,      weight: 0.20, description: "Local schools, sponsorships, events" }
  - { name: promotional,    weight: 0.15, description: "First visit reminders, insurance updates" }

compliance:
  banned_topics: [politics, competitor_comparisons, specific_health_outcomes]

reference_posts:
  - "We love first visits! Today little Maya (4) made it through her cleaning..."
  - "Mark your calendars: Dr. Patel will be at Mountain Gap's wellness fair Saturday..."
```

Pillar weights are enforced — they must sum to 1.0 — and they actually drive the batch distribution. A 20-post batch with `educational=0.40` produces exactly 8 educational posts.

Add or edit a config, run the CLI, get content tuned to that client. The point is that the config is human-readable so an agency can maintain it themselves once a developer sets up the first one.

---

## Sample output

Generated for `configs/tvpd.yaml`, pillar=`educational`, platform=`instagram`:

> Did you know? Most pediatric dentists agree the right time for a child's first dental visit is around their first birthday — or within six months of that first tooth peeking through.
>
> We know that sounds early. Here's why it helps: short, friendly visits *before* there's ever a "problem" set kids up to actually look forward to coming back. (Yes, really.)
>
> Curious what a first visit looks like? Swipe to see a typical day with us.
>
> `#HuntsvilleMoms #PediatricDental #MadisonCountyAL #FirstDentalVisit`

Generated for pillar=`team_spotlight`, platform=`linkedin`:

> Meet Sarah — our patient coordinator and the voice on the other end of every "is this normal?" call we get. Sarah's been with us four years and has talked more nervous parents through after-hours tooth questions than we can count.
>
> If you've ever called us after a long day, you've probably talked to Sarah. We're better for it.

The model is given the full pillar context, recent post history (to avoid repetition), and platform-specific length and tone constraints. Caption text, hashtag suggestions, and an image prompt are returned as structured JSON ready to drop into a scheduling tool.

---

## What Cadence does well

- Maintains client voice across long runs of content — reference posts in the config anchor the model far better than generic prompts
- Handles platform-specific format constraints (character limits, hashtag norms, tone shift between LinkedIn and Instagram)
- Pillar weighting actually works — batch distribution is deterministic and matches config
- Mock mode lets non-technical stakeholders demo without an API key
- Tracks recent posts in a batch so the model avoids repetition automatically

## What Cadence doesn't do (yet)

- No image generation — only image *prompts* you can hand to a designer or your tool of choice
- No scheduling or publishing — exports to CSV/JSON for your existing tool (Later, Buffer, Hootsuite)
- No analytics ingestion — that's a separate problem (see roadmap)
- No multi-language support
- Compliance constraints are honor-system at the prompt level, not enforced post-hoc — for regulated industries (healthcare, finance) human review is non-optional

---

## Architecture

```
cadence/
├── cadence/
│   ├── config.py       # pydantic schemas for the brand voice YAML
│   ├── platforms.py    # per-platform constraints (length, hashtag norms, voice notes)
│   ├── prompts.py      # system prompt + user prompt construction
│   ├── generator.py    # Generator, LLM clients (Anthropic + Mock), response parsing
│   ├── exporters.py    # CSV / JSON output
│   └── __main__.py     # Click-based CLI
├── configs/            # example brand voice configs
├── tests/              # pytest suite (uses MockClient — no API needed)
└── app.py              # Streamlit demo
```

The LLM client is behind a small `Protocol` (`LLMClient`) so swapping providers or wiring a fake for tests is a 20-line change.

---

## Tech

- Python 3.11+
- Anthropic Claude API (default)
- `pydantic` v2 for config schema validation
- `click` for the CLI, `rich` for terminal output
- `streamlit` for the demo UI
- `pytest` for tests (`pytest tests/`)

API calls use the default Anthropic Messages API with zero data retention where the provider supports it. No client data is persisted by Cadence beyond the duration of a generation run.

---

## Tests

```bash
pip install pytest
pytest tests/ -v
```

The test suite uses a mock LLM client throughout — no API key or network access required.

---

## Roadmap

- [ ] Multi-client batch mode (generate a week of content for an entire roster in one run)
- [ ] Voice drift detection (flag when generated output deviates from reference posts)
- [ ] OpenAI client (currently Anthropic-only)
- [ ] Notion / Airtable export connectors
- [ ] Lightweight web UI for non-technical agency staff to edit configs
- [ ] Companion analytics-to-narrative tool (separate repo, in progress)

---

## License

MIT — see [LICENSE](LICENSE).

---

*Built by Hagen Williams — AI engineer based in Huntsville, AL.*
      