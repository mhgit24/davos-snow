"""Colour helpers shared by the page sections."""


def ink_on(hex_color):
    """White or dark text, whichever reads better on this background colour."""
    h = hex_color.lstrip("#")
    def lin(v):
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    L = 0.2126 * lin(int(h[0:2], 16)) + 0.7152 * lin(int(h[2:4], 16)) + 0.0722 * lin(int(h[4:6], 16))
    white, dark = 1.05 / (L + 0.05), (L + 0.05) / 0.0662
    return "#ffffff" if white >= dark else "#0b1f4b"
