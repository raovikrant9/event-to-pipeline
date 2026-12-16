# LinkedIn (Outflo)

Stage 96 takes the people email can't reach (no email, or one that didn't verify) and adds them to a
LinkedIn campaign in [Outflo](https://outflo.io). Write the messages under `linkedin:` in the event
config: see [CONFIG.md](CONFIG.md#linkedin-messages-for-people-email-cant-reach-stage-96).

## One-time campaign setup

1. In Outflo, create a campaign with the LinkedIn account to send from and a sensible daily limit.
2. Give it two steps:
   - **Send connection request**, note text exactly `{connectionRequestMessage}`
   - **Send message** after they accept, text exactly `{followUpMessage}`
     (leave this step out if you have no `linkedin.followup`)

   Single braces. Without them the messages go out blank.
3. Copy the campaign's **full UUID** from its edit URL (`.../campaign/edit/<UUID>?step=1`).
4. Put `OUTFLO_API_KEY` in `.env`.

## Each event

```bash
python run.py linkedin                                # dry run: counts, who was left out and why, sample messages
python run.py linkedin --campaign <UUID> --confirm    # adds them
```

Open two or three leads in Outflo and check both variables are filled, then launch it there.
Re-running is safe: people already pushed or already in the campaign are skipped.

## Gotchas

- Sequence delays in Outflo are in **minutes** (1440 = 1 day).
- If Outflo refuses leads on a draft campaign, launch it, pause it straight away, then push.
- LinkedIn limits connection notes to 200 characters on free accounts and 300 on Premium
  (`linkedin.note_limit`).
