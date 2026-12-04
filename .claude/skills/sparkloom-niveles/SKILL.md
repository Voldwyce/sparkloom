---
name: sparkloom-niveles
description: Genera niveles y mapas jugables (mazmorras, cuevas, islas, niveles de plataformas) comprobando que se pueden completar, con entidades colocadas, autotile resuelto, mapa de Tiled y cargadores para Godot y web. Úsala cuando el usuario pida niveles, mapas, salas, mazmorras o un mundo.
---

# Sparkloom Niveles

`sparkloom level <tipo> --width 48 --height 32 --seed N --enemies 6 --items 6 --tileset <tileset.png> --godot`

| Tipo | Para |
|---|---|
| `mazmorra` | roguelikes, RPG cenitales: salas unidas por pasillos |
| `cueva` | exploración orgánica |
| `islas` | mundos, mapas de región, zonas al aire libre |
| `plataformas` | juegos laterales: huecos y alturas que se pueden saltar |

- Cada nivel se comprueba: hay camino del `inicio` a la `salida` (en plataformas, con saltos de 3 de alto y 4 de largo). Si no, prueba otras semillas solo.
- Con `--tileset` (uno de `sparkloom tileset`) sale el mapa de **Tiled** (`.tmj`, con el autotile ya resuelto y las entidades como objetos), que leen Phaser, PixiJS, Bevy, LÖVE, Defold y Unity (SuperTiled2Unity), y una vista previa con las piezas de verdad.
- Godot: el JSON del nivel + `SparkloomLevel` (`_sparkloom/sparkloom_level.gd`): asigna el JSON, el TileSet de Sparkloom y las escenas de cada entidad (`inicio`, `salida`, `enemigo`, `objeto`) y pinta con el autotile del motor.
- Abre siempre `<nivel>_preview.png` con Read antes de darlo por bueno: tamaño de salas, recorrido, enemigos demasiado cerca del inicio.
- Varios niveles con dificultad creciente: misma semilla base + 1, 2, 3... y más `--enemies` en cada uno.
- Después, en el juego, compruébalo jugando (`sparkloom-jugar`).
