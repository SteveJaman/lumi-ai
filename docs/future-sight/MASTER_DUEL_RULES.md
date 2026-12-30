# Game rules as the engine models them

This is what `modules/master_duel/rules.py` and `state.py` do. It is **not** an official rulebook, no
Konami rules text was read, and **none of it was checked in Master Duel**.

| Area | Modelled |
|---|---|
| Start values | 8000 LP each |
| Phases | draw, standby, main1, battle, main2, end. Summons, Sets and Speed 1 effects need a Main Phase |
| Zones | 5 Monster, 5 Spell/Trap, 1 Field per player; 2 Extra Monster Zones shared |
| Normal Summon | Once a turn; 1 Tribute for Level 5 or 6, 2 for Level 7 and up |
| Extra Deck | Link, Xyz, Synchro from your own field. Links go to an Extra Monster Zone or a zone your own Link arrows point to |
| Chains | Spell Speed 1 to 3; links resolve last first; triggers queue until the chain is done; mandatory triggers come first |
| Once per turn | Per card name or per copy; "use" stays spent when negated, "activation" is given back |
| Traps | Set first; not usable the turn they are Set unless the card's extra cost is paid |
| Deck sizes | Main 40 to 60, Extra at most 15, at most 3 copies, banlist on top (`formats.py`) |

## Battle damage

`rules.damage` is only the direct attacks open now: face-up Attack Position monsters' ATK, after turn 1, in
Main Phase 1 or the Battle Phase, with no opposing monster. `rules.lethal` compares it with their LP. No ATK
boosts, traps or responses. Monsters Summoned in Defense Position by a card are marked and don't count.

## Not modelled

Fusion, Ritual and Pendulum summons; Extra Deck summons by card effect; equip spells; negating a summon;
continuous effects; battles between monsters; "when ... you can" timing (no missed timing); card name changes; the
opponent's turn. Full list: [ARCHITECTURE.md](ARCHITECTURE.md#not-modelled).

Where the game allows more than is modelled, the engine offers less.
