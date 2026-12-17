# v1.2 screenshots

Taken with headless Chromium from the real `web/` code (cards) and the real motion engine
(avatar), at 2x. Desktop shots are 1280 px wide, phone shots 390 px.

| File | Shows | Milestone |
|---|---|---|
| [v1.2-shared-memory-card.png](v1.2-shared-memory-card.png) | A shared-memory approval card with both sisters' versions | M1 |
| [v1.2-shared-memory-card-mobile.png](v1.2-shared-memory-card-mobile.png) | The same card on a phone | M1 |
| [v1.2-approval-card.png](v1.2-approval-card.png) | A tool approval as a chat card (Approve / Deny) | M2 |
| [v1.2-task-progress-card.png](v1.2-task-progress-card.png) | An agent task card: step, tool, elapsed time | M2 |
| [v1.2-timer-card.png](v1.2-timer-card.png) | A running timer card with Cancel | M2 |
| [v1.2-chat-cards-mobile.png](v1.2-chat-cards-mobile.png) | Cards stacked under 768 px | M2 |
| [v1.2-speaking-profile.png](v1.2-speaking-profile.png) | Idle → speaking → idle on both avatar slots, with the blend, mouth, sway and gaze traces | M4 |
| [v1.2-coop-card.png](v1.2-coop-card.png) | The co-op Minecraft progress card waiting on your order | M6 |
| [v1.2-coop-card-mobile.png](v1.2-coop-card-mobile.png) | The co-op card on a phone | M6 |

The speaking-profile shot draws frames from `StageMotion.compute_frame` on the Ariu Live2D
model from `site/try/`; Lux's slot uses the same model because her own isn't in the repo.
M3 (persona hook) and M5 (whole-turn history) change nothing you can see; their proof is
`tests/test_persona_transform.py` (snapshot + timing) and `tests/test_whole_turn_history.py`.
