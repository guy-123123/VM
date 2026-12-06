# display.py
import threading
import tkinter as tk


class Display:
    def __init__(self, width: int = 32, height: int = 32, scale: int = 12,
                 title: str = "Virtual GPU Display"):
        self.width = width
        self.height = height
        self.scale = scale
        self.vram = [[0x000000 for _ in range(width)] for _ in range(height)]
        self._lock = threading.Lock()

        # --- text console state ---
        self.text_mode = False
        self.text_cols = max(1, width // 4)     # 3px glyph + 1px gap
        self.text_rows = max(1, height // 6)    # 5px glyph + 1px gap
        self.text_buf = [[" " for _ in range(self.text_cols)]
                         for _ in range(self.text_rows)]
        self.cursor_x = 0
        self.cursor_y = 0
        self.text_color = 0x00FF66

        self.root = tk.Tk()
        self.root.title(title)
        self.root.resizable(False, False)

        self.canvas = tk.Canvas(
            self.root,
            width=width * scale,
            height=height * scale,
            bg="black",
            highlightthickness=0,
        )
        self.canvas.pack()
        self.canvas.focus_set()
        self.root.focus_force()

        self.img = tk.PhotoImage(width=width, height=height)
        self.scaled_img = self.img.zoom(scale, scale)
        self.canvas_img = self.canvas.create_image(0, 0, anchor="nw",
                                                   image=self.scaled_img)

    # ---------- text console ----------

    def put_char(self, ch: str, color: int | None = None):
        """Append one character to the text console (scrolls)."""
        with self._lock:
            self.text_mode = True
            if color is not None:
                self.text_color = color & 0xFFFFFF
            if ch == "\n":
                self._newline_locked()
                return
            if ch == "\r":
                self.cursor_x = 0
                return
            if ch == "\t":
                for _ in range(4):
                    self._put_char_locked(" ")
                return
            if ord(ch) < 32:
                return
            self._put_char_locked(ch)

    def _put_char_locked(self, ch: str):
        if self.cursor_x >= self.text_cols:
            self._newline_locked()
        self.text_buf[self.cursor_y][self.cursor_x] = ch
        self.cursor_x += 1

    def _newline_locked(self):
        self.cursor_x = 0
        self.cursor_y += 1
        if self.cursor_y >= self.text_rows:
            self.text_buf.pop(0)
            self.text_buf.append([" " for _ in range(self.text_cols)])
            self.cursor_y = self.text_rows - 1

    def clear_text(self, color: int | None = None):
        with self._lock:
            if color is not None:
                self.text_color = color & 0xFFFFFF
            self.text_buf = [[" " for _ in range(self.text_cols)]
                             for _ in range(self.text_rows)]
            self.cursor_x = 0
            self.cursor_y = 0

    # ---------- pixel API (unchanged) ----------

    def set_pixel(self, x: int, y: int, color: int):
        with self._lock:
            if 0 <= x < self.width and 0 <= y < self.height:
                self.vram[y][x] = color & 0xFFFFFF

    def get_pixel(self, x: int, y: int) -> int:
        with self._lock:
            if 0 <= x < self.width and 0 <= y < self.height:
                return self.vram[y][x]
            return 0

    def clear(self, color: int = 0x000000):
        c = color & 0xFFFFFF
        with self._lock:
            for y in range(self.height):
                for x in range(self.width):
                    self.vram[y][x] = c
            self.text_mode = False

    def _blit_glyph(self, x: int, y: int, ch: str, color: int):
        glyph = FONT_3X5.get(ch.upper(), FONT_3X5.get(" ", 0))
        for row in range(5):
            for col in range(3):
                bit = 14 - (row * 3 + col)
                if (glyph >> bit) & 1:
                    px, py = x + col, y + row
                    if 0 <= px < self.width and 0 <= py < self.height:
                        self.vram[py][px] = color

    def _render_text_locked(self):
        # background
        for y in range(self.height):
            row = self.vram[y]
            for x in range(self.width):
                row[x] = 0x000000
        for ry, line in enumerate(self.text_buf):
            for rx, ch in enumerate(line):
                if ch != " ":
                    self._blit_glyph(rx * 4, ry * 6, ch, self.text_color)
        # cursor (underscore)
        cx, cy = self.cursor_x * 4, self.cursor_y * 6 + 5
        for dx in range(3):
            if 0 <= cx + dx < self.width and 0 <= cy < self.height:
                self.vram[cy][cx + dx] = self.text_color

    # ---------- refresh ----------

    def refresh(self):
        with self._lock:
            if self.text_mode:
                self._render_text_locked()
            rows = []
            for y in range(self.height):
                row_hex = " ".join(f"#{self.vram[y][x]:06x}"
                                   for x in range(self.width))
                rows.append("{" + row_hex + "}")
        try:
            self.img.put(" ".join(rows))
            self.scaled_img = self.img.zoom(self.scale, self.scale)
            self.canvas.itemconfig(self.canvas_img, image=self.scaled_img)
            self.root.update_idletasks()
            self.root.update()
        except tk.TclError:
            pass

    def mainloop(self):
        self.refresh()
        self.root.mainloop()


FONT_3X5 = {
    " ": 0b000_000_000_000_000, "0": 0b111_101_101_101_111,
    "1": 0b010_110_010_010_111, "2": 0b111_001_111_100_111,
    "3": 0b111_001_111_001_111, "4": 0b101_101_111_001_001,
    "5": 0b111_100_111_001_111, "6": 0b111_100_111_101_111,
    "7": 0b111_001_001_001_001, "8": 0b111_101_111_101_111,
    "9": 0b111_101_111_001_111, "A": 0b010_101_111_101_101,
    "B": 0b110_101_110_101_110, "C": 0b111_100_100_100_111,
    "D": 0b110_101_101_101_110, "E": 0b111_100_111_100_111,
    "F": 0b111_100_111_100_100, "G": 0b111_100_101_101_111,
    "H": 0b101_101_111_101_101, "I": 0b111_010_010_010_111,
    "J": 0b001_001_001_101_111, "K": 0b101_101_110_101_101,
    "L": 0b100_100_100_100_111, "M": 0b101_111_111_101_101,
    "N": 0b101_111_111_111_101, "O": 0b111_101_101_101_111,
    "P": 0b111_101_111_100_100, "Q": 0b111_101_101_111_001,
    "R": 0b111_101_110_101_101, "S": 0b111_100_111_001_111,
    "T": 0b111_010_010_010_010, "U": 0b101_101_101_101_111,
    "V": 0b101_101_101_101_010, "W": 0b101_101_111_111_101,
    "X": 0b101_101_010_101_101, "Y": 0b101_101_010_010_010,
    "Z": 0b111_001_010_100_111, ":": 0b000_010_000_010_000,
    "!": 0b010_010_010_000_010, "-": 0b000_000_111_000_000,
    "+": 0b000_010_111_010_000, ".": 0b000_000_000_000_010,
    "_": 0b000_000_000_000_111,
}
