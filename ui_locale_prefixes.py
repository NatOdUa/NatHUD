"""Extended dynamic status prefixes. Dynamic values are appended unchanged.
Order: de, es, fr, pl, pt, tr, zh, ja, ko.
"""
LANGS=('de','es','fr','pl','pt','tr','zh','ja','ko')
_ROWS=r"""
Сейчас активен: |Aktuell aktiv: |Activo: |Actuellement actif : |Obecnie aktywne: |Ativo agora: |Şu anda etkin: |当前活动：|現在アクティブ：|현재 활성:␠
Микшер браузера (Windows): |Browser-Mixer (Windows): |Mezclador del navegador (Windows): |Mixeur du navigateur (Windows) : |Mikser przeglądarki (Windows): |Misturador do navegador (Windows): |Tarayıcı mikseri (Windows): |浏览器混音器（Windows）：|ブラウザーミキサー（Windows）：|브라우저 믹서(Windows):␠
Микшер Windows: |Windows-Mixer: |Mezclador de Windows: |Mixeur Windows : |Mikser Windows: |Misturador do Windows: |Windows mikseri: |Windows 混音器：|Windows ミキサー：|Windows 믹서:␠
Перемотка: |Position: |Posición: |Position : |Pozycja: |Posição: |Konum: |播放位置：|再生位置：|재생 위치:␠
Непрозрачность: |Deckkraft: |Opacidad: |Opacité : |Krycie: |Opacidade: |Opaklık: |不透明度：|不透明度：|불투명도:␠
Ошибка: |Fehler: |Error: |Erreur : |Błąd: |Erro: |Hata: |错误：|エラー：|오류:␠
Статус авторизации: из переменных среды (|Authentifizierung: Umgebungsvariablen (|Autenticación: variables de entorno (|Authentification : variables d'environnement (|Uwierzytelnianie: zmienne środowiskowe (|Autenticação: variáveis de ambiente (|Kimlik doğrulama: ortam değişkenleri (|身份验证：环境变量（|認証：環境変数（|인증: 환경 변수 (
Статус авторизации: сохранено в Windows Credential Manager (|Authentifizierung: Windows-Anmeldeinformationsverwaltung (|Autenticación: Administrador de credenciales de Windows (|Authentification : Gestionnaire d'identification Windows (|Uwierzytelnianie: Menedżer poświadczeń Windows (|Autenticação: Gerenciador de Credenciais do Windows (|Kimlik doğrulama: Windows Kimlik Bilgileri Yöneticisi (|身份验证：Windows 凭据管理器（|認証：Windows 資格情報マネージャー（|인증: Windows 자격 증명 관리자 (
◻ Свернуть обратно в кубик (|◻ Zum Würfel verkleinern (|◻ Reducir a cubo (|◻ Réduire en cube (|◻ Zwiń do kostki (|◻ Reduzir para cubo (|◻ Küp biçimine küçült (|◻ 缩回方块（|◻ キューブに縮小（|◻ 큐브로 축소 (
↗ Развернуть в обычный плеер (|↗ Zum normalen Player erweitern (|↗ Ampliar al reproductor normal (|↗ Agrandir en lecteur normal (|↗ Rozwiń do zwykłego odtwarzacza (|↗ Expandir para o player normal (|↗ Normal oynatıcıya genişlet (|↗ 展开普通播放器（|↗ 通常プレーヤーに展開（|↗ 일반 플레이어로 확장 (
Полоса минимальной высоты (|Leiste mit Mindesthöhe (|Barra de altura mínima (|Barre de hauteur minimale (|Pasek o minimalnej wysokości (|Barra de altura mínima (|En düşük yükseklikte şerit (|最小高度条（|最小高さのバー（|최소 높이 바 (
🔄 Адаптивный (авто: |🔄 Adaptiv (Auto: |🔄 Adaptativo (auto: |🔄 Adaptatif (auto : |🔄 Adaptacyjny (auto: |🔄 Adaptativo (auto: |🔄 Uyarlanabilir (oto: |🔄 自适应（自动：|🔄 自動調整（自動：|🔄 적응형(자동:␠
Толщина рамки — |Rahmenstärke – |Grosor del borde – |Épaisseur de bordure – |Grubość obramowania – |Espessura da borda – |Kenarlık kalınlığı – |边框厚度 — |枠の太さ — |테두리 두께 –␠
Ctrl+Alt+Колесико (Источник): |Ctrl+Alt+Mausrad (Quelle): |Ctrl+Alt+rueda (fuente): |Ctrl+Alt+molette (source) : |Ctrl+Alt+kółko (źródło): |Ctrl+Alt+roda (fonte): |Ctrl+Alt+tekerlek (kaynak): |Ctrl+Alt+滚轮（来源）：|Ctrl+Alt+ホイール（ソース）：|Ctrl+Alt+휠(소스):␠
Ctrl+Клик: |Ctrl+Klick: |Ctrl+clic: |Ctrl+clic : |Ctrl+klik: |Ctrl+clique: |Ctrl+tıklama: |Ctrl+单击：|Ctrl+クリック：|Ctrl+클릭:␠
Ctrl+Колесико (Мут): |Ctrl+Mausrad (Stumm): |Ctrl+rueda (silencio): |Ctrl+molette (muet) : |Ctrl+kółko (wyciszenie): |Ctrl+roda (mudo): |Ctrl+tekerlek (sessiz): |Ctrl+滚轮（静音）：|Ctrl+ホイール（ミュート）：|Ctrl+휠(음소거):␠
Быстро: |Schnell: |Rápido: |Rapide : |Szybko: |Rápido: |Hızlı: |快速：|すばやく：|빠르게:␠
Тянуть колесиком: |Mit mittlerer Taste ziehen: |Arrastrar con botón central: |Glisser avec le bouton central : |Przeciągnij środkowym przyciskiem: |Arrastar com o botão do meio: |Orta düğmeyle sürükle: |使用中键拖动：|中央ボタンでドラッグ：|가운데 버튼으로 드래그:␠
▭ Плеер (|▭ Player (|▭ Reproductor (|▭ Lecteur (|▭ Odtwarzacz (|▭ Player (|▭ Oynatıcı (|▭ 播放器（|▭ プレーヤー（|▭ 플레이어 (
◻ Кубик (|◻ Würfel (|◻ Cubo (|◻ Cube (|◻ Kostka (|◻ Cubo (|◻ Küp (|◻ 方块（|◻ キューブ（|◻ 큐브 (
⚡ Скорость запрошена: |⚡ Angeforderte Geschwindigkeit: |⚡ Velocidad solicitada: |⚡ Vitesse demandée : |⚡ Żądana prędkość: |⚡ Velocidade solicitada: |⚡ İstenen hız: |⚡ 请求的速度：|⚡ 要求した速度：|⚡ 요청한 속도:␠
Сканирование LAN (Cast / DLNA)... Найдено устройств: |LAN-Suche (Cast / DLNA)... Geräte gefunden: |Buscando LAN (Cast / DLNA)... Dispositivos encontrados: |Recherche LAN (Cast / DLNA)... Appareils trouvés : |Skanowanie LAN (Cast / DLNA)... Znalezione urządzenia: |Buscando na LAN (Cast / DLNA)... Dispositivos encontrados: |LAN taranıyor (Cast / DLNA)... Bulunan cihazlar: |正在扫描局域网（Cast / DLNA）…发现设备：|LAN 検索中（Cast / DLNA）…検出数：|LAN 검색 중(Cast / DLNA)... 찾은 장치:␠
Сканирование завершено. Всего устройств: |Suche abgeschlossen. Geräte insgesamt: |Búsqueda terminada. Total de dispositivos: |Recherche terminée. Total d'appareils : |Skanowanie zakończone. Łącznie urządzeń: |Busca concluída. Total de dispositivos: |Tarama tamamlandı. Toplam cihaz: |扫描完成。设备总数：|検索完了。デバイス総数：|검색 완료. 전체 장치:␠
Выбор цвета: |Farbe wählen: |Elegir color: |Choisir une couleur : |Wybierz kolor: |Escolher cor: |Renk seç: |选择颜色：|色を選択：|색 선택:␠
Медиа вкладки: |Tab-Medien: |Multimedia de la pestaña: |Média de l'onglet : |Media karty: |Mídia da aba: |Sekme medyası: |标签页媒体：|タブのメディア：|탭 미디어:␠
Видео (YouTube): |Video (YouTube): |Vídeo (YouTube): |Vidéo (YouTube) : |Wideo (YouTube): |Vídeo (YouTube): |Video (YouTube): |视频（YouTube）：|動画（YouTube）：|동영상(YouTube):␠
Плеер: |Player: |Reproductor: |Lecteur : |Odtwarzacz: |Player: |Oynatıcı: |播放器：|プレーヤー：|플레이어:␠
Виджет панели: |Taskleisten-Widget: |Widget de la barra de tareas: |Widget de la barre des tâches : |Widżet paska zadań: |Widget da barra de tarefas: |Görev çubuğu widget'ı: |任务栏小组件：|タスクバーウィジェット：|작업 표시줄 위젯:␠
Источник: |Quelle: |Fuente: |Source : |Źródło: |Fonte: |Kaynak: |来源：|ソース：|소스:␠
Активно: |Aktiv: |Activo: |Actif : |Aktywne: |Ativo: |Etkin: |活动：|有効：|활성:␠
Не зарегистрированы: |Nicht registriert: |Sin registrar: |Non enregistrés : |Niezarejestrowane: |Não registrados: |Kayıtlı değil: |未注册：|未登録：|미등록:␠
"""
PREFIXES={}
for row in _ROWS.strip('\n').splitlines():
    key,*values=row.replace('␠',' ').split('|')
    if len(values)!=len(LANGS):raise ValueError('invalid prefix translation row')
    # Use the original ASCII opening parenthesis so a dynamic suffix with
    # its original closing parenthesis remains balanced in every locale.
    PREFIXES[key]={lang:value.replace('（','(') if key.endswith('(') else value for lang,value in zip(LANGS,values)}
