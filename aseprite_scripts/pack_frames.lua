-- Crea un .aseprite a partir de frames_dir/<animacion>/<n>.png, con una etiqueta por animación.
-- aseprite -b --script-param dir=<frames> --script-param out=<archivo.aseprite> --script pack_frames.lua
local fs = app.fs
local dir = app.params["dir"]
local out = app.params["out"]
if not dir or not out then error("Faltan parámetros dir/out") end

local anims = {}
for _, name in ipairs(fs.listFiles(dir)) do
  if fs.isDirectory(fs.joinPath(dir, name)) then table.insert(anims, name) end
end
table.sort(anims)

local items, w, h = {}, 1, 1
for _, a in ipairs(anims) do
  local adir = fs.joinPath(dir, a)
  local files = {}
  for _, f in ipairs(fs.listFiles(adir)) do
    if f:lower():match("%.png$") then table.insert(files, f) end
  end
  table.sort(files)
  for _, f in ipairs(files) do
    local img = Image{ fromFile = fs.joinPath(adir, f) }
    w = math.max(w, img.width)
    h = math.max(h, img.height)
    table.insert(items, { anim = a, img = img })
  end
end
if #items == 0 then error("No hay frames PNG en " .. dir) end

local spr = Sprite(w, h, ColorMode.RGB)
local layer = spr.layers[1]
layer.name = "sparkloom"
local ranges = {}
for i, it in ipairs(items) do
  local frame = (i == 1) and spr.frames[1] or spr:newEmptyFrame()
  spr:newCel(layer, frame, it.img, Point((w - it.img.width) // 2, h - it.img.height))
  local r = ranges[it.anim]
  if r then r.to = i else ranges[it.anim] = { from = i, to = i } end
end
for _, a in ipairs(anims) do
  local r = ranges[a]
  if r then
    local t = spr:newTag(r.from, r.to)
    t.name = a
  end
end
spr:saveAs(out)
print("SPARKLOOM_RESULT {\"frames\": " .. #items .. ", \"tags\": " .. #anims .. "}")
