"""Defensive normalization & non-destructive schema migration."""
import math
from hotkey_support import normalize_bindings
from taskbar_backends import (
    APPBAR_EDGES, DEFAULT_TASKBAR_BACKEND, TASKBAR_BACKENDS, TASKBAR_WIDTH_MODES,
)
from ui_locale import language_code

CONFIG_SCHEMA_VERSION = 2


def valid_number(v):
    try: return isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v)
    except OverflowError: return False

def normalize_config(raw, defaults):
    from copy import deepcopy
    cfg=deepcopy({**defaults, **(raw if isinstance(raw,dict) else {})})
    def num(key,lo,hi,default,integer=True):
        v=cfg.get(key,default)
        if not valid_number(v):v=default
        v=max(lo,min(hi,v));cfg[key]=int(v) if integer else float(v)
    for key in ('w','wide_w','cube_w','strip_w'):num(key,38,8192,defaults.get(key,340 if key=='w' else 86))
    for key in ('h','wide_h','cube_h','strip_h'):num(key,30,8192,defaults.get(key,95 if key=='h' else 86))
    num('cube_size',38,8192,100)
    num('opacity',.05,1.,.95,False)
    for k,lo,hi,d in [('wheel_volume_step',1,10,5),('wheel_opacity_step',1,10,5),('wheel_seek_step',1,60,5),('volume_osd_step',1,10,2),('auto_ducking_percent',10,85,50),('border_opacity',0,100,80),('feishin_remote_port',1,65535,4333),('remote_bot_max_volume',10,100,80),('taskbar_widget_width',64,1600,420),('taskbar_widget_offset_x',0,2400,0),('vol_badge_ms',400,5000,1500),('volume_osd_ms',400,5000,1800),('tooltip_delay_ms',0,1500,180),('pill_collapse_ms',300,5000,1200)]:num(k,lo,hi,d)
    num('feedback_ms',400,8000,2500)
    num('snap_distance_px',0,40,16)
    num('idle_autohide_sec',0,600,0)
    num('mixer_opacity',.30,1.,.96,False)
    num('shortcuts_opacity',.30,1.,.96,False)
    cfg['shortcuts_opacity']=round(cfg['shortcuts_opacity'],2)
    num('shortcuts_scale',80,150,100)
    num('playback_speed',.25,3,1.,False)
    for k in ('border_width','border_width_nano','border_width_cube','border_width_strip','border_width_wide','border_width_card'):num(k,0,4,defaults.get(k,1.),False)
    for k in ('border_radius_fixed','border_radius_large','border_radius_medium','border_radius_small'):num(k,0,32,defaults.get(k,4))
    for k,d in defaults.items():
        if isinstance(d,bool) and not isinstance(cfg.get(k),bool):cfg[k]=d
        if isinstance(d,str) and not isinstance(cfg.get(k),str):cfg[k]=d
    for k in ('x','y'):
        v=cfg.get(k);cfg[k]=int(v) if valid_number(v) and abs(v)<100000 else None
    for k,valid,d in [('window_layer_mode',('top','normal','desktop',None),None),('fullscreen_behavior',('keep','hide','follow_taskbar','click_through'),'keep'),('border_color_mode',('adaptive','fixed','none'),'adaptive'),('border_width_mode',('auto','fixed'),'auto'),('border_radius_mode',('auto','fixed'),'auto'),('double_click_mode',('off','larger','smaller','fixed','toggle'),'off'),('double_click_action',('play_pause','mute','next','prev','source','off'),'play_pause'),('media_source',('auto','feishin','smtc'),'auto'),('taskbar_widget_side',('off','left','right'),'off'),('taskbar_widget_backend',TASKBAR_BACKENDS,DEFAULT_TASKBAR_BACKEND),('taskbar_widget_width_mode',TASKBAR_WIDTH_MODES,'fill'),('taskbar_appbar_edge',APPBAR_EDGES,'bottom'),('mixer_preset',('flyout','console','gamebar','strip','compact'),'flyout'),('volume_osd_mode',('osd','mixer'),'osd'),('middle_click_action',('source','next','play_pause','mute','off'),'source'),('left_click_action',('off','prev','next','play_pause'),'off'),('right_click_action',('menu','next'),'menu'),('edge_dock_trigger',('hover','click','both'),'hover'),('edge_dock_saved_side',('','left','right','top'),''),('cover_click_action',('focus','preview','toggle_cover','off'),'focus')]:
        if cfg.get(k) not in valid:cfg[k]=d
    if isinstance(raw,dict) and 'middle_click_action' not in raw and raw.get('middle_click_source') is False:
        cfg['middle_click_action']='off'
    mp=cfg.get('mixer_detached_pos')
    if mp is not None and (not isinstance(mp,(list,tuple)) or len(mp)!=2 or any(not valid_number(i) or abs(i)>=100000 for i in mp)):
        cfg['mixer_detached_pos']=None
    elif isinstance(mp,(list,tuple)):
        cfg['mixer_detached_pos']=[int(mp[0]),int(mp[1])]
    sp=cfg.get('shortcuts_pos')
    if sp is not None and (not isinstance(sp,(list,tuple)) or len(sp)!=2 or any(not valid_number(i) or abs(i)>=100000 for i in sp)):
        cfg['shortcuts_pos']=None
    elif isinstance(sp,(list,tuple)):
        cfg['shortcuts_pos']=[int(sp[0]),int(sp[1])]
    ss=cfg.get('shortcuts_size')
    if ss is not None and (not isinstance(ss,(list,tuple)) or len(ss)!=2 or not all(valid_number(n) for n in ss)):
        cfg['shortcuts_size']=None
    elif isinstance(ss,(list,tuple)):
        cfg['shortcuts_size']=[max(320,min(960,int(round(ss[0])))),max(220,min(900,int(round(ss[1]))))]
    for key in ('double_click_preset','double_click_alternate'):
        v=cfg.get(key)
        if not isinstance(v,(list,tuple)) or len(v)!=2 or any(type(i) is not int or i<30 or i>8192 for i in v):cfg[key]=list(defaults.get(key,[340,95]))
    # Preserve forward-compatible unknown keys; validate known collection types.
    for k,d in defaults.items():
        if isinstance(d,list) and not isinstance(cfg.get(k),list):cfg[k]=list(d)
        elif isinstance(d,dict) and not isinstance(cfg.get(k),dict):cfg[k]=dict(d)
    for k in ('mixer_pinned_apps','mixer_hidden_apps','mixer_hidden_devices','smtc_ignored_apps'):
        if isinstance(cfg.get(k),list):
            cfg[k]=[x.strip() for x in cfg[k] if isinstance(x,str) and x.strip()]
    import re as _re
    if isinstance(cfg.get('user_plugins_active'),list):
        cfg['user_plugins_active']=[x for x in cfg['user_plugins_active'] if isinstance(x,str) and _re.fullmatch(r'^[a-z0-9][a-z0-9_-]{1,47}$',x)]
    up_cfg={}
    if isinstance(cfg.get('user_plugins_config'),dict):
        for pk,pv in cfg['user_plugins_config'].items():
            if isinstance(pk,str) and _re.fullmatch(r'^[a-z0-9][a-z0-9_-]{1,47}$',pk) and isinstance(pv,dict):
                up_cfg[pk]=dict(pv)
    cfg['user_plugins_config']=up_cfg
    if not isinstance(cfg.get('active_plugin_source'),str) or (cfg['active_plugin_source'] and not _re.fullmatch(r'^[a-z0-9][a-z0-9_-]{1,47}$',cfg['active_plugin_source'])):
        cfg['active_plugin_source']=''
    ms_clean={}
    if isinstance(cfg.get('mixer_sizes'),dict):
        for pk,pv in cfg['mixer_sizes'].items():
            if pk in ('flyout','console','gamebar','strip','compact') and isinstance(pv,(list,tuple)) and len(pv)==2 and all(valid_number(n) for n in pv):
                ms_clean[pk]=[max(220,min(1600,int(round(pv[0])))),max(70,min(1200,int(round(pv[1]))))]
    cfg['mixer_sizes']=ms_clean
    if not isinstance(cfg.get('network_devices'),list):cfg['network_devices']=[]
    cfg['network_devices']=[v for v in cfg['network_devices'] if isinstance(v,dict)]
    if 'language' in cfg:cfg['language']=language_code(cfg['language'])
    if "global_hotkey_bindings" in cfg:cfg["global_hotkey_bindings"]=normalize_bindings(cfg["global_hotkey_bindings"])
    try:
        from hud_polish import sanitize_audio_profiles
        cfg['mixer_audio_profiles']=sanitize_audio_profiles(cfg.get('mixer_audio_profiles'))
    except Exception:
        cfg['mixer_audio_profiles']={}
    try:
        from hud_context_menu import sanitize_context_menu_config
        sanitize_context_menu_config(cfg)
    except Exception:
        cfg['context_menu_preset']='compact'
        cfg['context_menu_items']={}
        cfg['context_menu_order']=[]
        cfg['context_menu_smart_active']=True
    return cfg


def migrate_config(raw, defaults):
    """Merge new defaults into an existing config without resetting user choices."""
    raw_dict = raw if isinstance(raw, dict) else {}
    missing_defaults = any(k not in raw_dict for k in defaults)
    version_changed = raw_dict.get('config_version') != CONFIG_SCHEMA_VERSION
    merged = {**defaults, **raw_dict}
    if isinstance(defaults.get('global_hotkey_bindings'), dict) and isinstance(raw_dict.get('global_hotkey_bindings'), dict):
        merged['global_hotkey_bindings'] = {**defaults['global_hotkey_bindings'], **raw_dict['global_hotkey_bindings']}
    cfg = normalize_config(merged, defaults)
    cfg['config_version'] = CONFIG_SCHEMA_VERSION
    return cfg, bool((not isinstance(raw, dict)) or missing_defaults or version_changed or cfg != raw_dict)


def restore_size(cfg):
    # The last actual geometry is authoritative. Mode-specific sizes are only quick presets.
    return int(cfg['w']),int(cfg['h'])
