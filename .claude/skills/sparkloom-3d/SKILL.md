---
name: sparkloom-3d
description: Crea modelos 3D listos para el motor del juego (Godot, web, Unity, Unreal...) en local (objetos, armas, vehículos, edificios, personajes y criaturas), con limpieza, retopología, bake, colisiones, piezas móviles, rig y animaciones automáticos. Úsala cuando el usuario pida cualquier asset 3D para un juego, en cualquier motor.
---

# Sparkloom 3D: de una descripción a un asset listo en Godot

Todo en local con el comando `sparkloom` (si no está en el PATH: `python -m sparkloom` desde la carpeta de Sparkloom). Cada comando devuelve JSON con rutas: léelo, no adivines rutas. Objetivo: que el usuario solo apruebe.

## 0. Antes de empezar

- Primera vez en la sesión: `sparkloom doctor`. Si algo sale "NO", usa `sparkloom-setup`.
- **Perfil del juego**: pásalo siempre (`--profile <juego>`; o uno nuevo en `profiles/`, o `sparkloom link <carpeta>`; dentro de un proyecto enlazado se elige solo). Fija el estilo, los presets por tipo, la paleta y el proyecto de Godot, y así todos los assets del juego salen coherentes.
- Decide el **tipo** (`--kind`) y la **altura real en metros** (`--height`). Si no puedes deducirlos, pregunta con AskUserQuestion como indica la skill `sparkloom` (una sola vez, con opciones).

| kind | Ejemplos | Qué hace distinto |
|---|---|---|
| `prop` | silla, barril, mesa | colisión convexa |
| `item` | llave, linterna, pila | pocos polígonos, colisión convexa |
| `weapon` | hacha, pistola, espada | **origen en la empuñadura** (para ponerla en la mano) |
| `vehicle` | coche, carro, moto | **piezas separadas con su pivote** (ruedas, puertas) + colisión por pieza |
| `building` | caseta, casa, torre | colisión exacta (trimesh), más polígonos |
| `character` | persona, humanoide | quads limpios, **rig Mixamo + animaciones** |
| `creature` | perro, monstruo | quads limpios, rig UniRig (sin animaciones de Mixamo) |

Alturas orientativas: silla 0.9, puerta 2.1, persona 1.75, coche 1.5, furgoneta 2.2, caseta 3.

## 1. Todo de una vez (lo normal)

```
sparkloom --profile mi-juego make3d "rusty fire axe with red handle" --kind weapon --auto --godot
sparkloom --profile mi-juego make3d "middle-aged man in a dirty raincoat" --kind character --height 1.75 --auto --views --rig --godot
```
- `--auto` elige solo el mejor concepto por puntuación (objeto entero, centrado, fondo limpio). Aun así abre `concept/_contact.png` y comprueba que el elegido es fiel a lo pedido; si no, repite con `--pick N`.
- `--variants 2` (por defecto en lotes) genera dos mallas y se queda la que más se parece al concepto (silueta + color; mira `chosen.similarity`).
- `--ref foto.png` parte de una imagen de referencia además del texto.
- `--views` genera vistas lateral y trasera desde el concepto. Mejora la espalda de personajes y criaturas. Revisa `concept/views/_contact.png`: si la vista inventa cosas, repite sin `--views`.
- Vehículos: pasa `--part-names carroceria rueda_1 ...` en orden de tamaño (de mayor a menor) para que las piezas tengan nombre.
- Descripciones **en inglés**, concretas y visuales. Nada de escenas.

## 2. Revisión obligatoria

Abre `preview/_contact.png` con Read (frente, 3/4, lado, espalda y alambre) y comprueba:

| Mirar | Mal | Arreglo |
|---|---|---|
| Forma | huecos, "derretido", trozos que faltan | `--variants 2` u otro concepto (`--pick`) |
| Textura | manchas, estiramientos | zona concreta: `fix-texture` (abajo); general: `process ... --tex` mayor u otra variante |
| Alambre | demasiado denso | bajar `--tris` |
| `result.dims_m` | no cuadra con la altura | revisar `--height` |
| `parts` (vehículos) | ruedas unidas a la carrocería | el modelo no las separó: probar otra variante o `process --parts` con otra semilla |
| `grip_point` (armas) | en la hoja/cabeza | `process ... --origin center` y avisa al usuario |

Además, los números: `sparkloom qa <modelo o carpeta> [--perfil game|render]` (qa_check de la skill
`blender-asset-qa`, MIT). Detecta lo que una imagen no enseña: caras que se pisan (z-fighting), piezas flotando,
normales invertidas, geometría abierta o degenerada, escala sin aplicar, UV, pesos del rig y materiales. Con
`errores`, arréglalos (esa skill explica cómo) antes de dar el modelo por bueno; los `avisos`, valóralos.

Máximo 3 iteraciones; después enseña al usuario el `_contact.png` y un resumen corto, y ofrece con AskUserQuestion: "Me vale" / "Otra variante" / "Cambiar algo".

## 3. Ajustar un concepto sin empezar de cero

`sparkloom refine out/<n>/concept/concept_02.png "same character but with a hood and a longer coat"`
Genera 3 versiones editadas; mira `concept/_refine.png` y sigue con `make3d --pick N`. Traduce tú lo que diga el usuario ("más siniestro", "más viejo") a una instrucción concreta en inglés.

## 4. Kits modulares para niveles

`sparkloom --profile <juego> kit "abandoned wooden house, peeling wallpaper" --grid 2 --height 3 --godot`
- Piezas por defecto: suelo, pared, pared_puerta, pared_ventana, pilar (`--pieces` añade escalera, techo).
- Cada pieza sale a **medida exacta de rejilla** y con los bordes ajustados para que encajen sin rendijas. Revisa `_kit_<n>.png` y que `dims_m` coincida.
- En Godot: abre `kits/<n>/sparkloom_meshlibrary.gd` y *File > Run* → MeshLibrary para GridMap. Díselo al usuario.

## 5. Materiales para escenarios

`sparkloom --profile <juego> material "dirty cracked bathroom tiles" --godot`
Saca albedo, normal y rugosidad repetibles + `StandardMaterial3D` (triplanar). Revisa `<n>_preview.png` (2x2): sin costuras visibles. Con perfil PSX sale pequeño y con filtrado nearest.

**Relieve falso (parallax)**: en suelos y muros que se ven de cerca (ladrillo, adoquín, tablas, piedra), añade
`--relieve` a `material` o a `biblioteca usar <id> --godot` (texturas de Poly Haven / ambientCG con mapa de altura):
el material de Godot simula el fondo de las juntas sin polígonos. Tres cosas: usa las UV de la malla (Godot no lo
admite con triplanar, así que la malla necesita UV a escala), de canto el borde sigue recto, y cuesta por píxel
(solo en superficies grandes y cercanas). En perfiles PSX se ignora. `--relieve 5` o más = más hondo (3 por defecto: con 5 los cantos se emborronan de cerca; prueba A13, 2026-12-10).

## Retocar una zona de la textura

Mira las vistas (`preview/<n>_front.png`, `_34`, `_side`, `_back`) y, si ves una mancha, costura o zona estirada, marca tú la caja en coordenadas 0-1 de esa imagen (izquierda, arriba, derecha, abajo):
```
sparkloom fix-texture out/<n>/<n>.glb --view 34 --box 0.40 0.30 0.62 0.48 --hint "rusty red metal"
```
Con `inpaint_api.json` usa IA; sin él, rellena desde el borde (vale para zonas pequeñas). Guarda una copia `<n>.orig.glb` y vuelve a renderizar las vistas: compruébalo con Read. Si el usuario marca la zona en un comentario de `review` ("mancha en la puerta"), tradúcelo tú a vista + caja.

## 6. Pasos sueltos (cuando haga falta)

```
sparkloom concept "desc" --kind prop --n 4
sparkloom views out/<n>/concept/concept_02.png --kind character
sparkloom model3d out/<n>/concept/concept_02.png --n 2 [--side ... --back ...]
sparkloom process out/<n>/raw/raw_00.glb --kind vehicle --height 1.5 --part-names carroceria rueda_1 rueda_2 rueda_3 rueda_4
sparkloom rig out/<n>/<n>.glb --kind creature
sparkloom animate out/<n>/rig/<n>_rig_00.fbx
sparkloom character out/<n>/raw/raw_00.glb --height 1.75
sparkloom godot out/<n>/<n>.glb
```

## 7. Personajes y criaturas

- `character`: Make-It-Animatable (esqueleto Mixamo) + biblioteca Mixamo del usuario → `<n>_animated.glb`. Revisa en el JSON de `animate` que `huesos_sin_pareja` esté vacío y `escala_cadera` esté entre 0,5 y 2.
- `creature`: UniRig. No hay animaciones automáticas: avisa al usuario de que hay que animarla aparte (o usar la ruta de sprites si es 2D).
- Topología: `character` y `creature` usan `--retopo auto` = **QRemeshify** (quads, gratis) si está instalado (`sparkloom herramienta qremeshify`); si no, QuadriFlow. El JSON de `process` dice cuál se usó en `retopo` y cuántas pasadas hizo en `qremeshify.intentos`. Si los quads salen retorcidos (formas en espiral), prueba `--retopo quadriflow` y compara las vistas previas.
- Solo si el usuario tiene Quad Remesher y lo anterior no basta, usa Blender abierto vía MCP `blender`:
```python
exec(open(r"<repo>/blender_scripts/qr_live.py", encoding="utf-8").read())
sparkloom_qr_set_dir(r"<repo>/blender_scripts")
sparkloom_qr_prepare(r"<repo>/out/<n>/raw/raw_00.glb", "<n>", height=1.75)
sparkloom_qr_remesh("<n>", tris=8000, symmetry_x=True)
# sparkloom_qr_status("<n>") cada ~10 s hasta "listo"
sparkloom_qr_finish("<n>", r"<repo>/out/<n>/<n>.glb", tex=2048)
```

## 8. En el motor

Otros motores (según `[project] engine` del perfil): `--godot`/`--instalar` o `sparkloom install <glb>` convierte con Blender: FBX con ejes de Unity o con colisiones `UCX_` para Unreal; GLB sin las mallas de colisión (van en `<n>_collision.glb`) para web, Bevy, raylib o Defold. Queda en `sparkloom_manifest.json`. Lo de abajo es Godot.

Godot: `--godot` (o `sparkloom install <glb>`) copia a `assets/sparkloom/models/<n>/` y crea `<n>.tscn`. Si el perfil tiene `[godot] psx = true`, cada malla lleva el **material PSX** (temblor de vértices, texturas afines, dithering). Para el look completo, recuerda al usuario el post-proceso `_psx/psx_post.gdshader` (ColorRect a pantalla completa). Para modelos animados, el script de importación `_psx/sparkloom_psx_import.gd`. Las colisiones las crea Godot al importar (nodos `-convcolonly` / `-colonly`). Godot genera los LOD solo.

Godot 3D: los esqueletos nuevos usan **Jolt** como motor de físicas (MIT, incluido en Godot 4.4+, más estable que
el de serie). En un proyecto que ya existe: Proyecto → Configuración → Physics → 3D → Physics Engine = Jolt Physics.
Mundos abiertos o exteriores grandes: **Terrain3D** (MIT), `sparkloom herramienta terrain3d [--proyecto <juego>]`;
pinta el terreno con los materiales de `sparkloom material` / Poly Haven / ambientCG. Menos de ~200 m o terreno
muy simple: basta una malla.

Más guías de Blender (MIT, de blender-skills): `blender-game-optimization` (LOD, presupuestos de triángulos y draw
calls) y `blender-asset-qa` (la revisión de arriba).

## 10. Gráficos de alto nivel ("AAA") en 3D

Para que un juego 3D se vea de verdad bien, no basta con buenos modelos: luz, cielo, post-procesado y rendimiento.

- **Juego web nuevo con buen aspecto**: `sparkloom new "Nombre" --engine three-aaa`. Trae `src/graficos.js`: three.js WebGPU (con respaldo WebGL2), oclusión ambiental GTAO, bloom, antialiasing temporal, grano y viñeta, sombras suaves y **calidad adaptativa** según los FPS. Looks: `g.setLook('cinematico' | 'terror' | 'estilizado' | 'limpio')`; añade los suyos en `LOOKS`.
- **Cielo y luz ambiental**: `sparkloom hdri "atardecer nublado sobre un pantano" --godot` (IA, workflow `hdri`) o `sparkloom hdri --from panorama.png`. Cierra la costura, suaviza los polos y lo pasa a `.hdr` con el sol por encima de 1. Godot: `<n>_environment.tres` para el WorldEnvironment; web: `threeEnvironment(sparkloom, '<n>', scene, THREE, HDRLoader)` o `g.setEnvironment(url)`.
- **Luz horneada** (sombras suaves y rebotes sin coste en FPS) para escenas estáticas montadas con kits: `sparkloom lightmap escena.glb --hdri cielo.hdr --godot`. Blender/Cycles con eliminación de ruido (OIDN); el GLB sale con un segundo juego de UV. Web: `threeApplyLightmap(...)`. En Godot es mejor su LightmapGI (el GLB ya trae UV2); en Unity/Unreal, sus bakers con el canal de UV 1.
- **Modelos web ligeros**: al instalar en un proyecto web, Sparkloom optimiza cada GLB con gltf-transform (meshopt + texturas **KTX2** si existe el comando `ktx` de KTX-Software, si no WebP) y crea **LODs** (`[web] lods = "0.5,0.2"`). Con KTX2, Sparkloom copia el transcodificador a `public/basis/`. Carga con `threeOptimizedLoader(renderer, {GLTFLoader, KTX2Loader, MeshoptDecoder})` y `threeLoadModelLOD(...)`. Godot y Unreal generan sus LOD solos.
- **Fondos fotográficos con Gaussian splats**: `sparkloom splat foto.png --godot` (TripoSplat en ComfyUI) o `--from escena.spz`. Web con Spark (`npm i @sparkjsdev/spark`, `threeLoadSplat(...)`, WebGLRenderer). Spark no funciona con WebGPU: para escenas con splats usa la plantilla `three`, no `three-aaa`. Splats para fondos y decorados lejanos; lo que se toca y colisiona, con mallas.
- **Rendimiento**: `sparkloom explore --perf --target-fps 60` mide los FPS en cada nivel de calidad en un navegador real y dice cuál usar. Si ni la calidad baja llega: lightmaps en vez de luces dinámicas, LODs, menos draw calls (`sparkloom peso --apply`).
- **Efectos en 3D**: `sparkloom vfx explosion --smooth --godot` también crea `<n>_particulas_3d.tscn` (GPUParticles3D con la hoja como flipbook, billboard aditivo); web: `threeFlipbook(...)` y `threeBurst(...)`. Humo, polvo y explosiones simulados sin intervención: `sparkloom vfx explosion --motor blender --smooth --godot`; fuego y auras en bucle: `sparkloom vfx fuego --motor blender --smooth --godot`. Con EmberGen (de pago, local): `sparkloom vfx explosion --watch <carpeta de exportación> --smooth --godot`. Para efectos complejos en three.js, three.quarks (MIT, editor visual).

## Reglas

- Siempre con perfil si el asset es para un juego concreto.
- **Nunca** Hunyuan3D (licencia excluye la UE).
- Respuestas cortas en español con la imagen de revisión. No borres variantes descartadas.
- Para muchos assets a la vez, usa la skill `sparkloom-lote`.

## Materiales reales en vez de la textura de la IA

En objetos, muebles, armas, vehículos y escenario, la madera, el metal o la piedra que pinta la IA se ven sucios de
cerca y no casan entre assets. Cámbialos por materiales PBR de biblioteca:
1. Busca o importa el material: `sparkloom biblioteca buscar "<madera vieja>" --tipo textura` o desde ambientCG /
   Poly Haven (CC0); también vale uno propio de `sparkloom material`.
2. `sparkloom aplicar-material <modelo.glb> --ver` para ver sus zonas (materiales del modelo).
3. `sparkloom aplicar-material <modelo.glb> --zona Tapa=<id>@0.5 Patas=<id>@1 [--uv-nuevo]`: lo proyecta a escala real
   (metros por repetición, igual en todos los assets del juego) y lo hornea con las UV del modelo en una textura
   (color, rugosidad, normal). Si el modelo sale de un generador con una sola zona, sepáralo antes en Blender por
   partes o usa `*` para todo.
   La veta de la madera (o cualquier textura con dirección) se detecta sola y se pone a lo largo de cada pieza
   suelta: patas en vertical, tablero y cantos a lo largo (`--veta x|y|no` para forzarla o quitarla).
   Importa de ambientCG a 2K (`biblioteca importar <id> --fuente ambientcg --resolucion 2k`). El resultado dice
   `px_por_metro`: ~1100 se ve nítido a medio metro; para objetos que se miran a un palmo (primera persona), `--res 4096`.
4. Mira las vistas con Read; si se estira, cambia la escala o usa `--uv-nuevo`.
Personajes y piezas únicas: mejor la textura de la IA (o retextura de Meshy con una imagen del material como estilo).

## Personajes modulares (ropa y pelo intercambiables, creador de personajes)

Un esqueleto común, el cuerpo partido por zonas (cabeza, torso, brazos, manos, piernas, pies) y cada prenda en su
GLB. En el juego se cambian piezas sin tocar animaciones; cada prenda oculta las zonas que tapa (no se clava la piel).
Con ropa de MakeHuman el cuerpo va además partido en regiones (`cuerpo_<zona>_rNN`: la piel exacta que tapa cada
prenda, clave `oculta` del kit), así que se pueden combinar prendas que comparten zona. Coste: más mallas de cuerpo
(unas 20 con 6 prendas); para muchos personajes en pantalla, usa `<nombre>_vestido.glb` o pocos conjuntos por kit.
Límite conocido: tela contra tela no se resuelve (los calcetines de `shoes01/02` asoman por el bajo de un vaquero).
1. Cuerpo base:
   - Humano: `sparkloom personaje base --nombre heroe --genero 0..1 --musculo 0..1 --peso ... [--pelo long01] [--ropa ...] --godot`
     (MPFB2/MakeHuman, **CC0**). Una vez: `sparkloom herramienta mpfb` y, para ropa, pelo y pieles, su paquete
     "MakeHuman system assets" (CC0) con `--paquete <zip>`.
   - Estilizado o no humano: genera el personaje riggeado como siempre (Meshy, TRELLIS + rig) y
     `sparkloom personaje kit <riggeado.glb> --nombre heroe --godot` (cuerpo = la malla más grande).
2. Prendas nuevas: genérala **sobre el cuerpo base** (misma pose y tamaño: usa una vista del cuerpo como imagen de
   entrada) y `sparkloom personaje vestir <prenda.glb> --nombre heroe [--ranura torso] --godot`: la saca fuera del
   cuerpo, le copia los pesos y dice qué zonas tapa. Si la prenda sale suelta (Meshy o TRELLIS la dejan en el origen
   y a otro tamaño), la coloca sola en la zona de su ranura; `--encajar` lo fuerza y `--ancho` dice cuánto más ancha
   que la zona (sombrero de ala ancha: `--ranura cabeza --ancho 2.5`). Lo de la cabeza va rígido, solo con ese hueso.
   Revisa con `sparkloom qa` y mirando las vistas.
   Revisa el personaje en el motor, no solo en las vistas de Blender (Godot ignora los pesos de shape keys del glTF;
   el kit ya los hornea).
3. En Godot: nodo `SparkloomPersonaje` (`kit_path` = el `_kit.json`): `poner(id)`, `quitar(ranura)`, `siguiente()`,
   `tinte(ranura, color)` (también "piel"), `estado()`/`aplicar_estado()` para guardar. `<nombre>_creador.tscn` es un
   creador de personajes de ejemplo (flechas por ranura y colores; guarda una tarjeta PNG).
4. Tarjetas (exploratorio): un PNG con el retrato y el personaje dentro (chunk iTXt "sparkloom", JSON por bloques
   versionados). `sparkloom personaje tarjeta --nombre heroe --puestas camiseta melena --tintes pelo=#7a3b2e` la crea
   con retrato de Blender; `sparkloom personaje tarjeta x.png --nombre heroe` la lee y valida contra el kit. En Godot:
   `await personaje.guardar_tarjeta(ruta)` / `cargar_tarjeta(ruta)`; `SparkloomTarjeta` es genérico (un VRM guarda
   su bloque "vrm" con la ruta, el sha256 y la expresión por preset de VRM 1.0).
5. Luz de personaje: nodo `SparkloomLuzPersonaje` (sigue a la cámara, ilumina solo a los personajes con una capa
   propia; `exclusiva = true` los aparta de las demás luces).
6. Animaciones: el rig de MPFB usa nombres tipo Unreal (pelvis, spine_01, upperarm_l...); las de Mixamo u otras
   pásalas con `sparkloom retarget` (Rokoko).
No uses Humanizer (addon de Godot): su repositorio es AGPL-3.0 y obligaría a publicar el código del juego.

## 9. Animación sin esqueleto

Criaturas simples, objetos y enemigos flotantes: `sparkloom anim modelo.glb --anims respirar flotar girar balanceo latir --godot` añade acciones en bucle al GLB. Para humanoides, el rig de Mixamo (sección 7). Modelos de texto a movimiento: Kimodo de NVIDIA (código Apache-2.0, pesos con licencia de NVIDIA) es la opción a vigilar; HY-Motion es de Tencent (revisa su licencia como con Hunyuan3D).

## Meshy (pago) para modelos importantes

Regla en `sparkloom` §1c: solo para lo único e importante; lo genérico se busca antes en la biblioteca.
- `sparkloom meshy saldo` · `sparkloom creditos`
- Imagen(es) → 3D: `sparkloom meshy imagen frente.png [lado.png espalda.png] --pose a-pose --poligonos 20000`
  (personajes: `--pose a-pose`; la primera imagen de frente). Las vistas salen de tu ComfyUI (`views`).
- Retexturizar una malla local: `sparkloom meshy retextura modelo.glb --prompt "..."` o `--referencia img.png`.
- Rig y animaciones de Meshy: `sparkloom meshy rig modelo.glb --altura 1.7` → `sparkloom meshy animar --tarea <id> --acciones 1,2`
  (hasta 10 acciones de su librería en un solo archivo, un clip por acción).
- Una acción que su librería no tiene: `sparkloom meshy movimiento --prompt "a tired soldier sits down on a crate"
  --duracion 3` (2–10 s, solo bípedos) y aplícala con `sparkloom meshy animar --tarea <rig> --movimiento <id>` en los 3
  días siguientes. Primero la librería (más barata y probada); esto, para lo que no existe.
- Todo se para sin `--si`: pregunta antes con el coste que da la orden. El resultado va a la biblioteca y luego
  pasa por `sparkloom process` como cualquier modelo local.

## Animaciones entre esqueletos distintos (Rokoko)

`apply_animations` (Mixamo → esqueleto tipo Mixamo) empareja por nombre. Si el personaje tiene otro esqueleto
(Meshy, Unreal, Rigify, un paquete de Quaternius...), usa Rokoko (LGPL, se instala una vez con
`sparkloom herramienta rokoko`):
`sparkloom retarget personaje.glb andar.fbx correr.fbx [--par "mixamorig:LeftHand=hand_l"] --out personaje_animado.glb`
Revisa `huesos_sin_pareja` en la salida; si falta alguno importante, añádelo con `--par`.

## Imagen de entrada para Meshy: nunca pixel art

Meshy reproduce lo que ve: con un sprite de pixel art ampliado, el pelo y los bordes salen en escalones de vóxel
(pasó en la prueba del 7/12/2026 con la espadachina). La imagen tiene que ser una ilustración limpia o la vista
de frente generada en ComfyUI (`sparkloom views`), con fondo liso y el personaje entero en A-pose.
`sparkloom meshy imagen` se para si la imagen parece pixel art (pocos colores, muy pequeña o ampliada por bloques);
`--aun-asi` solo si el usuario lo pide.
Lo más rentable según la prueba: Meshy normal (30 créditos) + `sparkloom process` (quads limpios con QRemeshify, ~15k
triángulos). La smart topology de Meshy (20 créditos) rompió el pelo.
