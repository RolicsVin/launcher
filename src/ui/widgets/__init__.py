"""Reusable PyQt widgets."""
import math, random

from config import (
    GLASS_TINT,
    GLASS_BORDER,
    SPARK_ANGLE,
    SPARK_SPEED,
    SPARK_LIFE,
    SPARK_SIZE,
    SPARK_RATE,
)
from PyQt6.QtCore import QPoint, QPointF, QRect, QRectF, QSize, Qt, QTimer, QElapsedTimer, QVariantAnimation, QEasingCurve, pyqtProperty
from PyQt6.QtGui import QColor, QCursor, QIcon, QImage, QPainter, QPainterPath, QPen, QPixmap, QRadialGradient
from PyQt6.QtWidgets import QPushButton, QWidget, QGraphicsBlurEffect, QGraphicsDropShadowEffect, QGraphicsPixmapItem, QGraphicsScene, QStylePainter, QStyleOptionButton, QStyle
class DragMixin:
    """Перетаскивание безрамочного окна за любое место."""
    drag_position = None

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.drag_position = (event.globalPosition().toPoint()
                                  - self.frameGeometry().topLeft())
            event.accept()

    def mouseMoveEvent(self, event):
        if (event.buttons() & Qt.MouseButton.LeftButton
                and self.drag_position is not None):
            self.move(event.globalPosition().toPoint() - self.drag_position)
            event.accept()

    def mouseReleaseEvent(self, event):
        self.drag_position = None
        event.accept()


class GlassButton(QPushButton):
    """Кнопка с размытым фоном из общей картинки."""

    # Кэш размытых фонов: одна картинка с одним радиусом размывается один раз
    _blur_cache: dict = {}

    def __init__(self, text: str, bg: QPixmap, bg_origin: QPoint, radius=30,
                 blur_radius=25, tint=GLASS_TINT, border=GLASS_BORDER,
                 text_color=QColor(255, 255, 255), icon=None, icon_size=18,
                 icon_spacing=8, parent=None):
        super().__init__(text, parent)
        self._bg = self._get_blurred(bg, blur_radius)
        self._bg_origin = bg_origin
        self._radius = radius
        self._tint = tint
        self._border = border
        self._text_color = text_color
        self._icon_spacing = icon_spacing
        self._hover = False
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(18)
        shadow.setOffset(0, 5)
        shadow.setColor(QColor(0, 0, 0, 175))
        self.setGraphicsEffect(shadow)

        if icon is not None:    # QIcon / QPixmap / путь к файлу
            self.setIcon(icon if isinstance(icon, QIcon) else QIcon(icon))
        if icon_size is not None:
            self.setIconSize(icon_size if isinstance(icon_size, QSize)
                             else QSize(icon_size, icon_size))

    @classmethod
    def _get_blurred(cls, pix: QPixmap, radius: float) -> QPixmap:
        key = (pix.cacheKey(), radius)
        if key not in cls._blur_cache:
            cls._blur_cache[key] = cls._blur_pixmap(pix, radius)
        return cls._blur_cache[key]

    @staticmethod
    def _blur_pixmap(pix: QPixmap, radius: float) -> QPixmap:
        w, h = pix.width(), pix.height()
        pad = int(radius * 2)

        # увеличенный холст, края картинки растягиваем в поля
        big = QImage(w + 2 * pad, h + 2 * pad,
                     QImage.Format.Format_ARGB32_Premultiplied)
        big.fill(Qt.GlobalColor.transparent)
        p = QPainter(big)
        p.drawPixmap(pad, pad, pix)
        p.drawPixmap(QRect(0, pad, pad, h), pix, QRect(0, 0, 1, h))
        p.drawPixmap(QRect(pad + w, pad, pad, h), pix, QRect(w - 1, 0, 1, h))
        p.drawPixmap(QRect(pad, 0, w, pad), pix, QRect(0, 0, w, 1))
        p.drawPixmap(QRect(pad, pad + h, w, pad), pix, QRect(0, h - 1, w, 1))
        img = pix.toImage()
        for x, y, src_x, src_y in ((0, 0, 0, 0), (pad + w, 0, w - 1, 0),
                                   (0, pad + h, 0, h - 1),
                                   (pad + w, pad + h, w - 1, h - 1)):
            p.fillRect(QRect(x, y, pad, pad), img.pixelColor(src_x, src_y))
        p.end()

        scene = QGraphicsScene()
        item = QGraphicsPixmapItem(QPixmap.fromImage(big))
        effect = QGraphicsBlurEffect()
        effect.setBlurRadius(radius)
        effect.setBlurHints(QGraphicsBlurEffect.BlurHint.QualityHint)
        item.setGraphicsEffect(effect)
        scene.addItem(item)

        out = QImage(big.size(), QImage.Format.Format_ARGB32_Premultiplied)
        out.fill(Qt.GlobalColor.transparent)
        p = QPainter(out)
        scene.render(p, QRectF(out.rect()), QRectF(big.rect()))
        p.end()

        return QPixmap.fromImage(out).copy(pad, pad, w, h)  # обрезаем поля

    def set_background(self, bg: QPixmap, bg_origin: QPoint):
        """Обновляет изображение, используемое под стеклянной кнопкой."""
        self._bg = self._get_blurred(bg, 25)
        self._bg_origin = bg_origin
        self.update()

    def set_colors(self, tint=None, border=None, text_color=None):
        """Меняет цвета на лету."""
        self._tint = tint if tint is not None else self._tint
        self._border = border if border is not None else self._border
        self._text_color = (text_color if text_color is not None
                            else self._text_color)
        self.update()

    def enterEvent(self, e):
        self._hover = True
        self.update()
        super().enterEvent(e)

    def leaveEvent(self, e):
        self._hover = False
        self.update()
        super().leaveEvent(e)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        path = QPainterPath()
        path.addRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5),
                            self._radius, self._radius)

        # размытый фон + полупрозрачная заливка
        p.save()
        p.setClipPath(path)
        src = self.geometry().translated(-self._bg_origin)
        p.drawPixmap(0, 0, self._bg, src.x(), src.y(),
                     src.width(), src.height())
        fill = QColor(self._tint)
        fill.setAlpha(25 if self.isDown() else (70 if self._hover else 45))
        p.fillPath(path, fill)
        p.restore()

        p.setPen(QPen(self._border, 1))
        p.drawPath(path)

        # иконка и текст центрируются как единый блок
        text = self.text()
        icon = self.icon()
        has_icon = not icon.isNull()
        icon_size = self.iconSize() if has_icon else QSize(0, 0)
        text_w = self.fontMetrics().horizontalAdvance(text) if text else 0
        gap = self._icon_spacing if (has_icon and text) else 0
        x = (self.width() - (icon_size.width() + gap + text_w)) // 2

        if has_icon:
            icon_rect = QRect(x, (self.height() - icon_size.height()) // 2,
                              icon_size.width(), icon_size.height())
            mode = (QIcon.Mode.Normal if self.isEnabled()
                    else QIcon.Mode.Disabled)
            icon.paint(p, icon_rect, Qt.AlignmentFlag.AlignCenter, mode)
            x += icon_size.width() + gap

        if text:
            p.setPen(self._text_color)
            p.drawText(QRect(x, 0, text_w, self.height()),
                       Qt.AlignmentFlag.AlignVCenter
                       | Qt.AlignmentFlag.AlignLeft, text)
        p.end()


class MattePanel(QWidget):
    """Полупрозрачная матовая панель с размытием текущего фона."""

    def __init__(self, background: QPixmap, background_origin: QPoint, parent=None):
        super().__init__(parent)
        self._bg = QPixmap()
        self._bg_origin = QPoint(background_origin)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.set_background(background, background_origin)

    def set_background(self, background: QPixmap, background_origin: QPoint):
        self._bg = (
            GlassButton._get_blurred(background, 25)
            if background is not None and not background.isNull()
            else QPixmap()
        )
        self._bg_origin = QPoint(background_origin)
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        path = QPainterPath()
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path.addRoundedRect(rect, 15, 15)
        painter.save()
        painter.setClipPath(path)
        if not self._bg.isNull():
            source = self.geometry().translated(-self._bg_origin)
            painter.drawPixmap(
                self.rect(), self._bg,
                QRect(source.x(), source.y(), self.width(), self.height())
            )
        painter.fillPath(path, QColor(18, 20, 26, 178))
        painter.restore()
        painter.setPen(QPen(QColor(220, 225, 235, 85), 1))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(path)
        painter.end()


class GameSwitchButton(QPushButton):
    """Кнопка выбора игры с плавным hover/selected-состоянием.

    Вокруг основной области зарезервировано место для увеличения и контура:
    это не даёт Qt обрезать отрисовку по границам самого виджета.
    """

    BUTTON_SIZE = 76
    # Дополнительный запас нужен для обводки с учётом hover-масштабирования.
    CANVAS_PADDING = 8

    def __init__(self, parent=None, button_size=None, canvas_padding=None, hover_scale=1.075, expand_layout=False):
        super().__init__(parent)
        self.BUTTON_SIZE = int(button_size or type(self).BUTTON_SIZE)
        self.CANVAS_PADDING = int(type(self).CANVAS_PADDING if canvas_padding is None else canvas_padding)
        self.HOVER_SCALE = max(1.0, float(hover_scale))
        self.EXPAND_LAYOUT = bool(expand_layout)
        self._base_padding = self.CANVAS_PADDING
        # Запас рассчитывается по внешней границе рамки с учётом
        # её толщины и hover-масштаба, иначе край рамки обрезается.
        outline_half_extent = self.BUTTON_SIZE / 2 + 3 + 0.75
        self._max_padding = math.ceil(
            outline_half_extent * self.HOVER_SCALE - self.BUTTON_SIZE / 2
        )
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(16)
        shadow.setOffset(0, 4)
        shadow.setColor(QColor(0, 0, 0, 170))
        self._shadow_effect = shadow
        self.setGraphicsEffect(shadow)
        self._visual_opacity = 1.0
        self.setFixedSize(self.BUTTON_SIZE + self._base_padding * 2,
                          self.BUTTON_SIZE + self._base_padding * 2)
        self._visual_progress = 0.0
        self._animation = QVariantAnimation(self)
        self._animation.setDuration(180)
        self._animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._animation.valueChanged.connect(self._set_visual_progress)
        self.toggled.connect(self._update_visual_state)

    def _button_rect(self):
        return QRect(
            (self.width() - self.BUTTON_SIZE) // 2,
            (self.height() - self.BUTTON_SIZE) // 2,
            self.BUTTON_SIZE,
            self.BUTTON_SIZE,
        )

    def _set_visual_progress(self, value):
        self._visual_progress = float(value)
        # Для обычной панели размер виджета остаётся постоянным:
        # визуальное увеличение не сдвигает соседние кнопки.
        # Карточки обзора могут расширять занимаемое место в layout.
        if self.EXPAND_LAYOUT:
            padding = round(
                self._base_padding
                + (self._max_padding - self._base_padding) * self._visual_progress
            )
            target_size = self.BUTTON_SIZE + padding * 2
            if self.width() != target_size or self.height() != target_size:
                self.setFixedSize(target_size, target_size)
        self.update()

    def _update_visual_state(self, *_):
        target = 1.0 if (self.underMouse() or self.isChecked()) else 0.0
        self._animation.stop()
        self._animation.setStartValue(self._visual_progress)
        self._animation.setEndValue(target)
        self._animation.start()

    def enterEvent(self, event):
        super().enterEvent(event)
        self._update_visual_state()

    def leaveEvent(self, event):
        super().leaveEvent(event)
        self._update_visual_state()

    def visualOpacity(self):
        return self._visual_opacity

    def setVisualOpacity(self, value):
        self._visual_opacity = max(0.0, min(1.0, float(value)))
        self._shadow_effect.setColor(
            QColor(0, 0, 0, round(170 * self._visual_opacity))
        )
        self.update()

    visualOpacity = pyqtProperty(float, fget=visualOpacity, fset=setVisualOpacity)

    def paintEvent(self, event):
        progress = self._visual_progress
        button_rect = self._button_rect()
        center = QPointF(self.rect().center())

        painter = QStylePainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setOpacity(self._visual_opacity)
        painter.translate(center)
        scale = 1.0 + (self.HOVER_SCALE - 1.0) * progress
        painter.scale(scale, scale)
        painter.translate(-center)

        # Содержимое обрезается по скруглённому контуру самой кнопки.
        clip_path = QPainterPath()
        clip_path.addRoundedRect(QRectF(button_rect), 15, 15)
        painter.save()
        painter.setClipPath(clip_path)
        option = QStyleOptionButton()
        self.initStyleOption(option)
        option.rect = button_rect
        painter.drawControl(QStyle.ControlElement.CE_PushButton, option)
        painter.restore()

        if progress > 0.001:
            color = (QColor(255, 255, 255) if self.isChecked()
                     else QColor(185, 190, 198))
            color.setAlphaF(progress)
            painter.setPen(QPen(color, 1.5))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            # Рамка рисуется в том же преобразованном пространстве,
            # поэтому увеличивается синхронно с изображением кнопки.
            outline = QRectF(button_rect).adjusted(-3, -3, 3, 3)
            painter.drawRoundedRect(outline, 15, 15)
        painter.end()


class Spark:
    __slots__ = ("x", "y", "vx", "vy", "evx", "evy", "age", "life", "size",
                 "color", "phase", "flicker")


class SparksOverlay(QWidget):
    """Искры, летящие из левого нижнего угла в правый верхний."""

    def __init__(self, parent, radius: float = 16):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self._radius = radius
        self._sparks: list[Spark] = []
        self._spawn_acc = 0.0

        # прогрев: чтобы при запуске искры уже были в полёте
        self._ready = False
        self._clock = QElapsedTimer()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(16)

    def setGeometry(self, *args):
        super().setGeometry(*args)
        if not self._ready and self.width() > 0:
            self._ready = True
            for _ in range(120):
                self._step(1 / 30)
            self._clock.start()

    def _spawn(self):
        w, h = self.width(), self.height()
        # точка на диагонали от (0, 70% высоты) до (30% ширины, низ)
        t = random.random()
        s = Spark()
        s.x = -10 + t * (w * 0.3 + 10)
        s.y = h * 0.7 + t * (h * 0.3 + 10)
        angle = math.radians(random.uniform(*SPARK_ANGLE))
        speed = random.uniform(*SPARK_SPEED)
        s.vx = math.cos(angle) * speed
        s.vy = -math.sin(angle) * speed
        s.evx, s.evy = s.vx, s.vy
        s.age = 0.0
        s.life = random.uniform(*SPARK_LIFE)
        s.size = random.uniform(*SPARK_SIZE)
        s.color = QColor(255, random.randint(110, 200), random.randint(30, 80))
        s.phase = random.uniform(0, math.tau)
        s.flicker = random.uniform(6, 14)
        self._sparks.append(s)

    def _step(self, dt: float):
        self._spawn_acc += SPARK_RATE * dt
        while self._spawn_acc >= 1:
            self._spawn_acc -= 1
            self._spawn()

        w, h = self.width(), self.height()
        alive = []
        for s in self._sparks:
            s.age += dt
            if s.age >= s.life:
                continue
            # лёгкое колебание поперёк траектории
            wobble = math.sin(s.age * 3 + s.phase) * 25
            s.evx = s.vx + wobble * 0.3
            s.evy = s.vy + wobble
            s.x += s.evx * dt
            s.y += s.evy * dt

            if -20 < s.x < w + 20 and -20 < s.y < h + 20:
                alive.append(s)
            
        self._sparks = alive

    def _tick(self):
        win = self.window()
        if not win.isVisible() or win.isMinimized():
            self._clock.restart()
            return
        dt = min(self._clock.restart() / 1000, 0.05)
        self._step(dt)
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        clip = QPainterPath()
        clip.addRoundedRect(QRectF(self.rect()), self._radius, self._radius)
        p.setClipPath(clip)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus)

        for s in self._sparks:
            k = s.age / s.life
            fade = math.sin(math.pi * k)                       # плавно появляется и гаснет
            flick = 0.7 + 0.3 * math.sin(s.age * s.flicker + s.phase)
            alpha = max(0.0, min(1.0, fade * flick))

            # направление считаем по фактической скорости
            speed = math.hypot(s.evx, s.evy) or 1.0
            ux, uy = s.evx / speed, s.evy / speed

            # хвост
            tail = s.size * 6
            tx = s.x - ux * tail
            ty = s.y - uy * tail
            c = QColor(s.color)
            c.setAlphaF(alpha * 0.5)
            p.setPen(QPen(c, s.size * 0.8, Qt.PenStyle.SolidLine,
                          Qt.PenCapStyle.RoundCap))
            p.drawLine(QPointF(tx, ty), QPointF(s.x, s.y))

            # свечение (круглое, поворот не нужен)
            glow_r = s.size * 4
            grad = QRadialGradient(QPointF(s.x, s.y), glow_r)
            c = QColor(s.color)
            c.setAlphaF(alpha * 0.6)
            grad.setColorAt(0, c)
            c.setAlphaF(0)
            grad.setColorAt(1, c)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(grad)
            p.drawEllipse(QPointF(s.x, s.y), glow_r, glow_r)

            # яркое ядро: эллипс, вытянутый вдоль направления полёта
            core = QColor(255, 240, 200)
            core.setAlphaF(alpha)
            p.setBrush(core)
            p.save()
            p.translate(s.x, s.y)
            p.rotate(math.degrees(math.atan2(s.evy, s.evx)))
            p.drawEllipse(QPointF(0, 0), s.size * 1.1, s.size * 0.5)
            p.restore()
        p.end()
