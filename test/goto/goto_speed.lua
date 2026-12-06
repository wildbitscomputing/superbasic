local MAX_TICKS = 1800

return function(output)
    local screen = output.text()
    local ticks = screen:match("execution time %(ticks%): +(%d+)")
    if ticks then
        local ticks_count = tonumber(ticks)
        if ticks_count < MAX_TICKS then
            return "pass", ticks .. " ticks"
        end

        return "fail", ticks .. " ticks, expected under " .. MAX_TICKS .. " ticks"
    end
    if screen:match(" at line %d+") then
        return "fail", screen
    end
end
