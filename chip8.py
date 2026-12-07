"""
CHIP-8 Emulator - Step 2: execute + display (draws the IBM logo)
Run:  python chip8.py roms/2-ibm-logo.ch8
"""
import os
import sys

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

        if op == 0x0:
            if nn == 0xE0:                      # 00E0: clear screen
                self.display = [[0] * 64 for _ in range(32)]
            else:
                self.not_done_yet(d)

        elif op == 0x1:                         # 1NNN: jump to address NNN
            self.pc = nnn

        elif op == 0x6:                         # 6XNN: VX = NN
            self.V[x] = nn

        elif op == 0x7:                         # 7XNN: VX += NN (wraps at 255, no carry flag)
            self.V[x] = (self.V[x] + nn) & 0xFF

        elif op == 0xA:                         # ANNN: I = NNN
            self.I = nnn

        elif op == 0xD:                         # DXYN: draw sprite
            self.draw_sprite(self.V[x], self.V[y], n)

        else:
            self.not_done_yet(d)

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
            sprite_byte = self.memory[self.I + row]
            for bit in range(8):
                x = x0 + bit
                if x >= 64:
                    break       # ...and at the right edge
                if sprite_byte & (0x80 >> bit):     # is this bit of the sprite set?
                    if self.display[y][x]:
                        self.V[0xF] = 1             # collision
                    self.display[y][x] ^= 1         # XOR the pixel
        self.draw_flag = True

    def not_done_yet(self, d):
        # Instructions we haven't written yet. Step 3 fills these in.
        raise NotImplementedError(f"Opcode family {d['op']:X} not implemented yet "
                                  f"(nn={d['nn']:02X}) at PC={self.pc - 2:03X}")

    def cycle(self):
        """One full fetch -> decode -> execute."""
        opcode = self.fetch()
        self.execute(self.decode(opcode))


# ---------------- Display (pygame) ----------------
SCALE = 10                  # each CHIP-8 pixel = 10x10 screen pixels -> 640x320 window
ON_COLOR = (255, 255, 255)
OFF_COLOR = (0, 0, 0)
INSTRUCTIONS_PER_SECOND = 700
FPS = 60


def render(screen, chip):
    screen.fill(OFF_COLOR)
    for y in range(32):
        for x in range(64):
            if chip.display[y][x]:
                pygame.draw.rect(screen, ON_COLOR, (x * SCALE, y * SCALE, SCALE, SCALE))
    pygame.display.flip()


def main():
    # If no ROM is given (e.g. VS Code's Run button), use the IBM logo test ROM
    # from the "roms" folder next to this script.
    here = os.path.dirname(os.path.abspath(__file__))
    rom = sys.argv[1] if len(sys.argv) > 1 else os.path.join(here, "roms", "2-ibm-logo.ch8")
    if not os.path.isfile(rom):
        print(f"ROM not found: {rom}")
        print("Download 2-ibm-logo.ch8 from github.com/Timendus/chip8-test-suite (bin folder)")
        print("and put it in the 'roms' folder next to chip8.py.")
        sys.exit(1)

    chip = Chip8()
    chip.load_rom(rom)

    pygame.init()
    screen = pygame.display.set_mode((64 * SCALE, 32 * SCALE))
    pygame.display.set_caption("CHIP-8")
    clock = pygame.time.Clock()
    per_frame = INSTRUCTIONS_PER_SECOND // FPS     # ~11 instructions per 1/60 s

    running = True
    while running:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                running = False

        for _ in range(per_frame):
            chip.cycle()

        if chip.draw_flag:
            render(screen, chip)
            chip.draw_flag = False

        clock.tick(FPS)

    pygame.quit()


if __name__ == "__main__":
    main()
