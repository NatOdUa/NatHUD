-- NatHUD companion script for standalone MPV / mpv.net on Windows.
-- Automatically binds input-ipc-server to \\.\pipe\mpvsocket if not already configured.
local mp = require 'mp'

local current = mp.get_property('input-ipc-server', '')
if current == nil or current == '' then
    local platform = mp.get_property('platform', '')
    local target = (platform == 'windows') and '\\\\.\\pipe\\mpvsocket' or '/tmp/mpvsocket'
    mp.set_property('input-ipc-server', target)
end
