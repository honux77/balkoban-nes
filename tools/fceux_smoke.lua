-- tools/fceux_smoke.lua - FCEUX cross-check: title, prologue, level select, a level -> screenshots, quit
-- run: SHOTDIR=$PWD/build/shots fceux --loadlua tools/fceux_smoke.lua build/balkoban.nes
local dir = os.getenv("SHOTDIR") or "build/shots"
local function frames(n, pad)
  for i = 1, n do
    if pad then joypad.set(1, pad) end
    emu.frameadvance()
  end
end
local function press(btn)
  local p = {}; p[btn] = true
  frames(2, p); frames(8)
end
local function shot(name)
  gui.savescreenshotas(dir .. "/" .. name .. ".png")
  emu.frameadvance()
end
frames(60)
shot("fceux_title")
press("start"); frames(150)
shot("fceux_story")          -- prologue: picture (IRQ split) + text box
press("B"); frames(60)       -- skip it
press("right"); press("down"); frames(5)
shot("fceux_select")
press("A"); frames(30)
shot("fceux_play")
emu.exit()
