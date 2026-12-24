from __future__ import annotations

import math
import random
from datetime import date
from typing import Any

from PySide6.QtCore import QEvent, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF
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
        self.kind = rng.randrange(1_000_000)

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
        motifs = self._season_motifs()
        for motif in self.motifs:
            draw, spins = motifs[motif.kind % len(motifs)]
            painter.save()
            painter.translate(motif.x, motif.y)
            painter.rotate(motif.angle if spins else math.sin(motif.phase) * 14)
            draw(painter, motif)
            painter.restore()
        painter.end()

    def _season_motifs(self) -> tuple[tuple[Any, bool], ...]:
        return {
            WINTER: (
                (self._snowflake, True),
                (self._snowflake, True),
                (self._star, True),
                (self._tree, False),
            ),
            SPRING: (
                (self._flower, True),
                (self._flower, True),
                (self._butterfly, False),
                (self._ladybug, False),
            ),
            SUMMER: (
                (self._sun_spark, True),
                (self._ice_cream, False),
                (self._beach_ball, True),
            ),
            AUTUMN: (
                (self._leaf, True),
                (self._leaf, True),
                (self._pumpkin, False),
                (self._mushroom, False),
            ),
        }[self.season]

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

    @staticmethod
    def _star(painter: QPainter, motif: _Motif) -> None:
        outer = motif.size / 2
        points = []
        for index in range(10):
            radius = outer if index % 2 == 0 else outer * 0.42
            angle = math.tau * index / 10 - math.pi / 2
            points.append(QPointF(math.cos(angle) * radius, math.sin(angle) * radius))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#f1c40f"))
        painter.drawPolygon(QPolygonF(points))

    @staticmethod
    def _tree(painter: QPainter, motif: _Motif) -> None:
        size = motif.size
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#6e4b2a"))
        painter.drawRect(QRectF(-size * 0.07, size * 0.3, size * 0.14, size * 0.2))
        painter.setBrush(QColor("#2e8b57"))
        for level, width in enumerate((0.5, 0.38, 0.26)):
            top = -size * 0.5 + level * size * 0.27
            painter.drawPolygon(
                QPolygonF(
                    [
                        QPointF(0, top),
                        QPointF(-size * width, top + size * 0.38),
                        QPointF(size * width, top + size * 0.38),
                    ]
                )
            )
        painter.setBrush(QColor("#e74c3c"))
        painter.drawEllipse(QPointF(-size * 0.1, size * 0.05), size * 0.04, size * 0.04)
        painter.drawEllipse(QPointF(size * 0.12, -size * 0.12), size * 0.04, size * 0.04)

    @staticmethod
    def _butterfly(painter: QPainter, motif: _Motif) -> None:
        size = motif.size
        wing = QColor(("#e17055", "#74b9ff", "#fd79a8")[motif.color_index])
        flap = 0.55 + 0.45 * abs(math.sin(motif.phase * 4))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(wing)
        for side in (-1, 1):
            painter.drawEllipse(QPointF(side * size * 0.28 * flap, -size * 0.12), size * 0.28 * flap, size * 0.32)
            painter.drawEllipse(QPointF(side * size * 0.22 * flap, size * 0.16), size * 0.2 * flap, size * 0.22)
        painter.setBrush(QColor("#2d3436"))
        painter.drawEllipse(QPointF(0, 0), size * 0.06, size * 0.36)

    @staticmethod
    def _ladybug(painter: QPainter, motif: _Motif) -> None:
        size = motif.size
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#2d3436"))
        painter.drawEllipse(QPointF(0, -size * 0.38), size * 0.15, size * 0.13)
        painter.setBrush(QColor("#d63031"))
        painter.drawEllipse(QPointF(0, 0), size * 0.32, size * 0.36)
        painter.setPen(QPen(QColor("#2d3436"), 1.2))
        painter.drawLine(QPointF(0, -size * 0.36), QPointF(0, size * 0.36))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#2d3436"))
        for dx, dy in ((-0.15, -0.1), (0.15, 0.08), (-0.14, 0.2), (0.15, -0.18)):
            painter.drawEllipse(QPointF(size * dx, size * dy), size * 0.06, size * 0.06)

    @staticmethod
    def _ice_cream(painter: QPainter, motif: _Motif) -> None:
        size = motif.size
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#d4a05a"))
        painter.drawPolygon(
            QPolygonF(
                [
                    QPointF(-size * 0.22, 0),
                    QPointF(size * 0.22, 0),
                    QPointF(0, size * 0.55),
                ]
            )
        )
        painter.setBrush(QColor(("#ff9ff3", "#feca57", "#54a0ff")[motif.color_index]))
        painter.drawEllipse(QPointF(0, -size * 0.1), size * 0.3, size * 0.28)
        painter.setBrush(QColor("#ff6b6b"))
        painter.drawEllipse(QPointF(0, -size * 0.42), size * 0.06, size * 0.06)

    @staticmethod
    def _beach_ball(painter: QPainter, motif: _Motif) -> None:
        radius = motif.size / 2.2
        colors = ("#e74c3c", "#f1c40f", "#3498db", "#ffffff")
        painter.setPen(Qt.PenStyle.NoPen)
        for index, color in enumerate(colors):
            painter.setBrush(QColor(color))
            painter.drawPie(
                QRectF(-radius, -radius, radius * 2, radius * 2),
                index * 90 * 16,
                90 * 16,
            )

    @staticmethod
    def _pumpkin(painter: QPainter, motif: _Motif) -> None:
        size = motif.size
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#e67e22"))
        for dx in (-0.2, 0.0, 0.2):
            painter.drawEllipse(QPointF(size * dx, 0), size * 0.22, size * 0.34)
        painter.setBrush(QColor("#3d7a37"))
        painter.drawRect(QRectF(-size * 0.04, -size * 0.46, size * 0.08, size * 0.16))

    @staticmethod
    def _mushroom(painter: QPainter, motif: _Motif) -> None:
        size = motif.size
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#f5e6c8"))
        painter.drawRect(QRectF(-size * 0.12, 0, size * 0.24, size * 0.34))
        painter.setBrush(QColor("#c0392b"))
        painter.drawPie(QRectF(-size * 0.42, -size * 0.42, size * 0.84, size * 0.84), 0, 180 * 16)
        painter.setBrush(QColor("#ffffff"))
        painter.drawEllipse(QPointF(-size * 0.14, -size * 0.14), size * 0.06, size * 0.06)
        painter.drawEllipse(QPointF(size * 0.15, -size * 0.1), size * 0.05, size * 0.05)
