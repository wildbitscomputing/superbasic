---MAME interface definitions, see https://luals.github.io/wiki/definition-files/
---@meta

---MAME machine manager, see https://docs.mamedev.org/luascript/ref-core.html#mame-machine-manager
---@class MameMachineManager
---@field machine MameRunningMachine # Running machine
manager = {}

---@class MameRunningMachine
---@field natkeyboard MameNaturalKeyboard # Natural keyboard manager
---@field devices table<string, MameDevice?> # Emulated devices indexed by tag
local MameRunningMachine = {}

---Schedules machine exit
function MameRunningMachine:exit() end

---@class MameNaturalKeyboard
local MameNaturalKeyboard = {}

---Posts literal UTF-8 text to the emulated keyboard
---@param text string
function MameNaturalKeyboard:post(text) end

---@class MameDevice
---@field spaces table<string, MameAddressSpace?> # Address spaces indexed by name

---@class MameAddressSpace
local MameAddressSpace = {}

---Reads an inclusive range of addresses as a binary string
---@param first integer # First address to read
---@param last integer # Last address in the range
---@param width integer # Read width in bits (8, 16, 32 or 64)
---@param step? integer # Address increment between reads; defaults to 1
---@return string # Raw bytes read from the address range
function MameAddressSpace:read_range(first, last, width, step) end

---Emulator namespace
emu = {}

---Returns emulated time in seconds
---@return number
function emu.time() end

---Registers a callback that runs after each frame is drawn
---@param callback fun()
function emu.register_frame_done(callback) end
