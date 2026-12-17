-- Auto HDR for mpv, driven by the Display panel (~/.config/hypr/display.lua).
-- In HDR mode mpv outputs real HDR (PQ, BT.2020) and tells the compositor so;
-- With Auto HDR on, SDR videos are inverse-tone-mapped by libplacebo.
-- In sRGB / Vivid mode nothing changes.
local PEAK = 615   -- nits; measured panel peak (643 small area / 615 near-full white)

local function read_state()
    local f = io.open(os.getenv("HOME") .. "/.config/hypr/display.lua", "r")
    if not f then return nil end
    local s = f:read("*a"); f:close()
    return { mode = s:match('mode%s*=%s*"(%w+)"'), auto = s:match("auto%s*=%s*(%a+)") == "true" }
end

local st = read_state()
if st and st.mode == "hdr" then
    mp.set_property("options/vo", "gpu-next")
    mp.set_property("options/target-colorspace-hint", "yes")
    mp.set_property("options/target-trc", "pq")
    mp.set_property("options/target-prim", "bt.2020")
    mp.set_property("options/target-peak", tostring(PEAK))
    -- Auto HDR on: SDR videos are inverse-tone-mapped by libplacebo (the desktop
    -- doesn't boost highlights, Windows-style), HDR videos play as HDR.
    if st.auto then
        mp.set_property("options/inverse-tone-mapping", "yes")
    end
    mp.msg.info("Auto HDR: HDR output" .. (st.auto and " + SDR->HDR inverse tone mapping" or ""))
end
