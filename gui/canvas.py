from __future__ import annotations

import math
from typing import Optional, TYPE_CHECKING

from PySide6.QtCore import (
    QLineF,
    QPointF,
    QRectF,
    Qt,
    Signal,
)
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QPen,
    QPainter,
    QPainterPath,
    QPolygonF,
    QTransform,
)
from PySide6.QtWidgets import (
    QGraphicsItem,
    QGraphicsEllipseItem,
    QGraphicsLineItem,
    QGraphicsObject,
    QGraphicsPathItem,
    QGraphicsPolygonItem,
    QGraphicsRectItem,
    QGraphicsScene,
    QGraphicsSimpleTextItem,
    QGraphicsView,
)

from core.models import Footprint, FootSide, Point2D, Trackway

if TYPE_CHECKING:
    from .main_window import AppController

TRACKWAY_COLORS = [
    "#E74C3C", "#3498DB", "#2ECC71", "#F39C12",
    "#9B59B6", "#1ABC9C", "#E67E22", "#34495E",
]


def color_for_index(i: int) -> str:
    return TRACKWAY_COLORS[i % len(TRACKWAY_COLORS)]


class FootprintItem(QGraphicsObject):
    footprintChanged = Signal(str)
    footprintSelected = Signal(str, str)

    def __init__(
        self,
        trackway_id: str,
        footprint: Footprint,
        color: str,
        scale: float = 1.0,
    ):
        super().__init__()
        self.trackway_id = trackway_id
        self.footprint = footprint
        self.color = QColor(color)
        self.scale_factor = scale
        self.setFlag(QGraphicsItem.ItemIsSelectable, True)
        self.setFlag(QGraphicsItem.ItemIsMovable, True)
        self.setFlag(QGraphicsItem.ItemSendsGeometryChanges, True)
        self.setAcceptHoverEvents(True)
        self._update_pos()

    def _update_pos(self):
        self.setPos(self.footprint.position.x * self.scale_factor,
                    -self.footprint.position.y * self.scale_factor)

    def refresh_from_model(self):
        self.prepareGeometryChange()
        self._update_pos()
        self.update()

    def _size_rect(self) -> QRectF:
        w = max(self.footprint.morphology.width * self.scale_factor, 10)
        h = max(self.footprint.morphology.length * self.scale_factor, 10)
        return QRectF(-w / 2, -h / 2, w, h)

    def boundingRect(self) -> QRectF:
        pad = 8
        r = self._size_rect()
        return r.adjusted(-pad, -pad - 18, pad, pad)

    def itemChange(self, change, value):
        if change == QGraphicsItem.ItemPositionChange and self.scene():
            new_pos: QPointF = value
            self.footprint.position = Point2D(
                new_pos.x() / self.scale_factor,
                -new_pos.y() / self.scale_factor,
            )
        if change == QGraphicsItem.ItemPositionHasChanged:
            self.footprintChanged.emit(self.footprint.id)
        if change == QGraphicsItem.ItemSelectedChange and value:
            self.footprintSelected.emit(self.trackway_id, self.footprint.id)
        return super().itemChange(change, value)

    def paint(self, painter, option, widget=None):
        rect = self._size_rect()
        is_left = self.footprint.side == FootSide.LEFT
        rotation = self.footprint.morphology.rotation if is_left else -self.footprint.morphology.rotation

        painter.save()
        painter.rotate(math.degrees(rotation))

        color = QColor(self.color)
        pen = QPen(color, 2)
        if self.isSelected():
            pen.setWidth(3)
            pen.setStyle(Qt.DashLine)
        painter.setPen(pen)
        fill = QColor(color)
        fill.setAlpha(50 if not self.isSelected() else 100)
        painter.setBrush(QBrush(fill))

        toe_count = max(self.footprint.morphology.toe_count, 3)
        path = QPainterPath()
        path.addRoundedRect(rect, rect.width() * 0.2, rect.height() * 0.3)
        painter.drawPath(path)

        painter.setPen(pen)
        tip_y = rect.top()
        toe_w = rect.width() / (toe_count + 1)
        for i in range(toe_count):
            tx = rect.left() + toe_w * (i + 1)
            toe_len = rect.height() * 0.3
            claw = self.footprint.morphology.claw_mark
            toe_color = QColor(color)
            toe_color.setAlpha(160)
            painter.setBrush(QBrush(toe_color))
            t_rect = QRectF(tx - toe_w * 0.35, tip_y - toe_len, toe_w * 0.7, toe_len)
            painter.drawRoundedRect(t_rect, 3, 3)
            if claw.value == "present":
                painter.setBrush(QBrush(color))
                tip = QPolygonF([
                    QPointF(tx, tip_y - toe_len - 8),
                    QPointF(tx - toe_w * 0.3, tip_y - toe_len),
                    QPointF(tx + toe_w * 0.3, tip_y - toe_len),
                ])
                painter.drawPolygon(tip)

        painter.restore()

        painter.setPen(QPen(Qt.black))
        font = QFont()
        font.setPointSize(8)
        font.setBold(True)
        painter.setFont(font)
        tag = f"{'L' if is_left else 'R'}{self.footprint.order}"
        br = self.boundingRect()
        painter.drawText(QRectF(br.left(), br.top(), br.width(), 16), Qt.AlignHCenter, tag)


class TrackwayMidlineItem(QGraphicsLineItem):
    pass


class TrackwayScene(QGraphicsScene):
    def __init__(self, controller=None):
        super().__init__()
        self.controller = controller
        self.setSceneRect(-200, -1000, 3000, 2000)
        self._grid_items = []
        self._trackway_items: dict[str, list[QGraphicsItem]] = {}
        self._midline_items: dict[str, QGraphicsLineItem] = {}
        self._relation_items: list[QGraphicsItem] = []
        self._draw_grid()
        self.scale_factor = 2.0

    def _draw_grid(self):
        pen = QPen(QColor(230, 230, 230))
        pen.setWidth(1)
        axis_pen = QPen(QColor(180, 180, 180))
        axis_pen.setWidth(2)
        step = 100
        for x in range(-200, 2800, step):
            line = QGraphicsLineItem(x, -1000, x, 1000)
            line.setPen(axis_pen if x == 0 else pen)
            self.addItem(line)
            self._grid_items.append(line)
        for y in range(-1000, 1000, step):
            line = QGraphicsLineItem(-200, y, 2800, y)
            line.setPen(axis_pen if y == 0 else pen)
            self.addItem(line)
            self._grid_items.append(line)

    def clear_trackways(self):
        all_items = []
        for items in self._trackway_items.values():
            all_items.extend(items)
        for m in self._midline_items.values():
            all_items.append(m)
        all_items.extend(self._relation_items)
        for it in all_items:
            self.removeItem(it)
        self._trackway_items.clear()
        self._midline_items.clear()
        self._relation_items.clear()

    def draw_trackway(
        self,
        trackway: Trackway,
        index: int,
        show_midline: bool = True,
        analysis=None,
    ):
        if trackway.id in self._trackway_items:
            self.remove_trackway(trackway.id)
        color = color_for_index(index)
        items: list[QGraphicsItem] = []

        fps = trackway.sorted_footprints()
        if len(fps) >= 2:
            pen = QPen(QColor(color))
            pen.setWidth(2)
            pen.setStyle(Qt.DotLine)
            for i in range(1, len(fps)):
                a = fps[i - 1]
                b = fps[i]
                ax = a.position.x * self.scale_factor
                ay = -a.position.y * self.scale_factor
                bx = b.position.x * self.scale_factor
                by = -b.position.y * self.scale_factor
                line = QGraphicsLineItem(ax, ay, bx, by)
                line.setPen(pen)
                line.setZValue(-1)
                self.addItem(line)
                items.append(line)

        for fp in fps:
            fi = FootprintItem(trackway.id, fp, color, self.scale_factor)
            fi.footprintChanged.connect(self._on_fp_changed)
            fi.footprintSelected.connect(self._on_fp_selected)
            self.addItem(fi)
            items.append(fi)

        self._trackway_items[trackway.id] = items

        if show_midline and analysis is not None:
            md = analysis.measurements.midline_direction
            if md is not None and fps:
                mid_x = sum(f.position.x for f in fps) / len(fps)
                mid_y = sum(f.position.y for f in fps) / len(fps)
                total_len = fps[0].position.distance_to(fps[-1].position)
                half = max(total_len / 2, 100)
                dx = math.cos(md) * half
                dy = math.sin(md) * half
                x1 = (mid_x - dx) * self.scale_factor
                y1 = -(mid_y - dy) * self.scale_factor
                x2 = (mid_x + dx) * self.scale_factor
                y2 = -(mid_y + dy) * self.scale_factor
                pen = QPen(QColor(color))
                pen.setWidth(3)
                pen.setStyle(Qt.DashLine)
                line = QGraphicsLineItem(x1, y1, x2, y2)
                line.setPen(pen)
                line.setZValue(-2)
                self.addItem(line)
                self._midline_items[trackway.id] = line

    def remove_trackway(self, trackway_id: str):
        items = self._trackway_items.pop(trackway_id, [])
        for it in items:
            self.removeItem(it)
        mid = self._midline_items.pop(trackway_id, None)
        if mid is not None:
            self.removeItem(mid)

    def draw_relations(self, relations, trackways, analyses):
        for it in self._relation_items:
            self.removeItem(it)
        self._relation_items.clear()
        id_to_tw = {t.id: t for t in trackways}
        id_to_idx = {t.id: i for i, t in enumerate(trackways)}
        for r in relations:
            ta = id_to_tw.get(r.trackway_a_id)
            tb = id_to_tw.get(r.trackway_b_id)
            if not ta or not tb or not ta.footprints or not tb.footprints:
                continue
            ax = sum(f.position.x for f in ta.footprints) / len(ta.footprints)
            ay = sum(f.position.y for f in ta.footprints) / len(ta.footprints)
            bx = sum(f.position.x for f in tb.footprints) / len(tb.footprints)
            by = sum(f.position.y for f in tb.footprints) / len(tb.footprints)
            qax = ax * self.scale_factor
            qay = -ay * self.scale_factor
            qbx = bx * self.scale_factor
            qby = -by * self.scale_factor
            if r.relation_type == "parallel_same_direction":
                color = QColor("#2ECC71")
                label = f"结伴同行 {int(r.confidence*100)}%"
            elif r.relation_type == "converging_chase":
                color = QColor("#E74C3C")
                label = f"追逐 {int(r.confidence*100)}%"
            else:
                color = QColor("#F39C12")
                label = r.relation_type
            color.setAlpha(200)
            pen = QPen(color, 4, Qt.DashDotLine)
            line = QGraphicsLineItem(qax, qay, qbx, qby)
            line.setPen(pen)
            line.setZValue(-5)
            self.addItem(line)
            self._relation_items.append(line)
            midx = (qax + qbx) / 2
            midy = (qay + qby) / 2
            txt = QGraphicsSimpleTextItem(label)
            f = QFont()
            f.setBold(True)
            f.setPointSize(10)
            txt.setFont(f)
            txt.setBrush(QBrush(color))
            br = txt.boundingRect()
            txt.setPos(midx - br.width() / 2, midy - br.height() / 2)
            bg = QGraphicsRectItem(midx - br.width() / 2 - 6, midy - br.height() / 2 - 3,
                                   br.width() + 12, br.height() + 6)
            bg.setBrush(QBrush(QColor(255, 255, 255, 230)))
            bg.setPen(QPen(color, 2))
            bg.setZValue(-4)
            self.addItem(bg)
            self.addItem(txt)
            self._relation_items.extend([bg, txt])

    def _on_fp_changed(self, fp_id: str):
        if self.controller:
            self.controller.on_footprint_moved(fp_id)

    def _on_fp_selected(self, tw_id: str, fp_id: str):
        if self.controller:
            self.controller.on_footprint_selected(tw_id, fp_id)


class TrackwayView(QGraphicsView):
    def __init__(self, scene: TrackwayScene):
        super().__init__(scene)
        self.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        self.setDragMode(QGraphicsView.RubberBandDrag)
        self.setBackgroundBrush(QBrush(QColor(250, 250, 248)))
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.zoom = 1.0

    def wheelEvent(self, event):
        if event.modifiers() & Qt.ControlModifier:
            factor = 1.15 if event.angleDelta().y() > 0 else 1 / 1.15
            self.zoom *= factor
            self.scale(factor, factor)
        else:
            super().wheelEvent(event)
