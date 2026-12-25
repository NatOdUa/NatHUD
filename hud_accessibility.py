"""Semantic accessibility labels and keyboard-slider contract (Qt independent)."""

CONTROL_LABELS = {
    'prev_btn': 'Предыдущее медиа', 'next_btn': 'Следующее медиа',
    'play_btn': 'Воспроизведение / Пауза', 'seek_slider': 'Перемотка',
    'vol_slider': 'Громкость', 'mute_btn': 'Отключить / включить звук',
    'star_btn': 'Лайк в Navidrome', 'repeat_btn': 'Повтор', 'lyrics_btn': 'Текст песни',
    'speed_btn': 'Скорость', 'pin_btn': 'Закрепить поверх всех окон',
    'cls_btn': 'Закрыть (в трей)', 'cast_btn': 'Управление сетевыми устройствами…',
    'src_badge': 'Источники', 'src_badge_btn': 'Источники',
    'min_btn': 'Минимизировать в трей', 'cube_btn': 'Переключить раскладку',
    'exp_btn': 'Развернуть в обычный плеер',
    'cover_lbl': 'Обложка альбома', 'icon_lbl': 'Обложка альбома',
}

def control_names():
    return {prefix+key:label for prefix in ('','wide_','cube_','card_','strip_')
            for key,label in CONTROL_LABELS.items()}

def keyboard_slider_target(key, value, minimum, maximum, single, page, inverted=False):
    """One intentional non-repeating absolute write; clamped before dispatch."""
    if key=='home':return maximum if inverted else minimum
    if key=='end':return minimum if inverted else maximum
    step={'left':-single,'down':-single,'right':single,'up':single,
          'pageup':page,'pagedown':-page}.get(key)
    if step is None:return None
    return min(maximum,max(minimum,value + (-step if inverted else step)))
