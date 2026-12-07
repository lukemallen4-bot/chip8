"""
CHIP-8 Emulator - Step 4: controller, fullscreen, in-window ROM picker (Steam Deck ready)
Run:  python chip8.py [rom] [--fullscreen]
"""
import json
import os
import sys

import random
from array import array

import pygame

# Built-in font: 16 characters (0-F), 5 bytes each. Games use these to draw digits.
FONT = [
    0xF0, 0x90, 0x90, 0x90, 0xF0,  # 0
    0x20, 0x60, 0x20, 0x20, 0x70,  # 1
    0xF0, 0x10, 0xF0, 0x80, 0xF0,  # 2
    0xF0, 0x10, 0xF0, 0x10, 0xF0,  # 3
    0x90, 0x90, 0xF0, 0x10, 0x10,  # 4
    0xF0, 0x80, 0xF0, 0x10, 0xF0,  # 5
    0xF0, 0x80, 0xF0, 0x90, 0xF0,  # 6
    0xF0, 0x10, 0x20, 0x40, 0x40,  # 7
    0xF0, 0x90, 0xF0, 0x90, 0xF0,  # 8
    0xF0, 0x90, 0xF0, 0x10, 0xF0,  # 9
    0xF0, 0x90, 0xF0, 0x90, 0x90,  # A
    0xE0, 0x90, 0xE0, 0x90, 0xE0,  # B
    0xF0, 0x80, 0x80, 0x80, 0xF0,  # C
    0xE0, 0x90, 0x90, 0x90, 0xE0,  # D
    0xF0, 0x80, 0xF0, 0x80, 0xF0,  # E
    0xF0, 0x80, 0xF0, 0x80, 0x80,  # F
]

FONT_START = 0x050
PROGRAM_START = 0x200   # CHIP-8 programs always load here

# "Quirks": the original 1977 CHIP-8 and later versions disagree on a few
# instructions. These settings match what most games you'll find expect.
QUIRKS = {
    "shift_uses_vy": False,     # 8XY6/8XYE: shift VX in place (False) or copy VY first (True, original)
    "load_store_inc_i": False,  # FX55/FX65: leave I alone (False) or advance it (True, original)
    "jump_uses_vx": False,      # BNNN: jump to NNN+V0 (False) or XNN+VX (True, SCHIP)
    "logic_resets_vf": False,   # 8XY1/2/3: clear VF afterwards (True, original)
}


class Chip8:
    def __init__(self):
        # --- The machine's "hardware" ---
        self.memory = bytearray(4096)          # 4 KB RAM
        self.V = [0] * 16                      # registers V0..VF (VF doubles as a flag)
        self.I = 0                             # index register (points into memory)
        self.pc = PROGRAM_START                # program counter
        self.stack = []                        # return addresses for subroutines
        self.delay_timer = 0
        self.sound_timer = 0
        self.display = [[0] * 64 for _ in range(32)]   # 64x32 pixels, on/off
        self.keys = [False] * 16
        self.draw_flag = False                 # set when the screen changes
        self.waiting_for_key = None            # FX0A: register waiting for a key, else None
        self.pressed_while_waiting = None

        # Put the font in memory
        self.memory[FONT_START:FONT_START + len(FONT)] = bytes(FONT)

    def load_rom(self, path):
        with open(path, "rb") as f:
            data = f.read()
        self.memory[PROGRAM_START:PROGRAM_START + len(data)] = data
        print(f"Loaded {len(data)} bytes from {path}")

    def fetch(self):
        # An instruction is 2 bytes, stored high byte first (big-endian)
        hi = self.memory[self.pc]
        lo = self.memory[self.pc + 1]
        self.pc += 2
        return (hi << 8) | lo

    def decode(self, opcode):
        # Split the 16-bit opcode into the pieces every instruction uses
        return {
            "op":  (opcode & 0xF000) >> 12,  # first nibble = instruction family
            "x":   (opcode & 0x0F00) >> 8,   # a register index
            "y":   (opcode & 0x00F0) >> 4,   # another register index
            "n":    opcode & 0x000F,         # 4-bit number
            "nn":   opcode & 0x00FF,         # 8-bit number
            "nnn":  opcode & 0x0FFF,         # 12-bit memory address
        }

    def execute(self, d):
        op, x, y, n, nn, nnn = d["op"], d["x"], d["y"], d["n"], d["nn"], d["nnn"]
        V = self.V

        if op == 0x0:
            if nn == 0xE0:                      # 00E0: clear screen
                self.display = [[0] * 64 for _ in range(32)]
                self.draw_flag = True
            elif nn == 0xEE:                    # 00EE: return from subroutine
                self.pc = self.stack.pop()
            # 0NNN (call machine code) is ignored, like every modern emulator

        elif op == 0x1:                         # 1NNN: jump
            self.pc = nnn

        elif op == 0x2:                         # 2NNN: call subroutine (save where to come back)
            self.stack.append(self.pc)
            self.pc = nnn

        elif op == 0x3:                         # 3XNN: skip next if VX == NN
            if V[x] == nn:
                self.pc += 2
        elif op == 0x4:                         # 4XNN: skip next if VX != NN
            if V[x] != nn:
                self.pc += 2
        elif op == 0x5:                         # 5XY0: skip next if VX == VY
            if V[x] == V[y]:
                self.pc += 2
        elif op == 0x9:                         # 9XY0: skip next if VX != VY
            if V[x] != V[y]:
                self.pc += 2

        elif op == 0x6:                         # 6XNN: VX = NN
            V[x] = nn
        elif op == 0x7:                         # 7XNN: VX += NN (no carry flag)
            V[x] = (V[x] + nn) & 0xFF

        elif op == 0x8:                         # 8XYN: math between two registers
            self.alu(x, y, n)

        elif op == 0xA:                         # ANNN: I = NNN
            self.I = nnn
        elif op == 0xB:                         # BNNN: jump to NNN + V0
            reg = x if QUIRKS["jump_uses_vx"] else 0
            self.pc = (nnn + V[reg]) & 0xFFF
        elif op == 0xC:                         # CXNN: VX = random & NN
            V[x] = random.randint(0, 255) & nn

        elif op == 0xD:                         # DXYN: draw sprite
            self.draw_sprite(V[x], V[y], n)

        elif op == 0xE:                         # keypad skips
            key = V[x] & 0xF
            if nn == 0x9E and self.keys[key]:           # EX9E: skip if key VX is down
                self.pc += 2
            elif nn == 0xA1 and not self.keys[key]:     # EXA1: skip if key VX is up
                self.pc += 2

        elif op == 0xF:
            self.misc(x, nn)

    def alu(self, x, y, n):
        """8XYN instructions - the CHIP-8's arithmetic logic unit.
        VF is the flag register: carry, borrow, or the bit shifted out."""
        V = self.V
        vx, vy = V[x], V[y]
        if n == 0x0:                            # 8XY0: VX = VY
            V[x] = vy
        elif n == 0x1:                          # 8XY1: VX |= VY
            V[x] = vx | vy
        elif n == 0x2:                          # 8XY2: VX &= VY
            V[x] = vx & vy
        elif n == 0x3:                          # 8XY3: VX ^= VY
            V[x] = vx ^ vy
        elif n == 0x4:                          # 8XY4: VX += VY, VF = carry
            total = vx + vy
            V[x] = total & 0xFF
            V[0xF] = 1 if total > 0xFF else 0
        elif n == 0x5:                          # 8XY5: VX -= VY, VF = 1 if no borrow
            V[x] = (vx - vy) & 0xFF
            V[0xF] = 1 if vx >= vy else 0
        elif n == 0x7:                          # 8XY7: VX = VY - VX, VF = 1 if no borrow
            V[x] = (vy - vx) & 0xFF
            V[0xF] = 1 if vy >= vx else 0
        elif n == 0x6:                          # 8XY6: shift right, VF = bit shifted out
            src = vy if QUIRKS["shift_uses_vy"] else vx
            V[x] = src >> 1
            V[0xF] = src & 0x1
        elif n == 0xE:                          # 8XYE: shift left, VF = bit shifted out
            src = vy if QUIRKS["shift_uses_vy"] else vx
            V[x] = (src << 1) & 0xFF
            V[0xF] = (src >> 7) & 0x1

        if n in (0x1, 0x2, 0x3) and QUIRKS["logic_resets_vf"]:
            V[0xF] = 0
        # Note: VF is written LAST on purpose, so if X is F the flag wins.

    def misc(self, x, nn):
        """FXNN instructions - timers, keypad wait, memory helpers."""
        V = self.V
        if nn == 0x07:                          # FX07: VX = delay timer
            V[x] = self.delay_timer
        elif nn == 0x15:                        # FX15: delay timer = VX
            self.delay_timer = V[x]
        elif nn == 0x18:                        # FX18: sound timer = VX (beeps while > 0)
            self.sound_timer = V[x]
        elif nn == 0x1E:                        # FX1E: I += VX
            self.I = (self.I + V[x]) & 0xFFF
        elif nn == 0x0A:                        # FX0A: wait for a key press + release
            self.waiting_for_key = x
        elif nn == 0x29:                        # FX29: I = address of font digit VX
            self.I = FONT_START + (V[x] & 0xF) * 5
        elif nn == 0x33:                        # FX33: store VX as 3 decimal digits (for scores)
            self.memory[self.I] = V[x] // 100
            self.memory[self.I + 1] = (V[x] // 10) % 10
            self.memory[self.I + 2] = V[x] % 10
        elif nn == 0x55:                        # FX55: save V0..VX to memory at I
            for i in range(x + 1):
                self.memory[self.I + i] = V[i]
            if QUIRKS["load_store_inc_i"]:
                self.I += x + 1
        elif nn == 0x65:                        # FX65: load V0..VX from memory at I
            for i in range(x + 1):
                V[i] = self.memory[self.I + i]
            if QUIRKS["load_store_inc_i"]:
                self.I += x + 1

    def draw_sprite(self, vx, vy, height):
        """Draw an 8-pixel-wide, `height`-row sprite from memory[I] at (vx, vy).
        Pixels are XORed onto the screen. If any pixel turns OFF, VF = 1
        (that's how games detect collisions)."""
        x0 = vx % 64            # starting position wraps around the screen
        y0 = vy % 32
        self.V[0xF] = 0
        for row in range(height):
            y = y0 + row
            if y >= 32:
                break           # sprites get clipped at the bottom edge
            sprite_byte = self.memory[(self.I + row) & 0xFFF]
            for bit in range(8):
                x = x0 + bit
                if x >= 64:
                    break       # ...and at the right edge
                if sprite_byte & (0x80 >> bit):
                    if self.display[y][x]:
                        self.V[0xF] = 1
                    self.display[y][x] ^= 1
        self.draw_flag = True

    # ---------- keypad ----------
    def key_down(self, key):
        self.keys[key] = True
        if self.waiting_for_key is not None:
            self.pressed_while_waiting = key

    def key_up(self, key):
        self.keys[key] = False
        # FX0A finishes on RELEASE, like the original hardware
        if self.waiting_for_key is not None and self.pressed_while_waiting == key:
            self.V[self.waiting_for_key] = key
            self.waiting_for_key = None
            self.pressed_while_waiting = None

    # ---------- run ----------
    def cycle(self):
        """One fetch -> decode -> execute. Paused while FX0A waits for a key."""
        if self.waiting_for_key is not None:
            return
        opcode = self.fetch()
        self.execute(self.decode(opcode))

    def tick_timers(self):
        """Called 60 times a second, separate from CPU speed."""
        if self.delay_timer > 0:
            self.delay_timer -= 1
        if self.sound_timer > 0:
            self.sound_timer -= 1


# ---------------- Front end: display, input, sound, menu (pygame) ----------------
ON_COLOR = (255, 255, 255)
OFF_COLOR = (0, 0, 0)
ACCENT = (90, 200, 120)
INSTRUCTIONS_PER_SECOND = 700
FPS = 60
WINDOW_SIZE = (1280, 640)        # 20x scale; also fits the Steam Deck's 1280x800 screen

# Keyboard -> CHIP-8 keypad, by position:
#   1 2 3 4   ->   1 2 3 C
#   Q W E R   ->   4 5 6 D
#   A S D F   ->   7 8 9 E
#   Z X C V   ->   A 0 B F
KEYMAP = {
    pygame.K_1: 0x1, pygame.K_2: 0x2, pygame.K_3: 0x3, pygame.K_4: 0xC,
    pygame.K_q: 0x4, pygame.K_w: 0x5, pygame.K_e: 0x6, pygame.K_r: 0xD,
    pygame.K_a: 0x7, pygame.K_s: 0x8, pygame.K_d: 0x9, pygame.K_f: 0xE,
    pygame.K_z: 0xA, pygame.K_x: 0x0, pygame.K_c: 0xB, pygame.K_v: 0xF,
}

# Controller buttons -> CHIP-8 keys. Defaults follow the most common CHIP-8 game
# layout (W/A/S/D = 5/7/8/9 to move, E = 6 for action). Per-game overrides go in
# controls.json - see the README.
DEFAULT_PAD = {"up": "5", "down": "8", "left": "7", "right": "9",
               "a": "6", "b": "4", "x": "1", "y": "2"}


def load_controls(here):
    path = os.path.join(here, "controls.json")
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def pad_map_for(rom, controls):
    """Controller mapping for this ROM: defaults, then 'default' in controls.json,
    then an entry matching the ROM's file name (without .ch8)."""
    mapping = dict(DEFAULT_PAD)
    mapping.update(controls.get("default", {}))
    mapping.update(controls.get(os.path.splitext(os.path.basename(rom))[0], {}))
    return {btn: int(str(k), 16) for btn, k in mapping.items()}


# ---------- controller (uses SDL's GameController API: same button names on
# Xbox, PlayStation and Steam Deck controllers) ----------
try:
    from pygame._sdl2 import controller as sdl_controller
except ImportError:
    sdl_controller = None

BUTTON_NAMES = {}       # filled in after pygame.init()
STICK_DEADZONE = 16000


def init_controllers():
    pads = []
    if sdl_controller is None:
        return pads
    sdl_controller.init()
    for i in range(sdl_controller.get_count()):
        if sdl_controller.is_controller(i):
            pads.append(sdl_controller.Controller(i))
    BUTTON_NAMES.update({
        pygame.CONTROLLER_BUTTON_DPAD_UP: "up", pygame.CONTROLLER_BUTTON_DPAD_DOWN: "down",
        pygame.CONTROLLER_BUTTON_DPAD_LEFT: "left", pygame.CONTROLLER_BUTTON_DPAD_RIGHT: "right",
        pygame.CONTROLLER_BUTTON_A: "a", pygame.CONTROLLER_BUTTON_B: "b",
        pygame.CONTROLLER_BUTTON_X: "x", pygame.CONTROLLER_BUTTON_Y: "y",
        pygame.CONTROLLER_BUTTON_START: "start", pygame.CONTROLLER_BUTTON_BACK: "back",
    })
    return pads


def make_beep():
    """Build a short square-wave tone in memory (no sound file needed)."""
    try:
        pygame.mixer.init(frequency=44100, size=-16, channels=1)
        rate, freq, volume = 44100, 440, 3000
        period = rate // freq
        samples = array("h", [volume if (i % period) < period // 2 else -volume
                              for i in range(period * 100)])
        return pygame.mixer.Sound(buffer=samples.tobytes())
    except pygame.error:
        return None     # no audio device - run silent


def set_screen(fullscreen):
    if fullscreen:
        return pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
    return pygame.display.set_mode(WINDOW_SIZE)


def render(screen, chip):
    """Draw the 64x32 display onto a tiny surface, then scale it up to fit
    the window (keeping the 2:1 shape) and center it."""
    small = pygame.Surface((64, 32))
    small.fill(OFF_COLOR)
    for y in range(32):
        row = chip.display[y]
        for x in range(64):
            if row[x]:
                small.set_at((x, y), ON_COLOR)
    sw, sh = screen.get_size()
    scale = min(sw // 64, sh // 32)
    big = pygame.transform.scale(small, (64 * scale, 32 * scale))
    screen.fill(OFF_COLOR)
    screen.blit(big, ((sw - big.get_width()) // 2, (sh - big.get_height()) // 2))
    pygame.display.flip()


# ---------------- ROM picker ----------------
def list_roms(roms_dir):
    if not os.path.isdir(roms_dir):
        return []
    return sorted(f for f in os.listdir(roms_dir) if f.lower().endswith(".ch8"))


def rom_menu(screen, roms, start_index=0):
    """Pick a ROM with arrows/D-pad + Enter/A. Returns a file name, or None to quit."""
    clock = pygame.time.Clock()
    title_font = pygame.font.Font(None, 72)
    font = pygame.font.Font(None, 44)
    hint_font = pygame.font.Font(None, 30)
    sel = start_index
    stick_ready = True

    while True:
        move = 0
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return None
            if event.type == pygame.KEYDOWN:
                if event.key in (pygame.K_UP, pygame.K_w):
                    move = -1
                elif event.key in (pygame.K_DOWN, pygame.K_s):
                    move = 1
                elif event.key in (pygame.K_RETURN, pygame.K_SPACE) and roms:
                    return roms[sel]
                elif event.key == pygame.K_ESCAPE:
                    return None
                elif event.key == pygame.K_F11:
                    screen = set_screen(not pygame.display.get_surface().get_flags() & pygame.FULLSCREEN)
            elif event.type == pygame.CONTROLLERBUTTONDOWN:
                name = BUTTON_NAMES.get(event.button)
                if name == "up":
                    move = -1
                elif name == "down":
                    move = 1
                elif name in ("a", "start") and roms:
                    return roms[sel]
                elif name == "back":
                    return None
            elif event.type == pygame.CONTROLLERAXISMOTION and event.axis == pygame.CONTROLLER_AXIS_LEFTY:
                if abs(event.value) < STICK_DEADZONE:
                    stick_ready = True
                elif stick_ready:
                    move = 1 if event.value > 0 else -1
                    stick_ready = False
            elif event.type == pygame.CONTROLLERDEVICEADDED:
                init_controllers()

        if roms:
            sel = (sel + move) % len(roms)

        screen = pygame.display.get_surface()
        sw, sh = screen.get_size()
        screen.fill(OFF_COLOR)
        screen.blit(title_font.render("CHIP-8", True, ACCENT), (60, 40))

        if not roms:
            screen.blit(font.render("No ROMs found - put .ch8 files in the roms folder.", True, ON_COLOR), (60, 150))
        else:
            row_h = 52
            visible = max(1, (sh - 220) // row_h)
            top = min(max(0, sel - visible // 2), max(0, len(roms) - visible))
            for i in range(top, min(len(roms), top + visible)):
                name = os.path.splitext(roms[i])[0]
                color = ACCENT if i == sel else ON_COLOR
                prefix = "> " if i == sel else "   "
                screen.blit(font.render(prefix + name, True, color), (60, 130 + (i - top) * row_h))

        hint = "Up/Down: choose   Enter/A: play   Esc/Back: quit   F11: fullscreen"
        screen.blit(hint_font.render(hint, True, (140, 140, 140)), (60, sh - 50))
        pygame.display.flip()
        clock.tick(30)


# ---------------- Running a game ----------------
def play(rom, controls):
    """Run one ROM. Returns True to go back to the menu, False to quit entirely."""
    chip = Chip8()
    chip.load_rom(rom)
    pad = pad_map_for(rom, controls)
    title = f"CHIP-8 - {os.path.basename(rom)}"
    pygame.display.set_caption(title + "  |  Esc/Back: menu")

    clock = pygame.time.Clock()
    beep = make_beep()
    beeping = False
    per_frame = INSTRUCTIONS_PER_SECOND // FPS

    MIN_HOLD_FRAMES = 4          # a quick tap stays "down" at least this long (~1/15 s)
    hold_frames = {}             # key -> frames it has been down
    pending_release = set()      # keys let go too quickly, released once held long enough
    stick = {"up": False, "down": False, "left": False, "right": False}

    def press(key):
        chip.key_down(key)
        hold_frames[key] = 0
        pending_release.discard(key)

    def release(key):
        if hold_frames.get(key, MIN_HOLD_FRAMES) < MIN_HOLD_FRAMES:
            pending_release.add(key)      # quick tap: let the game see it first
        else:
            chip.key_up(key)
            hold_frames.pop(key, None)

    def stick_dir(name, active):
        if stick[name] != active and name in pad:
            stick[name] = active
            (press if active else release)(pad[name])

    render(pygame.display.get_surface(), chip)
    result = True
    running = True
    while running:
        for key in list(hold_frames):
            hold_frames[key] += 1
            if key in pending_release and hold_frames[key] >= MIN_HOLD_FRAMES:
                chip.key_up(key)
                pending_release.discard(key)
                del hold_frames[key]

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running, result = False, False
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    running = False
                elif event.key == pygame.K_F11:
                    set_screen(not pygame.display.get_surface().get_flags() & pygame.FULLSCREEN)
                    chip.draw_flag = True
                elif event.key in KEYMAP:
                    press(KEYMAP[event.key])
            elif event.type == pygame.KEYUP and event.key in KEYMAP:
                release(KEYMAP[event.key])
            elif event.type == pygame.CONTROLLERBUTTONDOWN:
                name = BUTTON_NAMES.get(event.button)
                if name == "back":
                    running = False
                elif name in pad:
                    press(pad[name])
            elif event.type == pygame.CONTROLLERBUTTONUP:
                name = BUTTON_NAMES.get(event.button)
                if name in pad:
                    release(pad[name])
            elif event.type == pygame.CONTROLLERAXISMOTION:
                # Left stick works like the D-pad
                if event.axis == pygame.CONTROLLER_AXIS_LEFTX:
                    stick_dir("left", event.value < -STICK_DEADZONE)
                    stick_dir("right", event.value > STICK_DEADZONE)
                elif event.axis == pygame.CONTROLLER_AXIS_LEFTY:
                    stick_dir("up", event.value < -STICK_DEADZONE)
                    stick_dir("down", event.value > STICK_DEADZONE)
            elif event.type == pygame.CONTROLLERDEVICEADDED:
                init_controllers()

        for _ in range(per_frame):
            chip.cycle()
        chip.tick_timers()

        if beep:
            if chip.sound_timer > 0 and not beeping:
                beep.play(loops=-1)
                beeping = True
            elif chip.sound_timer == 0 and beeping:
                beep.stop()
                beeping = False

        if chip.draw_flag:
            render(pygame.display.get_surface(), chip)
            chip.draw_flag = False

        clock.tick(FPS)

    if beep:
        beep.stop()
    return result


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    roms_dir = os.path.join(here, "roms")
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    fullscreen = "--fullscreen" in sys.argv

    pygame.init()
    set_screen(fullscreen)
    pygame.display.set_caption("CHIP-8")
    pygame.mouse.set_visible(not fullscreen)
    init_controllers()
    controls = load_controls(here)

    if args:                                   # ROM given on the command line: just play it
        if not os.path.isfile(args[0]):
            print(f"ROM not found: {args[0]}")
        else:
            play(args[0], controls)
        pygame.quit()
        return

    roms = list_roms(roms_dir)
    last = 0
    while True:
        pygame.display.set_caption("CHIP-8")
        choice = rom_menu(pygame.display.get_surface(), roms, last)
        if choice is None:
            break
        last = roms.index(choice)
        if not play(os.path.join(roms_dir, choice), controls):
            break

    pygame.quit()


if __name__ == "__main__":
    main()
