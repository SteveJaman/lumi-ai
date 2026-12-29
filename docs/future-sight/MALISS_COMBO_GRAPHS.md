# Maliss: what the solver covers

Data: `modules/master_duel/archetypes/maliss/`, encoded from the paraphrases in
`MALISS_KNOWLEDGE.md`. **Nothing here was played or checked in Master Duel.** Every card carries
`confirmed_in_game: false`, and the banlist is marked UNVERIFIED. A replay passing means the engine
agrees with the reported line, not that the game does.

## Cards

`maliss.status(card_id)` returns supported, partial or unsupported. Partial cards name what is left
out in `unmodelled`.

| Status | Cards |
|---|---|
| Supported | White Binder, MTP-07, Backup @Ignister, Splash Mage, Link Decoder, Cynet Mining |
| Partial | White Rabbit, Dormouse, Chessy Cat, March Hare, Hearts Crypter, GWC-06, TB-11, Underground, Wizard, Achichi, Code of Soul, the three Bystials, Gold Sarcophagus, Wicckid, Linguriboh, Lizardose, Transcode, Allied Code Talker, S:P Little Knight, Accesscode, Firewall Dragon |
| Unsupported | Maliss in the Mirror, Red Ransom (Forbidden), Code Magician, Dotscaper, Link Spider, Almiraj, Heatsoul, Contract Witch, Cherubini, I:P Masquerena, Charmer, Zealantis, Darkfluid, Perfectron, Zenna, Phantom Knights, Radiant Typhoon and MST, Allure, Reinforcement, Triple Tactics Talent, every hand trap |

Linguriboh, S:P Little Knight, Accesscode and Firewall Dragon are Link bodies only: no effect acts.

## Reported line (knowledge 3.1)

```
NS Rabbit -> Set TB-11 -> TB-11 (banish Rabbit): Dormouse -> Rabbit returns (300)
-> Lizardose -> banish Dormouse -> Dormouse returns (300) -> Chessy banished -> Chessy returns (300)
-> Binder -> banish TB-11 -> Set MTP-07 -> MTP-07 (banish Binder): add March Hare
-> Binder returns (900, draw) -> Wicckid -> Hare hops (banish MTP-07) -> Link Decoder
-> Wicckid: add Backup -> Hare adds itself (300) -> Backup -> add Wizard, discard Hare
-> Wizard + Chessy -> Hearts Crypter -> Decoder returns -> Transcode
-> Crypter shuffles MTP-07, banishes itself -> Crypter returns (900) -> Allied -> revive Transcode, Binder
```

- Steps 1 to 29 replay legal action by legal action (`test_white_rabbit_line_replays_to_the_reported_board`).
- Steps 30 to 36 (opponent's turn) are **not covered**: no opponent turn, Allied's negate is not encoded.
- LP paid in steps 1 to 29 is 3,000 here.
- The search does not promise to find this line. It stops at 20 steps and 1.7 s, and reports the best
  board it reached, ranked by `maliss.GOALS`.

Lines 3.2 and 3.3 are **not covered** past their start: they need Contract Witch, Code Magician,
Dotscaper or the forbidden Red Ransom.

## Extenders tested on their own

March Hare from hand (and the banish effect its cost sets off), Bystial banishing your own Maliss,
Gold Sarcophagus, Underground, a Trap Set this turn and used by banishing a monster.

## Interruptions

The user reports one; `rules.interrupt` applies it and `solve` replans. Each replan is timed in the
tests and must finish inside 2 s (long ones use the whole 1.7 s search, then write out the lines).

| Reported | `kind` | Tested at | What the engine does |
|---|---|---|---|
| Effect Veiler, Infinite Impermanence | `negate_monster` | Rabbit (step 1, and on the chain), Dormouse (step 7) | that monster's effects are off this turn while it stays on the field |
| Ash Blossom | `negate_effect` | TB-11, Wicckid | that effect does nothing; costs stay paid |
| Droll & Lock Bird | `droll` | after step 13 | no search or draw for the rest of the turn; Setting still works |
| Nibiru | `nibiru` | after step 12 (refused at step 5) | all face-up monsters leave; a Token stays; the Set Trap works next turn |

Not modelled: Impermanence's column negation, Ghost Ogre by name (use `destroy`), Ghost Belle and
Dominus by name (use `negate_effect`), and any prediction of what the opponent holds.

## Readings that could be wrong

These follow one reading of a paraphrase. Check them in the game.

- March Hare's and Chessy Cat's banish is a cost; Dormouse's and Underground's is part of the effect.
- Bystials target, then banish, as the effect resolves.
- Wicckid's and Lizardose's banish is a cost. Splash Mage and Transcode revive in the Main Phase.
- Every "OPT" is once per name. March Hare's return also locks the Extra Deck to Link monsters.
- The four banish returns and Rabbit's Set are optional triggers. No encoded card is mandatory.
- Under Droll an effect that includes a draw is not offered at all, including Binder's return.
- Effect summons go to a zone Wicckid points to when there is one.
- TB-11's monster is barred only while it stays on the field: once it leaves, it is a new card.
- Splash Mage's negation lasts while the monster stays on the field; Veiler's and Impermanence's ends
  with the turn. Neither Splash Mage nor Wizard can revive a Link Monster (no Defense Position).
- March Hare's return can't add a Maliss Link: Extra Deck monsters don't go to the hand.
- Allied Code Talker revives as many as it can, not fewer by choice. MTP-07 can't banish itself.
- Backup and Wizard don't count a Link that was revived. These come from general game rules.
