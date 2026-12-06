-- BASIC file under test, optional; if no BASIC file was passed, the driver
-- starts at the prompt
local test_file = os.getenv("BASIC_TEST")

local DEFAULT_POLL_INTERVAL <const> = 60
local DEFAULT_TIMEOUT <const> = 120

--- loads Lua test driver, which can return either a function or a table with a
--- `test` callback and optional `poll_interval` and `timeout` parameters
local function load_driver()
    local driver_path = assert(os.getenv("LUA_TEST_DRIVER"), "`LUA_TEST_DRIVER` is required")
    local driver = assert(loadfile(driver_path))()
    if type(driver) == "function" then
        driver = { test = driver }
    end

    assert(type(driver) == "table" and type(driver.test) == "function",
        "`LUA_DRIVER` must return a function or a table with `test()`")

    local poll_interval = driver.poll_interval or DEFAULT_POLL_INTERVAL
    assert(math.type(poll_interval) == "integer" and poll_interval > 0,
        "`poll_interval` must be a positive integer")

    return driver
end

-- Lua test driver
local driver = load_driver()

-- test timeout in emulated seconds
local timeout = driver.timeout or tonumber(os.getenv("TEST_TIMEOUT")) or DEFAULT_TIMEOUT
assert(timeout > 0, "Test timeout must be a positive number of emulated seconds")

-- running MAME machine
local machine = manager.machine
local keyboard = machine.natkeyboard

-- input table, passed to the test driver
local input = {
    text = function(text) keyboard:post(text) end,
}

-- TinyVicky graphics subsystem
local vicky = machine.devices[":tiny_vicky"]
assert(vicky, "Can't access tiny_vicky, verify that you're running latest MAME build")
local display_text = vicky.spaces["text"]
assert(display_text, "Can't access tiny_vicky's text space")


local function read_screen_text()
    local screen_bytes = 80 * 60
    local bytes = display_text:read_range(0, screen_bytes - 1, 8)
    return (bytes:gsub("[^ -~]", " "))
end

local TEST_PASS <const> = "pass"
local TEST_FAIL <const> = "fail"

local function finish(status, detail)
    assert(status == TEST_PASS or status == TEST_FAIL, string.format("Unexpected test result '%s'", status))
    print("RESULT: " .. status)
    if detail ~= nil then print("DETAIL: " .. tostring(detail)) end
    machine:exit()
end

--- test runner state machine actions; each action returns the next state or nil
--- if the state wasn't advanced

local function wait_for_banner()
    -- check for the build date (the last field SuperBASIC prints during the startup)
    local screen = read_screen_text()
    if screen:match("SuperBASIC +%d+%.%d+ +%d%d/%d%d/%d%d") then
        if test_file and test_file ~= "" then
            keyboard:post('load "' .. test_file .. '"\n')
            return "load"
        else
            return "run"
        end
    end
end

local function wait_for_load()
    local screen = read_screen_text()
    if screen:find("Complete.", 1, true) then
        keyboard:post("run\n")
        return "run"
    elseif screen:match(" at line %d+") or screen:match("File not found") then
        return finish(TEST_FAIL, screen)
    end
end

local function check_result()
    local status, detail = driver.test({ text = read_screen_text }, input)
    if status ~= nil then return finish(status, detail) end
end

-- state to action mapping
local transitions = {
    boot = wait_for_banner,
    load = wait_for_load,
    run = check_result,
}

-- initial state
local state = "boot"

local SETUP_INTERVAL <const> = 60
local timeout_time = emu.time() + timeout
local frame_count = 0

-- run loop
local function frame_rendered()
    frame_count = frame_count + 1

    local timed_out = emu.time() >= timeout_time
    if timed_out then
        finish("fail", "Timed out during " .. state .. "\n" .. (read_screen_text()))
        return
    end

    -- call `driver.test` on every `interval` frame, setup actions at `SETUP_INTERVAL`
    local interval = state == "run" and driver.poll_interval or SETUP_INTERVAL

    if frame_count % interval == 0 then
        local transition = assert(transitions[state], "Unknown state: " .. tostring(state))
        state = transition() or state
    end
end

emu.register_frame_done(frame_rendered)
