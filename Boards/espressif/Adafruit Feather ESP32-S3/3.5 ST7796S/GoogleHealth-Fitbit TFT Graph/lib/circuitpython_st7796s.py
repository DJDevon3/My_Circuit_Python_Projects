# SPDX-FileCopyrightText: 2026 DJDevon3
# SPDX-License-Identifier: MIT
# CircuitPython Driver for ST7796S display

# imports
from busdisplay import BusDisplay

try:
    import typing
    from typing import Any

    from fourwire import FourWire
except ImportError:
    pass


# Landscape Mode
_INIT_SEQUENCE = bytearray(
    b"\x01\x80\x01"  # Software reset and Delay 150ms
    b"\x11\x80\x01"  # Sleep out and Delay 500ms
    b"\x3A\x81\x55\x0A"  # Set color mode to 16 bits per pixel and Delay 10ms
    b"\x29\x80\x01"  # Display on and Delay 500ms
)


# pylint: disable=too-few-public-methods
class ST7796S(BusDisplay):
    """
    ST7796S display driver

    :param FourWire bus: bus that the display is connected to
    :param bool portrait: (Optional) Portrait or Landscape mode (default=False)
    :param bool invert: (Optional) Invert the colors (default=False)
    """

    def __init__(
        self, bus: FourWire, *, portrait: bool = False, invert: bool = False, **kwargs: Any
    ):
        init_sequence = bytearray(_INIT_SEQUENCE)

        if portrait:
            init_sequence += b"\x36\x01\x88"  # MADCTL for portrait mode
        else:
            init_sequence += b"\x36\x01\xE8"  # MADCTL for corrected landscape mode

        if invert:
            init_sequence += b"\x21\x00"  # INVON

        super().__init__(bus, init_sequence, **kwargs)
