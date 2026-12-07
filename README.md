# CHIP-8 Emulator

Warm-up project on the road to a Nintendo DS emulator for the Steam Deck.

## Progress
- [x] Step 1 – Machine state, ROM loading, fetch/decode
- [x] Step 2 – Execute instructions + draw the screen (pygame)
- [x] Step 3 – Full instruction set, timers, keypad, sound
- [x] Step 4 – Controller, fullscreen, in-window ROM picker (Steam Deck ready)

## Setup
```
pip install pygame
```

## Run
```
python chip8.py                 # ROM picker
python chip8.py --fullscreen    # ROM picker, fullscreen (Steam Deck)
python chip8.py roms/game.ch8   # play one ROM directly
```
Use `python3` on Linux / Steam Deck.

See `roms/README.md` for where to get test ROMs.

## Controls
**Keyboard** – the CHIP-8 hex pad maps by position:
```
CHIP-8 pad      Keyboard
1 2 3 C         1 2 3 4
4 5 6 D         Q W E R
7 8 9 E         A S D F
A 0 B F         Z X C V
```
Esc = back to menu (Esc again quits) · F11 = fullscreen

**Controller** (Xbox, PlayStation, Steam Deck)
| Button | CHIP-8 key |
|---|---|
| D-pad / left stick up, down, left, right | 5, 8, 7, 9 |
| A / B / X / Y | 6 / 4 / 1 / 2 |
| Back (View) | back to menu |

Games use different keys. To change the controller mapping for one game,
add an entry to `controls.json` named after the ROM file:
```json
"pong": { "up": "1", "down": "4" }
```
