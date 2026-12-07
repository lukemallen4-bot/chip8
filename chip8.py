"""
CHIP-8 Emulator - Step 1: the machine + fetch/decode loop
Run:  python chip8.py roms/2-ibm-logo.ch8
"""
import sys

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


if __name__ == "__main__":
    import os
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

    # Step 1 test: just fetch + decode the first 20 instructions and print them.
    # No executing yet - this proves the ROM loaded and we're reading it right.
    for _ in range(20):
        addr = chip.pc
        opcode = chip.fetch()
        d = chip.decode(opcode)
        print(f"{addr:03X}: {opcode:04X}   family={d['op']:X} x={d['x']:X} "
              f"y={d['y']:X} nn={d['nn']:02X} nnn={d['nnn']:03X}")
