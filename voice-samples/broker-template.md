# Cold Email Voice Template

Fill-in-the-blank version of the default outreach email. The agent replaces `[...]` placeholders at runtime.

If you drop 2-3 of your own past emails (as `.txt` or `.eml`) in this folder, the agent will match your tone more closely. Best samples are emails that got replies.

---

**Subject:** Space just opened up at [Building]

---

Hey [First Name],

[Broker] with [Firm]. I handle office tenant representation in [submarket], and while we have not had the chance to connect, I wanted to reach out with something timely.

The suite [adjacency phrase] at [Building] just hit the market, [Size] RSF. My team has worked with a few other groups in and around your building, and figured this was worth passing along.

If you have any needs for expansion or restructuring your layout, this could be a unique opportunity to leverage.

If valuable to you, I would be happy to set up a quick 15 minute call or meeting, or send over additional info on where your building is currently executing lease deals.

Best,
[Broker]
[Firm]
[Firm phone]
[Firm address]

Reply 'unsubscribe' to opt out.

---

## Voice guidelines

- **Short.** 4 paragraphs, 5 sentences total. Do not bloat.
- **Direct.** Opens with identity + timely signal. No "hope you're doing well."
- **Specific.** Building name, RSF, adjacency detail always populated.
- **Light social proof.** "My team has worked with a few other groups in and around your building." Stays vague — no name drops.
- **Soft CTA.** "If valuable to you" + "quick 15 minute call" + offer of market data as alternative.
- **No em-dashes. No "circle back." No "synergy." No AI-speak.**
- **Tone:** confident, concise, professional. Broker energy, not SDR energy.

## Placeholders

| Token | Source |
|---|---|
| `[First Name]` | Contact first name from Apollo |
| `[Broker]` | Your name, from config.json |
| `[Firm]` | Firm name, from config.json |
| `[submarket]` | From config.json |
| `[Building]` | Building name if present in CoStar alert, else street address |
| `[Size]` | Vacancy sqft, formatted with comma (e.g., "5,301") |
| `[adjacency phrase]` | Auto-generated based on neighbor's position relative to vacancy: "right next to yours" / "on the floor right above yours" / "on the floor right below yours" / "on the same floor as yours" |

## Adding your own samples

Drop any of these filetypes in this folder:
- `.txt` — plain text
- `.eml` — raw email export from Gmail (File → Download original)

The agent reads every file in this folder at runtime and includes them as tone-matching context.
