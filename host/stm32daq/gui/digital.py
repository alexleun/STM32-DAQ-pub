"""Digital inputs panel: live D0-D15 state from synchronous v6 blocks."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QGridLayout, QLabel, QVBoxLayout, QWidget


class DigitalPanel(QWidget):
    """Show the 16 DIO input bits and the current 16-bit word."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._word = QLabel("DIO -")
        word_font = QFont("Consolas")
        word_font.setPointSize(11)
        word_font.setBold(True)
        self._word.setFont(word_font)
        self._message = QLabel("")
        self._message.setWordWrap(True)
        self._message.setStyleSheet("color: #777;")

        self._bits: list[QLabel] = []
        self._grid_widget = QWidget(self)
        grid = QGridLayout(self._grid_widget)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(2)
        bit_font = QFont("Consolas")
        bit_font.setPointSize(9)
        for bit in range(16):
            label = QLabel(f"D{bit} -")
            label.setFont(bit_font)
            label.setMinimumWidth(48)
            grid.addWidget(label, bit // 4, bit % 4)
            label.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
            self._bits.append(label)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 6, 8, 6)
        layout.setSpacing(4)
        layout.addWidget(self._word)
        layout.addWidget(self._grid_widget)
        layout.addWidget(self._message)
        layout.addStretch(1)
        self._available = False

    @property
    def available(self) -> bool:
        return self._available

    def word_text(self) -> str:
        return self._word.text()

    def message_text(self) -> str:
        return self._message.text()

    def bit_text(self, bit: int) -> str:
        return self._bits[bit].text() if 0 <= bit < len(self._bits) else ""

    def set_unavailable(self, message: str = "Synchronous digital capture unavailable (protocol < 6)") -> None:
        self._available = False
        self._word.setText("DIO -")
        self._grid_widget.setVisible(False)
        self._message.setText(message)
        self._message.setVisible(True)

    def set_available(self) -> None:
        self._available = True
        self._grid_widget.setVisible(True)
        self._message.setVisible(False)

    def clear_word(self) -> None:
        if not self._available:
            return
        self._word.setText("DIO ----")
        for label in self._bits:
            bit = self._bits.index(label)
            label.setText(f"D{bit} -")

    def set_word(self, word: int) -> None:
        self.set_available()
        word &= 0xFFFF
        self._word.setText(f"DIO 0x{word:04x}")
        for bit, label in enumerate(self._bits):
            value = "1" if word & (1 << bit) else "0"
            label.setText(f"D{bit} {value}")
            label.setStyleSheet("color: #2e7d32; font-weight: bold;" if value == "1" else "color: #555;")
