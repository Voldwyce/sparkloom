-- Exporta cada etiqueta de un .aseprite a out/<etiqueta>/<n>.png (para volver a Sparkloom).
-- aseprite -b --script-param file=<archivo.aseprite> --script-param out=<carpeta> --script unpack_tags.lua
local fs = app.fs
local file = app.params["file"]
local out = app.params["out"]
local spr = app.open(file)
if not spr then error("No puedo abrir " .. tostring(file)) end
local tags = {}
for _, t in ipairs(spr.tags) do table.insert(tags, { name = t.name, a = t.fromFrame.frameNumber, b = t.toFrame.frameNumber }) end
if #tags == 0 then table.insert(tags, { name = "default", a = 1, b = #spr.frames }) end
local n = 0
for _, t in ipairs(tags) do
  local tdir = fs.joinPath(out, t.name)
  fs.makeAllDirectories(tdir)
  for i = t.a, t.b do
    local img = Image(spr.width, spr.height, ColorMode.RGB)
    img:drawSprite(spr, i)
    img:saveAs(fs.joinPath(tdir, string.format("%03d.png", i - t.a)))
    n = n + 1
  end
end
print("SPARKLOOM_RESULT {\"frames\": " .. n .. ", \"tags\": " .. #tags .. "}")
