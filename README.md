# CHIP-8 Emulator

Warm-up project on the road to a Nintendo DS emulator for the Steam Deck.

## Progress
- [x] Step 1 – Machine state, ROM loading, fetch/decode
- [x] Step 2 – Execute instructions + draw the screen (pygame)
- [ ] Step 3 – Full instruction set, timers, keypad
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
