# CHIP-8 Emulator

Warm-up project on the road to a Nintendo DS emulator for the Steam Deck.

## Progress
- [x] Step 1 – Machine state, ROM loading, fetch/decode
- [x] Step 2 – Execute instructions + draw the screen (pygame)
- [x] Step 3 – Full instruction set, timers, keypad, sound
- [ ] Step 4 – Steam Deck controls and layout

## Setup
```
pip install pygame
```

## Run
```
python chip8.py                     # defaults to roms/2-ibm-logo.ch8
python chip8.py roms/<game>.ch8
```
Use `python3` on Linux / Steam Deck.

See `roms/README.md` for where to get test ROMs.

## Controls
```
CHIP-8 pad      Keyboard
1 2 3 C         1 2 3 4
4 5 6 D         Q W E R
7 8 9 E         A S D F
A 0 B F         Z X C V
```
Esc quits.
