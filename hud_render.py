"""Qt image and vector primitives, independent of the player controller."""
from qt_compat.QtCore import Qt, QSize, QRectF, QPointF, QBuffer, QByteArray, QIODevice
from qt_compat.QtGui import QColor, QPixmap, QIcon, QPainter, QPainterPath, QFont, QPolygonF, QImageReader
from qt_compat.QtWidgets import QApplication

def extract_dominant_color(qimg):
    if qimg.isNull():
        return (122, 162, 247)
    small = qimg.scaled(16, 16, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
    r_total, g_total, b_total, count = 0, 0, 0, 0
    max_sat = 0
    best_rgb = (122, 162, 247)
    for y in range(16):
        for x in range(16):
            c = small.pixelColor(x, y)
            r, g, b = c.red(), c.green(), c.blue()
            brightness = (r * 299 + g * 587 + b * 114) // 1000
            if brightness < 30 or brightness > 235:
                continue
            mx = max(r, g, b)
            mn = min(r, g, b)
            sat = (mx - mn) / mx if mx > 0 else 0
            if sat > max_sat:
                max_sat = sat
                best_rgb = (r, g, b)
            r_total += r
            g_total += g
            b_total += b
            count += 1
    if max_sat > 0.2:
        return best_rgb
    elif count > 0:
        return (r_total // count, g_total // count, b_total // count)
    return (122, 162, 247)

def decode_bounded_cover(data):
    # Bound compressed payload and decoded dimensions before allocating artwork.
    if not isinstance(data, (bytes, bytearray)) or not data or len(data) > 4 * 1024 * 1024:
        return QPixmap()
    buffer = QBuffer()
    buffer.setData(QByteArray(bytes(data)))
    if not buffer.open(QIODevice.OpenModeFlag.ReadOnly):
        return QPixmap()
    reader = QImageReader(buffer)
    reader.setAutoTransform(True)
    size = reader.size()
    if not size.isValid() or size.width() > 4096 or size.height() > 4096:
        return QPixmap()
    if max(size.width(), size.height()) > 640:
        size.scale(QSize(640, 640), Qt.AspectRatioMode.KeepAspectRatio)
        reader.setScaledSize(size)
    image = reader.read()
    if image.isNull():
        return QPixmap()
    if max(image.width(), image.height()) > 640:
        image = image.scaled(640, 640, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
    return QPixmap.fromImage(image)

def make_rounded_pixmap(pixmap: QPixmap, size: int = 44, radius: int = 6, dpr=None) -> QPixmap:
    if pixmap.isNull():
        return QPixmap()
    # Render actual device pixels, not a scaled copy of a 44px thumbnail.
    if dpr is None:
        dpr = QApplication.primaryScreen().devicePixelRatio() if QApplication.primaryScreen() else 1.0
    dpr=max(1.,min(4.,float(dpr)))
    size=max(1,round(size*dpr)); radius=radius*dpr
    if min(pixmap.width(),pixmap.height()) < size/2:
        result=create_default_cover_pixmap(size,round(radius)); result.setDevicePixelRatio(dpr); return result
    scaled = pixmap.scaled(size, size, Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation)
    crop_x = max(0, (scaled.width() - size) // 2)
    crop_y = max(0, (scaled.height() - size) // 2)
    cropped = scaled.copy(crop_x, crop_y, size, size)

    target = QPixmap(size, size)
    target.fill(Qt.GlobalColor.transparent)
    painter = QPainter(target)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    path = QPainterPath()
    path.addRoundedRect(0, 0, size, size, radius, radius)
    painter.setClipPath(path)
    painter.drawPixmap(0, 0, cropped)
    painter.end()
    target.setDevicePixelRatio(dpr)
    return target

def create_default_cover_pixmap(size: int = 44, radius: int = 6, dpr=1.) -> QPixmap:
    dpr=max(1.,min(4.,float(dpr)))
    size=max(1,round(size*dpr)); radius=radius*dpr
    target = QPixmap(size, size)
    target.fill(Qt.GlobalColor.transparent)
    p = QPainter(target)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    path = QPainterPath()
    path.addRoundedRect(0, 0, size, size, radius, radius)
    p.fillPath(path, QColor(255, 255, 255, 12))
    p.setPen(QColor(255, 255, 255, 25))
    p.drawPath(path)
    f=QFont("Segoe UI Emoji"); f.setPixelSize(max(6,round(size*.50))); p.setFont(f)
    p.setPen(QColor(180, 190, 220, 180))
    p.drawText(0, 0, size, size, Qt.AlignmentFlag.AlignCenter, "💿")
    p.end()
    target.setDevicePixelRatio(dpr)
    return target

def make_media_icon(kind, normal_color="#c0caf5", hover_color="#ffffff", size=32):
    """Draw crisp, anti-aliased vector playback & utility icons with no Windows emoji font artifacts."""
    from qt_compat.QtGui import QPen
    import math
    icon = QIcon()
    for color, mode in [(normal_color, QIcon.Mode.Normal), (hover_color, QIcon.Mode.Active)]:
        for px in sorted({10,12,14,16,20,24,32,48,64,96,int(size)}):
            pix = QPixmap(px, px)
            pix.fill(Qt.GlobalColor.transparent)
            p = QPainter(pix)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            col = QColor(color)
            p.setBrush(col)
            p.setPen(Qt.PenStyle.NoPen)
            s = float(px)
            sw = max(1.2, s * 0.085)
            pen = QPen(col, sw, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
            if kind == 'prev':
                bar_w = s * 0.12
                p.drawRoundedRect(QRectF(s * 0.15, s * 0.22, bar_w, s * 0.56), 1.0, 1.0)
                t1 = QPolygonF([QPointF(s * 0.55, s * 0.22), QPointF(s * 0.28, s * 0.5), QPointF(s * 0.55, s * 0.78)])
                p.drawPolygon(t1)
                t2 = QPolygonF([QPointF(s * 0.85, s * 0.22), QPointF(s * 0.58, s * 0.5), QPointF(s * 0.85, s * 0.78)])
                p.drawPolygon(t2)
            elif kind == 'next':
                bar_w = s * 0.12
                p.drawRoundedRect(QRectF(s * 0.73, s * 0.22, bar_w, s * 0.56), 1.0, 1.0)
                t1 = QPolygonF([QPointF(s * 0.45, s * 0.22), QPointF(s * 0.72, s * 0.5), QPointF(s * 0.45, s * 0.78)])
                p.drawPolygon(t1)
                t2 = QPolygonF([QPointF(s * 0.15, s * 0.22), QPointF(s * 0.42, s * 0.5), QPointF(s * 0.15, s * 0.78)])
                p.drawPolygon(t2)
            elif kind == 'play':
                t = QPolygonF([QPointF(s * 0.30, s * 0.22), QPointF(s * 0.80, s * 0.5), QPointF(s * 0.30, s * 0.78)])
                p.drawPolygon(t)
            elif kind == 'pause':
                bw = s * 0.20
                p.drawRoundedRect(QRectF(s * 0.24, s * 0.22, bw, s * 0.56), 1.5, 1.5)
                p.drawRoundedRect(QRectF(s * 0.56, s * 0.22, bw, s * 0.56), 1.5, 1.5)
            elif kind in ('unmute', 'mute'):
                body = QPolygonF([
                    QPointF(s * 0.16, s * 0.38), QPointF(s * 0.34, s * 0.38),
                    QPointF(s * 0.54, s * 0.20), QPointF(s * 0.54, s * 0.80),
                    QPointF(s * 0.34, s * 0.62), QPointF(s * 0.16, s * 0.62),
                ])
                p.drawPolygon(body)
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(pen)
                if kind == 'unmute':
                    p.drawArc(QRectF(s * 0.44, s * 0.33, s * 0.26, s * 0.34), -55 * 16, 110 * 16)
                    p.drawArc(QRectF(s * 0.46, s * 0.20, s * 0.38, s * 0.60), -55 * 16, 110 * 16)
                else:
                    p.drawLine(QPointF(s * 0.64, s * 0.36), QPointF(s * 0.86, s * 0.64))
                    p.drawLine(QPointF(s * 0.86, s * 0.36), QPointF(s * 0.64, s * 0.64))
            elif kind in ('like', 'liked'):
                pts = []
                cx, cy, ro, ri = s * 0.5, s * 0.51, s * 0.34, s * 0.145
                for i in range(10):
                    ang = math.radians(-90 + i * 36)
                    r = ro if i % 2 == 0 else ri
                    pts.append(QPointF(cx + math.cos(ang) * r, cy + math.sin(ang) * r))
                star = QPolygonF(pts)
                if kind == 'liked':
                    p.drawPolygon(star)
                else:
                    p.setBrush(Qt.BrushStyle.NoBrush)
                    p.setPen(pen)
                    p.drawPolygon(star)
            elif kind in ('repeat', 'repeat_one'):
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(pen)
                p.drawRoundedRect(QRectF(s * 0.18, s * 0.26, s * 0.64, s * 0.48), s * 0.14, s * 0.14)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(col)
                p.drawPolygon(QPolygonF([QPointF(s * 0.64, s * 0.15), QPointF(s * 0.80, s * 0.26), QPointF(s * 0.64, s * 0.37)]))
                p.drawPolygon(QPolygonF([QPointF(s * 0.36, s * 0.63), QPointF(s * 0.20, s * 0.74), QPointF(s * 0.36, s * 0.85)]))
                if kind == 'repeat_one':
                    p.setPen(col)
                    f = QFont('Segoe UI')
                    f.setPixelSize(max(6, round(s * 0.36)))
                    f.setBold(True)
                    p.setFont(f)
                    p.drawText(QRectF(0, 0, s, s), Qt.AlignmentFlag.AlignCenter, '1')
            elif kind == 'lyrics':
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(pen)
                p.drawLine(QPointF(s * 0.20, s * 0.28), QPointF(s * 0.80, s * 0.28))
                p.drawLine(QPointF(s * 0.20, s * 0.50), QPointF(s * 0.80, s * 0.50))
                p.drawLine(QPointF(s * 0.20, s * 0.72), QPointF(s * 0.60, s * 0.72))
            elif kind == 'cast':
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(pen)
                p.drawArc(QRectF(s * 0.16, s * 0.22, s * 0.68, s * 0.68), 35 * 16, 110 * 16)
                p.drawArc(QRectF(s * 0.28, s * 0.38, s * 0.44, s * 0.44), 35 * 16, 110 * 16)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(col)
                p.drawEllipse(QPointF(s * 0.50, s * 0.70), s * 0.08, s * 0.08)
            elif kind in ('pin', 'unpin'):
                p.setBrush(col if kind == 'pin' else Qt.BrushStyle.NoBrush)
                p.setPen(pen)
                p.drawEllipse(QPointF(s * 0.50, s * 0.38), s * 0.16, s * 0.16)
                p.drawLine(QPointF(s * 0.50, s * 0.54), QPointF(s * 0.50, s * 0.82))
            elif kind == 'close':
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(pen)
                p.drawLine(QPointF(s * 0.28, s * 0.28), QPointF(s * 0.72, s * 0.72))
                p.drawLine(QPointF(s * 0.72, s * 0.28), QPointF(s * 0.28, s * 0.72))
            p.end()
            icon.addPixmap(pix, mode)
    return icon
