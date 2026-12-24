from __future__ import annotations

import math
import random
from datetime import date

from PySide6.QtCore import QEvent, QPointF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QWidget

WINTER = "winter"
SPRING = "spring"
SUMMER = "summer"
AUTUMN = "autumn"


def current_season(today: date | None = None) -> str:
    month = (today or date.today()).month
    if month in (12, 1, 2):
        return WINTER
    if month in (3, 4, 5):
        return SPRING
    if month in (6, 7, 8):
        return SUMMER
    return AUTUMN


class _Motif:
    def __init__(self, width: int, height: int, rng: random.Random) -> None:
        self.rng = rng
        self.x = rng.uniform(0, width)
        self.y = rng.uniform(0, height)
        self.size = rng.uniform(10, 24)
        self.speed = rng.uniform(0.6, 1.8)
        self.sway = rng.uniform(0.5, 1.5)
        self.phase = rng.uniform(0, math.tau)
        self.angle = rng.uniform(0, 360)
        self.spin = rng.uniform(-1.5, 1.5)
        self.color_index = rng.randrange(3)

    def step(self, width: int, height: int, direction: int) -> None:
        self.y += self.speed * direction
        self.phase += 0.03
        self.x += math.sin(self.phase) * self.sway
        self.angle += self.spin
        if direction > 0 and self.y > height + self.size:
            self.y = -self.size
            self.x = self.rng.uniform(0, width)
        elif direction < 0 and self.y < -self.size:
            self.y = height + self.size
            self.x = self.rng.uniform(0, width)


class SeasonOverlay(QWidget):
    """Transparente Ebene, die jahreszeitliche Motive über ein Widget legt."""

    motif_count = 22

    def __init__(self, parent: QWidget, season: str | None = None) -> None:
        super().__init__(parent)
        self.season = season or current_season()
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.setGeometry(parent.rect())
        rng = random.Random()
        self.motifs = [
            _Motif(max(1, self.width()), max(1, self.height()), rng)
            for _ in range(self.motif_count)
        ]
        self.timer = QTimer(self)
        self.timer.setInterval(40)
        self.timer.timeout.connect(self._advance)
        self.timer.start()
        parent.installEventFilter(self)
        self.show()
        self.raise_()

    def eventFilter(self, watched: object, event: object) -> bool:
        if (
            watched is self.parent()
            and isinstance(event, QEvent)
            and event.type() in (QEvent.Type.Resize, QEvent.Type.Show)
        ):
            self.setGeometry(self.parentWidget().rect())
            self.raise_()
        return False

    def _advance(self) -> None:
        direction = -1 if self.season == SUMMER else 1
        for motif in self.motifs:
            motif.step(self.width(), self.height(), direction)
        self.update()

    def paintEvent(self, _event: object) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setOpacity(0.55)
        draw = {
            WINTER: self._snowflake,
            SPRING: self._flower,
            SUMMER: self._sun_spark,
            AUTUMN: self._leaf,
        }[self.season]
        for motif in self.motifs:
            painter.save()
            painter.translate(motif.x, motif.y)
            painter.rotate(motif.angle)
            draw(painter, motif)
            painter.restore()
        painter.end()

    @staticmethod
    def _snowflake(painter: QPainter, motif: _Motif) -> None:
        radius = motif.size / 2
        painter.setPen(QPen(QColor("#7fb2e5"), 1.6))
        for arm in range(3):
            painter.save()
            painter.rotate(arm * 60)
            painter.drawLine(QPointF(-radius, 0), QPointF(radius, 0))
            for side in (-1, 1):
                painter.drawLine(
                    QPointF(side * radius * 0.6, 0),
                    QPointF(side * radius * 0.85, -radius * 0.25),
                )
                painter.drawLine(
                    QPointF(side * radius * 0.6, 0),
                    QPointF(side * radius * 0.85, radius * 0.25),
                )
            painter.restore()

    @staticmethod
    def _flower(painter: QPainter, motif: _Motif) -> None:
        petal = ("#f78fb3", "#fdcb6e", "#a29bfe")[motif.color_index]
        radius = motif.size / 3
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(petal))
        for index in range(5):
            angle = math.tau * index / 5
            painter.drawEllipse(
                QPointF(math.cos(angle) * radius, math.sin(angle) * radius),
                radius * 0.8,
                radius * 0.8,
            )
        painter.setBrush(QColor("#ffeaa7"))
        painter.drawEllipse(QPointF(0, 0), radius * 0.6, radius * 0.6)

    @staticmethod
    def _sun_spark(painter: QPainter, motif: _Motif) -> None:
        radius = motif.size / 3
        color = QColor(("#ffb300", "#ff8f00", "#ffd54f")[motif.color_index])
        painter.setPen(QPen(color, 2))
        for ray in range(8):
            angle = math.tau * ray / 8
            painter.drawLine(
                QPointF(math.cos(angle) * radius * 1.4, math.sin(angle) * radius * 1.4),
                QPointF(math.cos(angle) * radius * 2.0, math.sin(angle) * radius * 2.0),
            )
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color)
        painter.drawEllipse(QPointF(0, 0), radius, radius)

    @staticmethod
    def _leaf(painter: QPainter, motif: _Motif) -> None:
        color = QColor(("#d35400", "#e67e22", "#b7950b")[motif.color_index])
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color)
        painter.drawEllipse(QPointF(0, 0), motif.size / 2, motif.size / 4)
        painter.setPen(QPen(QColor("#6e2c00"), 1.2))
        painter.drawLine(QPointF(-motif.size / 2, 0), QPointF(motif.size / 2, 0))
