"""Native Qt support window; no media commands, no configuration writes."""
from qt_compat.QtCore import Qt, QUrl
from qt_compat.QtGui import QColor, QDesktopServices, QPixmap
from qt_compat.QtWidgets import (QApplication, QDialog, QFrame, QHBoxLayout, QLabel,
                             QPlainTextEdit, QPushButton, QScrollArea, QVBoxLayout, QWidget)
from nat_support import load_destinations, load_labels, MENU_LABELS


def _label(text, parent=None):
    w = QLabel(text, parent)
    w.setTextFormat(Qt.TextFormat.PlainText)
    w.setWordWrap(True)
    return w


def _theme(theme):
    defaults = {'surface':'#171826','text':'#c0caf5','border':'#394257','btn_bg':'#24263c','accent':'#7aa2f7'}
    colors = {}
    for k, default in defaults.items():
        c = QColor(str(theme.get(k, default)))
        colors[k] = c.name() if c.isValid() else default
    return colors


def _style(theme):
    c = _theme(theme)
    return f'''QDialog, QWidget#supportContent {{background:{c['surface']};color:{c['text']};}}
        QLabel {{color:{c['text']};}} QFrame#supportCard {{border:1px solid {c['border']};border-radius:8px;}}
        QScrollArea {{border:none;}} QPushButton,QPlainTextEdit {{background:{c['btn_bg']};color:{c['text']};border:1px solid {c['border']};border-radius:5px;padding:6px;}}
        QPushButton:hover,QPushButton:focus {{border-color:{c['accent']};}}'''


class NatSupportDialog(QDialog):
    def __init__(self, parent, lang, theme, translate):
        super().__init__(parent)
        self.setWindowTitle('NAT — ' + MENU_LABELS.get(lang, MENU_LABELS['en']))
        self.setStyleSheet(_style(theme))
        self.resize(610, 670)
        screen = self.screen()
        if screen:
            area = screen.availableGeometry()
            self.resize(min(610, max(240, area.width()-40)), min(670, max(200, area.height()-60)))
        layout = QVBoxLayout(self)
        scroll = QScrollArea(self); scroll.setWidgetResizable(True)
        content = QWidget(); content.setObjectName('supportContent')
        body = QVBoxLayout(content); body.setSpacing(10)
        scroll.setWidget(content); layout.addWidget(scroll, 1)
        status = _label(''); status.setObjectName('supportStatus'); layout.addWidget(status)
        close = QPushButton(translate('close')); close.clicked.connect(self.close); layout.addWidget(close)
        try:
            destinations = load_destinations()
            labels = load_labels(); t = labels.get(lang, labels['en'])
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            # No legacy fallback. Do not show partial, potentially mismatched payment details.
            body.addWidget(_label(translate('support_unavailable'))); body.addStretch(); return
        title = _label('NAT · ' + t['title']); font = title.font(); font.setPointSize(font.pointSize()+5); font.setBold(True); title.setFont(font)
        body.addWidget(title); body.addWidget(_label(t['introduction'])); body.addWidget(_label(t['other_support']))
        body.addWidget(_label(t['payment_services']))
        for item in destinations:
            if item.id == 'tron':
                body.addWidget(_label(t['cryptocurrency'])); body.addWidget(_label(t['network_warning'])); body.addWidget(_label(t['copy_hint']))
            card = QFrame(); card.setObjectName('supportCard'); row = QVBoxLayout(card)
            heading = _label(item.title + (' · '+item.assets if item.assets else '')); f=heading.font(); f.setBold(True); heading.setFont(f); row.addWidget(heading)
            address = QPlainTextEdit(); address.setObjectName('supportValue_'+item.id); address.setReadOnly(True); address.setPlainText(item.value)
            address.setFixedHeight(max(56,address.fontMetrics().lineSpacing()*3+20)); row.addWidget(address)
            buttons=QHBoxLayout(); row.addLayout(buttons)
            copy=QPushButton(translate('copy')); copy.setObjectName('supportCopy_'+item.id)
            def copy_value(checked=False, value=item.value):
                QApplication.clipboard().setText(value); status.setText(translate('copied'))
            copy.clicked.connect(copy_value); buttons.addWidget(copy)
            if item.qr is not None:
                qr=QPushButton('QR'); qr.setObjectName('supportQR_'+item.id)
                qr.clicked.connect(lambda checked=False, i=item: self._show_qr(i, translate)); buttons.addWidget(qr)
            if item.link:
                link=QPushButton(t['open_link']); link.setObjectName('supportLink_'+item.id)
                def open_link(checked=False, value=item.value):
                    if not QDesktopServices.openUrl(QUrl(value)): status.setText(t['open_failed'])
                link.clicked.connect(open_link); buttons.addWidget(link)
            body.addWidget(card)
        body.addStretch()

    def _show_qr(self, item, translate):
        dialog=QDialog(self); dialog.setWindowTitle(item.title); dialog.setStyleSheet(self.styleSheet())
        layout=QVBoxLayout(dialog); layout.addWidget(_label(item.title+' '+item.assets))
        pix=QPixmap(str(item.qr)); image=QLabel(); image.setAlignment(Qt.AlignmentFlag.AlignCenter)
        if pix.isNull(): image.setText(translate('support_unavailable'))
        else: image.setPixmap(pix)  # original pixels, quiet zone intact
        layout.addWidget(image); layout.addWidget(_label(item.value))
        close=QPushButton(translate('close')); close.clicked.connect(dialog.close); layout.addWidget(close)
        dialog.exec()
