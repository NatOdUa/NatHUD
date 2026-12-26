"""
network_media.device_dialog
Device management dialog for NatHUD v2.23.
Tokyo Night dark styling, frameless draggable window, master toggle,
live scan progress, device cards with IP/MAC/protocol, and route selection.
"""

import html
from typing import Optional, Callable, Dict, Any
from ui_locale import dialog_translator
from qt_compat.QtCore import Qt, QPoint
from qt_compat.QtWidgets import (
    QDialog, QFrame, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QCheckBox, QScrollArea, QWidget, QInputDialog, QMessageBox, QLineEdit
)

from .models import DeviceInfo, ConnectionState
from network_remote_manager import NetworkRemoteManager


class NetworkMediaDeviceDialog(QDialog):
    def __init__(
        self,
        parent=None,
        cfg: Optional[Dict[str, Any]] = None,
        remote_manager: Optional[NetworkRemoteManager] = None,
        on_cfg_changed: Optional[Callable[[], None]] = None
    ):
        super().__init__(parent)
        self.ui = dialog_translator(parent)
        self.setWindowTitle(self.ui("NatHUD — Сетевые медиаустройства"))
        self.setFixedSize(580, 680)
        self.setWindowFlags(self.windowFlags() | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

        self.cfg = cfg or {}
        self.mgr = remote_manager
        self.on_cfg_changed = on_cfg_changed
        self._drag_pos = QPoint()

        self._init_ui()
        self._connect_signals()
        self._refresh_device_list()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event):
        if event.buttons() == Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_pos)
            event.accept()

    def _init_ui(self):
        root_l = QVBoxLayout(self)
        root_l.setContentsMargins(10, 10, 10, 10)

        self.container = QFrame(self)
        self.container.setStyleSheet("""
            QFrame#MainContainer {
                background: rgba(18, 20, 32, 0.98);
                border: 1px solid rgba(122, 162, 247, 0.35);
                border-radius: 12px;
            }
            QLabel {
                color: #c0caf5;
                font-family: 'Segoe UI', sans-serif;
            }
            QPushButton {
                background: rgba(41, 46, 66, 0.85);
                color: #c0caf5;
                border: 1px solid rgba(122, 162, 247, 0.3);
                border-radius: 6px;
                padding: 6px 12px;
                font-weight: 500;
            }
            QPushButton:hover {
                background: rgba(65, 72, 104, 0.9);
                border-color: #7aa2f7;
            }
            QPushButton:disabled {
                background: rgba(30, 32, 48, 0.5);
                color: #565f89;
                border-color: rgba(65, 72, 104, 0.3);
            }
            QCheckBox {
                color: #c0caf5;
                font-size: 13px;
                spacing: 8px;
            }
            QCheckBox::indicator {
                width: 18px;
                height: 18px;
                border-radius: 4px;
                border: 1px solid rgba(122, 162, 247, 0.5);
                background: rgba(26, 27, 38, 0.8);
            }
            QCheckBox::indicator:checked {
                background: #7aa2f7;
            }
            QScrollArea {
                border: none;
                background: transparent;
            }
        """)
        self.container.setObjectName("MainContainer")
        root_l.addWidget(self.container)

        c_layout = QVBoxLayout(self.container)
        c_layout.setContentsMargins(20, 16, 20, 16)
        c_layout.setSpacing(12)

        # Header
        h_layout = QHBoxLayout()
        v_title = QVBoxLayout()
        title_lbl = QLabel(self.ui("📡 Сетевые медиаустройства"))
        title_lbl.setStyleSheet("font-size: 17px; font-weight: bold; color: #7aa2f7;")
        sub_lbl = QLabel(self.ui("Дистанционное управление плеерами (Cast / DLNA / UPnP)"))
        sub_lbl.setStyleSheet("font-size: 11px; color: #7982a9;")
        v_title.addWidget(title_lbl)
        v_title.addWidget(sub_lbl)
        h_layout.addLayout(v_title)
        h_layout.addStretch()

        close_btn = QPushButton("✕")
        close_btn.setAccessibleName(self.ui("Закрыть"))
        close_btn.setFixedSize(28, 28)
        close_btn.setStyleSheet("""
            QPushButton {
                background: transparent;
                border: none;
                color: #7982a9;
                font-size: 14px;
                font-weight: bold;
            }
            QPushButton:hover {
                color: #f7768e;
            }
        """)
        close_btn.clicked.connect(self.accept)
        h_layout.addWidget(close_btn)
        c_layout.addLayout(h_layout)

        # Master Toggle
        self.cb_master = QCheckBox(self.ui("Включить поддержку сетевых медиаустройств"))
        is_enabled = self.cfg.get("network_media_enabled", False)
        self.cb_master.setChecked(is_enabled)
        self.cb_master.toggled.connect(self._on_master_toggled)
        c_layout.addWidget(self.cb_master)

        # Content Frame (active only when enabled)
        self.content_frame = QFrame()
        self.content_layout = QVBoxLayout(self.content_frame)
        self.content_layout.setContentsMargins(0, 0, 0, 0)
        self.content_layout.setSpacing(10)
        c_layout.addWidget(self.content_frame)

        # Actions Row
        act_row = QHBoxLayout()
        self.btn_scan = QPushButton(self.ui("🔍 Сканировать сеть"))
        self.btn_scan.clicked.connect(self._on_scan_clicked)
        act_row.addWidget(self.btn_scan)

        self.btn_add_manual = QPushButton(self.ui("➕ Добавить по IP"))
        self.btn_add_manual.clicked.connect(self._on_add_manual_clicked)
        act_row.addWidget(self.btn_add_manual)

        self.btn_add_mock = QPushButton(self.ui("🧪 Добавить Mock"))
        self.btn_add_mock.setToolTip(self.ui("Добавить тестовое виртуальное устройство для проверки без проектора"))
        self.btn_add_mock.clicked.connect(self._on_add_mock_clicked)
        import os as _os
        self.btn_add_mock.setVisible(_os.environ.get('NATHUD_DEV') == '1')
        act_row.addWidget(self.btn_add_mock)

        act_row.addStretch()
        self.content_layout.addLayout(act_row)

        # Device List Scroll Area
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.list_container = QWidget()
        self.list_layout = QVBoxLayout(self.list_container)
        self.list_layout.setContentsMargins(0, 0, 0, 0)
        self.list_layout.setSpacing(8)
        self.list_layout.addStretch()
        self.scroll.setWidget(self.list_container)
        self.content_layout.addWidget(self.scroll)

        # Status / Footer
        self.lbl_status = QLabel(self.ui("Готов к работе."))
        self.lbl_status.setStyleSheet("font-size: 11px; color: #565f89;")
        self.content_layout.addWidget(self.lbl_status)

        # Off mode info box
        self.lbl_off_info = QLabel(
            self.ui("Модуль отключен. Сетевые потоки, сокеты и multicast не используются.\n"
            "Все команды воспроизведения направляются локально на ПК.")
        )
        self.lbl_off_info.setStyleSheet("""
            background: rgba(26, 27, 38, 0.6);
            border: 1px dashed rgba(86, 95, 137, 0.4);
            border-radius: 8px;
            padding: 16px;
            color: #7982a9;
            font-size: 12px;
        """)
        c_layout.addWidget(self.lbl_off_info)

        self._update_master_view(is_enabled)

    def _connect_signals(self):
        if self.mgr:
            self.mgr.devices_changed.connect(self._refresh_device_list)
            self.mgr.scan_status.connect(self._on_scan_status)
            self.mgr.snapshot_changed.connect(self._on_snapshot_changed)

    def _update_master_view(self, enabled: bool):
        self.content_frame.setVisible(enabled)
        self.lbl_off_info.setVisible(not enabled)

    def _on_master_toggled(self, checked: bool):
        self.cfg["network_media_enabled"] = checked
        if self.mgr:
            if checked:
                self.mgr.enable()
                self.mgr.scan()
            else:
                self.mgr.disable()
        self._update_master_view(checked)
        if self.on_cfg_changed:
            self.on_cfg_changed()

    def _on_scan_clicked(self):
        if not self.mgr:
            return
        if self.btn_scan.text().startswith("⏹"):
            self.mgr.cancel_scan()
        else:
            self.mgr.scan()

    def _on_scan_status(self, is_scanning: bool, count: int):
        if is_scanning:
            self.btn_scan.setText(self.ui("⏹ Остановить поиск"))
            self.lbl_status.setText(self.ui(f"Сканирование LAN (Cast / DLNA)... Найдено устройств: {count}"))
        else:
            self.btn_scan.setText(self.ui("🔍 Сканировать сеть"))
            self.lbl_status.setText(self.ui(f"Сканирование завершено. Всего устройств: {count}"))
            self._refresh_device_list()

    def _on_snapshot_changed(self, snapshot):
        # Update cards status
        self._refresh_device_list()

    def _refresh_device_list(self):
        # Clear existing cards except stretch
        while self.list_layout.count() > 1:
            item = self.list_layout.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()

        # 1. Local PC Card
        is_local_active = True
        if self.mgr and self.mgr.router.is_remote:
            is_local_active = False

        local_card = self._create_local_card(is_local_active)
        self.list_layout.insertWidget(0, local_card)

        # 2. Remote Device Cards
        if not self.mgr:
            return

        devices = [dev for dev in self.mgr.registry.get_all() if dev.protocol != "browser"]
        for i, dev in enumerate(devices):
            card = self._create_device_card(dev)
            self.list_layout.insertWidget(i + 1, card)

    def _create_local_card(self, is_active: bool) -> QFrame:
        card = QFrame()
        card.setStyleSheet("""
            QFrame {
                background: rgba(30, 32, 48, 0.7);
                border: 1px solid rgba(122, 162, 247, 0.2);
                border-radius: 8px;
            }
        """)
        h = QHBoxLayout(card)
        h.setContentsMargins(12, 10, 12, 10)

        v_info = QVBoxLayout()
        t = QLabel(self.ui("💻 Этот компьютер (Локальный звук)"))
        t.setStyleSheet("font-weight: bold; font-size: 13px; color: #c0caf5;")
        d = QLabel(self.ui("Воспроизведение через локальный плеер (Feishin / SMTC / MPV)"))
        d.setStyleSheet("font-size: 11px; color: #7982a9;")
        v_info.addWidget(t)
        v_info.addWidget(d)
        h.addLayout(v_info)
        h.addStretch()

        btn_act = QPushButton(self.ui("✓ Активно" if is_active else "Выбрать"))
        btn_act.setEnabled(not is_active)
        if is_active:
            btn_act.setStyleSheet("background: rgba(122, 162, 247, 0.3); color: #7aa2f7; font-weight: bold;")
        btn_act.clicked.connect(self._select_local)
        h.addWidget(btn_act)
        return card

    def _create_device_card(self, dev: DeviceInfo) -> QFrame:
        card = QFrame()
        card.setStyleSheet("""
            QFrame {
                background: rgba(30, 32, 48, 0.7);
                border: 1px solid rgba(122, 162, 247, 0.2);
                border-radius: 8px;
            }
        """)
        h = QHBoxLayout(card)
        h.setContentsMargins(12, 10, 12, 10)

        v_info = QVBoxLayout()
        # Title + Badge
        proto_badge = f"[{dev.protocol.upper()}]"
        name_esc = html.escape(dev.display_name)
        t = QLabel(f"<span style='color: #7aa2f7; font-weight: bold;'>{proto_badge}</span> {name_esc}")
        t.setStyleSheet("font-size: 13px; color: #c0caf5;")

        mac_str = f"MAC: {dev.mac}" if dev.mac else "MAC: не предоставлен"
        model_str = f" | {dev.model_name}" if dev.model_name else ""
        sub_str = f"{dev.address}:{dev.port} | {mac_str}{model_str}"
        d = QLabel(sub_str)
        d.setStyleSheet("font-size: 11px; color: #7982a9;")

        v_info.addWidget(t)
        v_info.addWidget(d)
        h.addLayout(v_info)
        h.addStretch()

        # Check if active target
        is_active = (self.mgr is not None and self.mgr.router.is_remote and 
                     self.mgr.router.active_device and 
                     self.mgr.router.active_device.stable_id == dev.stable_id)

        btn_act = QPushButton(self.ui("✓ Активно" if is_active else "Выбрать"))
        btn_act.setEnabled(not is_active)
        if is_active:
            btn_act.setStyleSheet("background: rgba(122, 162, 247, 0.3); color: #7aa2f7; font-weight: bold;")
        btn_act.clicked.connect(lambda: self._select_remote(dev.stable_id))
        h.addWidget(btn_act)

        # Options button (rename / forget)
        btn_opt = QPushButton("⚙")
        btn_opt.setAccessibleName(self.ui("Настройки устройства"))
        btn_opt.setAccessibleDescription(dev.display_name)
        btn_opt.setFixedWidth(32)
        btn_opt.clicked.connect(lambda: self._show_device_options(dev))
        h.addWidget(btn_opt)

        return card

    def _select_local(self):
        if self.mgr:
            self.mgr.select_local()
        self._refresh_device_list()

    def _select_remote(self, stable_id: str):
        if self.mgr:
            self.mgr.select_target(stable_id)
        self._refresh_device_list()

    def _show_device_options(self, dev: DeviceInfo):
        from qt_compat.QtWidgets import QMenu
        menu = QMenu(self)
        menu.setStyleSheet("""
            QMenu {
                background: #1f2335;
                color: #c0caf5;
                border: 1px solid rgba(122, 162, 247, 0.4);
                border-radius: 6px;
                padding: 4px;
            }
            QMenu::item:selected {
                background: #3b4261;
            }
        """)
        a_rename = menu.addAction(self.ui("✏ Переименовать..."))
        a_save = menu.addAction(self.ui("⭐ Запомнить" if not dev.is_saved else "★ Запомнено"))
        a_forget = menu.addAction(self.ui("🗑 Забыть устройство"))

        pos = self.cursor().pos()
        chosen = menu.exec(pos)
        if chosen == a_rename:
            new_alias, ok = QInputDialog.getText(
                self, self.ui("Переименовать"), self.ui("Введите понятное имя устройства:"),
                text=dev.alias or dev.friendly_name
            )
            if ok and self.mgr:
                self.mgr.set_device_alias(dev.stable_id, new_alias)
        elif chosen == a_save:
            if self.mgr:
                self.mgr.save_device(dev.stable_id)
        elif chosen == a_forget:
            if dev.protocol == "kodi":
                try:
                    from .kodi_credentials import delete_credentials
                    delete_credentials(dev.address, dev.port)
                except Exception:
                    pass
            if self.mgr:
                self.mgr.forget_device(dev.stable_id)

    def _on_add_manual_clicked(self):
        proto_choice, ok = QInputDialog.getItem(
            self, self.ui("Протокол устройства"), self.ui("Выберите протокол для ручного добавления:"),
            [
                "Google Cast (Chromecast / Android TV)",
                "DLNA / UPnP MediaRenderer",
                "Kodi (JSON-RPC)",
                "Android TV Remote v2 (TLS/PIN)",
                "VLC (HTTP)",
                "MPC-HC / MPC-BE (Web)",
                "MPV / mpv.net (IPC Pipe)",
                "Foobar2000 (Beefweb)",
            ],
            0, False
        )
        if not ok or not proto_choice:
            return

        if "Cast" in proto_choice:
            proto_name, default_port, friendly_prefix = "cast", "8009", "Google Cast"
        elif "DLNA" in proto_choice:
            proto_name, default_port, friendly_prefix = "dlna", "8080", "DLNA"
        elif "Kodi" in proto_choice:
            proto_name, default_port, friendly_prefix = "kodi", "8080", "Kodi"
        elif "VLC" in proto_choice:
            proto_name, default_port, friendly_prefix = "vlc", "8080", "VLC"
        elif "MPC" in proto_choice:
            proto_name, default_port, friendly_prefix = "mpc", "13579", "MPC"
        elif "MPV" in proto_choice:
            proto_name, default_port, friendly_prefix = "mpv_ipc", "0", "MPV"
        elif "Foobar2000" in proto_choice:
            proto_name, default_port, friendly_prefix = "foobar", "8880", "Foobar2000"
        else:
            proto_name, default_port, friendly_prefix = "android_tv", "6466", "Android TV"

        location_url = None
        if proto_name == "mpv_ipc":
            from .local_players import is_valid_mpv_pipe
            pipe_path, ok_pipe = QInputDialog.getText(
                self, self.ui("Путь к именованному каналу MPV"),
                self.ui("Укажите корректный канал Windows, например \\\\.\\pipe\\mpvsocket"),
                text=r"\\.\pipe\mpvsocket"
            )
            if not ok_pipe or not pipe_path.strip():
                return
            pipe_path = pipe_path.strip()
            if not is_valid_mpv_pipe(pipe_path):
                QMessageBox.warning(
                    self, self.ui("Недопустимый адрес"),
                    self.ui("Укажите корректный канал Windows, например \\\\.\\pipe\\mpvsocket")
                )
                return
            ip, port, location_url = "127.0.0.1", 0, pipe_path
        else:
            default_ip = "127.0.0.1" if proto_name in ("vlc", "mpc", "foobar") else ""
            ip, ok2 = QInputDialog.getText(
                self, self.ui("IP-адрес / Хост"),
                self.ui("Введите IP-адрес или хост медиаустройства:"),
                text=default_ip
            )
            if not ok2 or not ip.strip():
                return
            ip = ip.strip()

            port_str, ok3 = QInputDialog.getText(
                self, self.ui("Порт"),
                f"Port ({friendly_prefix}: {default_port}):",
                text=default_port
            )
            if not ok3:
                return
            try:
                port = int(port_str.strip())
                if not (1 <= port <= 65535):
                    port = int(default_port)
            except ValueError:
                port = int(default_port)

            if proto_name == "dlna":
                loc_input, ok4 = QInputDialog.getText(
                    self, self.ui("URL описания DLNA (опционально)"),
                    self.ui("Полный URL description.xml (если известен, иначе оставить пустым):"),
                    text=f"http://{ip}:{port}/description.xml"
                )
                if ok4 and loc_input.strip():
                    location_url = loc_input.strip()

            if proto_name in ("vlc", "mpc", "foobar"):
                from .local_players import is_safe_local_or_lan_host
                if not is_safe_local_or_lan_host(ip, port):
                    QMessageBox.warning(
                        self, self.ui("Недопустимый адрес"),
                        self.ui("Разрешены только адрес 127.0.0.1 или локальный IPv4 частной сети RFC 1918.")
                    )
                    return
            else:
                from .discovery import is_safe_lan_location
                test_url = location_url if location_url else f"http://{ip}:{port}/"
                if not is_safe_lan_location(test_url):
                    QMessageBox.warning(
                        self, self.ui("Недопустимый адрес"),
                        self.ui("Разрешены только локальные IPv4-адреса частной сети RFC 1918 (10.x.x.x, 172.16-31.x.x, 192.168.x.x).\n"
                        "Публичные адреса, петлевые интерфейсы и доменные имена отклоняются.")
                    )
                    return

        if proto_name == "vlc":
            pwd, ok_pwd = QInputDialog.getText(
                self, "VLC",
                self.ui("Введите пароль HTTP для VLC (оставьте пустым для без изменения):"),
                QLineEdit.EchoMode.Password
            )
            if not ok_pwd:
                return
            if pwd:
                try:
                    from .local_players import save_player_secret
                    save_player_secret('vlc', ip, port, pwd)
                except Exception:
                    QMessageBox.warning(self, "VLC", self.ui("Не удалось безопасно сохранить учётные данные."))
                    return

        if proto_name == "kodi":
            username, ok_user = QInputDialog.getText(self, "Kodi", self.ui("Имя пользователя (пусто — без изменения сохранённых данных):"))
            if not ok_user:
                return
            if username.strip():
                password, ok_pass = QInputDialog.getText(self, "Kodi", self.ui("Пароль (HTTP Basic Auth передаётся по LAN без TLS):"), QLineEdit.EchoMode.Password)
                if not ok_pass:
                    return
                try:
                    from .kodi_credentials import save_credentials
                    save_credentials(ip, port, username.strip(), password)
                except Exception:
                    QMessageBox.warning(self, "Kodi", self.ui("Не удалось безопасно сохранить учётные данные."))
                    return

        if proto_name == "android_tv":
            from qt_compat.QtCore import QEventLoop, QThread, QTimer, pyqtSignal
            from qt_compat.QtWidgets import QProgressDialog
            from .adapters.android_tv import AndroidTvTlsClient

            fp, ok_fp = QInputDialog.getText(
                self,
                self.ui("Отпечаток сертификата Android TV"),
                self.ui("Введите доверенный SHA-256 отпечаток (sha256:...):"),
            )
            if not ok_fp or not fp.strip():
                return

            pairing_port = 6467 if port == 6466 else port + 1
            client = AndroidTvTlsClient()

            class _PairTaskThread(QThread):
                def __init__(self, fn):
                    super().__init__()
                    self._fn = fn
                    self.result = (False, "cancelled")

                def run(self):
                    try:
                        self.result = (bool(self._fn()), "")
                    except Exception as exc:
                        self.result = (False, str(exc))

            def _run_bg_step(label: str, fn) -> tuple[bool, str]:
                prog = QProgressDialog(label, "Отмена", 0, 0, self)
                prog.setWindowModality(Qt.WindowModality.WindowModal)
                prog.setMinimumDuration(0)
                prog.setAutoClose(False)
                prog.setAutoReset(False)
                loop = QEventLoop(self)
                cancelled = False
                th = _PairTaskThread(fn)
                timer = QTimer(self)
                timer.setSingleShot(True)

                def _on_cancel():
                    nonlocal cancelled
                    if cancelled:
                        return
                    cancelled = True
                    timer.stop()
                    client.cancel_pairing()
                    # Keep the worker and dialog alive until the native operation unwinds.
                    # Never destroy a running QThread or accept a late success.
                    prog.setLabelText(self.ui("Отмена: завершение сетевой операции…"))
                    prog.setCancelButton(None)
                    prog.show()

                th.finished.connect(loop.quit, Qt.ConnectionType.QueuedConnection)
                prog.canceled.connect(_on_cancel)
                timer.timeout.connect(_on_cancel)
                prog.show()
                timer.start(15000)
                th.start()
                loop.exec()
                th.wait()
                timer.stop()
                prog.canceled.disconnect(_on_cancel)
                prog.close()
                prog.deleteLater()
                timer.deleteLater()
                return (False, "cancelled") if cancelled else th.result

            started, err_msg = _run_bg_step(
                "Подключение к Android TV (TLS)...",
                lambda: client.begin_pairing(ip, pairing_port, fp.strip()),
            )
            if not started:
                client.cancel_pairing()
                if err_msg != "cancelled":
                    QMessageBox.warning(
                        self,
                        self.ui("Ошибка сопряжения"),
                        err_msg or "Устройство отклонило запрос сопряжения.",
                    )
                return

            pin, ok_pin = QInputDialog.getText(
                self, self.ui("PIN-код Android TV"), self.ui("Введите 6-символьный HEX PIN с экрана телевизора/проектора:")
            )
            if not ok_pin or not pin.strip():
                client.cancel_pairing()
                return

            paired, err_msg = _run_bg_step(
                "Проверка PIN-кода Android TV...",
                lambda: client.complete_pairing(ip, pin.strip(), fp.strip()),
            )
            if not paired:
                client.cancel_pairing()
                if err_msg != "cancelled":
                    QMessageBox.warning(
                        self,
                        self.ui("Ошибка сопряжения"),
                        err_msg or "Неверный PIN или ошибка проверки сертификата.",
                    )
                return

        stable_id = f"mpv_ipc:{location_url}" if proto_name == "mpv_ipc" else f"{proto_name}:{ip}:{port}"
        dev = DeviceInfo(
            stable_id=stable_id,
            friendly_name=f"{friendly_prefix} ({location_url if proto_name == 'mpv_ipc' else ip})",
            protocol=proto_name,
            address=ip,
            port=port,
            location_url=location_url,
            is_saved=True
        )
        if self.mgr:
            self.mgr.registry.add_or_update(dev)
            self.mgr.save_device(dev.stable_id)
            self._refresh_device_list()

    def _on_add_mock_clicked(self):
        """Add mock device for testing UI and controls without real projector/TV."""
        stable_id = "mock:wanbo_t2_max"
        dev = DeviceInfo(
            stable_id=stable_id,
            friendly_name="Проектор Wanbo T2 Max (Mock)",
            protocol="mock",
            address="192.168.1.100",
            port=8080,
            model_name="T2 Max Gen 2",
            vendor="Wanbo",
            mac="A4:C3:F0:88:12:34",
            is_saved=False  # Ephemeral test device: does not pollute persistent production registry
        )
        if self.mgr:
            self.mgr.registry.add_or_update(dev)
            self._refresh_device_list()
