# Notes: where voice makes sense

Notes, not work items. They are thoughts on voice for a wider user base than one person at one
desk, kept for when a choice comes up. What is decided is in `decisions.md` (D40), what is planned in
`plan.md` ("Text to speech", "Speech to text").

## Promising

- **Guided tours.** The eyes stay on what is being explained while the ears get the explanation.
  The same lines come back for every new user, so they can be recorded once and well.
- **Hands-busy work at a machine.** Someone setting up a workpiece cannot type, and may not be able
  to see the screen. Machine noise is the open question, in both directions. Speech never commands
  the machine.
- **Accessibility.** People who read slowly, see poorly or cannot use a mouse for long. A screen
  reader does more than reading callouts, so the app must work with one and not talk over it.

## Doubtful

- **Exact code names.** `App::DocumentObject` is clear on the screen, vague when heard, and hard to
  dictate. Pointing (a mark) is better than naming.
- **Shared offices.** Speech disturbs others, and few people like to dictate there.
- **Anything that records a decision.** A misheard "yes" must not accept something. Verdicts stay
  clicks.

## To solve

- **Others have no speech server.** The app may not assume a machine on the network that speaks or
  listens. Speech is optional and replaceable, and everything works without it.
- **Platforms.** The first voice is for Linux. Windows and macOS have their own.
- **Languages.** Text, voice and recogniser must agree on one.
- **Trust in the microphone.** It must be plain at all times whether the app hears, where the sound
  goes, and that an agent cannot turn it on.
- **Size.** A library of recordings can be larger than the app itself.
