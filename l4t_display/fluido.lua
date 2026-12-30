-- Corre en la Switch, dentro de mpv. Mantiene un colchón corto de cuadros:
-- suficiente para tapar los brincos del WiFi, sin dejar que el retraso crezca.
local avisado = false
mp.register_event("playback-restart", function()
    if not avisado then
        avisado = true
        io.stdout:write("IMAGEN\n")
        io.stdout:flush()
    end
end)

local actual = 1
mp.add_periodic_timer(0.05, function()
    local colchon = mp.get_property_number("demuxer-cache-duration")
    if not colchon then return end
    local v = actual
    if colchon > 1 then v = 2
    elseif colchon > 0.25 then v = 1.25
    elseif colchon > 0.09 then v = 1.05
    elseif colchon < 0.02 then v = 0.95
    elseif colchon > 0.035 and colchon < 0.07 then v = 1 end
    if v ~= actual then
        actual = v
        mp.set_property_number("speed", v)
    end
end)
