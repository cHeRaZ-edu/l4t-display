-- Corre en la Switch, dentro de mpv.
local function decir(linea)
    io.stdout:write(linea, "\n")
    io.stdout:flush()
end

local avisado = false
mp.register_event("playback-restart", function()
    if not avisado then
        avisado = true
        decir("IMAGEN")
    end
end)

-- Colchón corto de cuadros: suficiente para tapar los brincos del WiFi, sin dejar
-- que el retraso crezca. Con audio se corrige menos seguido, para que no se note.
local actual, corriendo = 1, true
mp.add_periodic_timer(0.05, function()
    local colchon = mp.get_property_number("demuxer-cache-duration")
    if not colchon then return end
    local v = actual
    if mp.get_property("audio-codec") then
        if colchon < 0.1 then v, corriendo = 1, false
        elseif corriendo or colchon > 0.6 then v, corriendo = 3, true -- arranque o tirón largo
        elseif colchon > 0.3 then v = 1.1
        elseif colchon > 0.18 then v = 1.03 end
        if corriendo ~= mp.get_property_native("mute") then mp.set_property_native("mute", corriendo) end
    elseif colchon > 1 then v = 2
    elseif colchon > 0.25 then v = 1.25
    elseif colchon > 0.09 then v = 1.05
    elseif colchon < 0.02 then v = 0.95
    elseif colchon > 0.035 and colchon < 0.07 then v = 1 end
    if v ~= actual then
        actual = v
        mp.set_property_number("speed", v)
    end
end)

-- Touch: X11 lo entrega como mouse. Se manda de 0 a 65535 respecto a la imagen.
local tocando, ultimo = false, ""
local function punto()
    local m, o = mp.get_property_native("mouse-pos"), mp.get_property_native("osd-dimensions")
    if not m or not o then return end
    local ancho, alto = o.w - o.ml - o.mr, o.h - o.mt - o.mb
    if ancho <= 0 or alto <= 0 then return end
    local function escala(n) return math.floor(math.max(0, math.min(1, n)) * 65535) end
    return escala((m.x - o.ml) / ancho) .. " " .. escala((m.y - o.mt) / alto)
end
mp.add_forced_key_binding("MBTN_LEFT", "toque", function(e)
    if e.event == "down" then
        ultimo = punto()
        if ultimo then
            tocando = true
            decir("T D " .. ultimo)
        end
    elseif e.event == "up" and tocando then
        tocando = false
        decir("T U")
    end
end, {complex = true})
mp.observe_property("mouse-pos", "native", function()
    if not tocando then return end
    local p = punto()
    if p and p ~= ultimo then
        ultimo = p
        decir("T M " .. p)
    end
end)
