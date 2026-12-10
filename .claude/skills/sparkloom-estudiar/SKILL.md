---
name: sparkloom-estudiar
description: Estudia cómo está hecho otro juego (motor, código, datos, sistemas, efectos) para aprender de él y diseñar algo propio, sin copiar su código ni sus assets. Úsala cuando el usuario pregunte cómo hace X un juego concreto ("cómo calcula Balatro las puntuaciones", "cómo está hecho el inventario de...", "qué shader usa para..."), en la investigación del arranque de un juego, o para comparar el sistema de un referente con el nuestro.
---

# Estudiar juegos ajenos

## Reglas (no negociables)

- **Se estudian ideas; no se copia nada.** Mecánicas, reglas, fórmulas, estructuras de datos, flujos y técnicas de
  render se pueden aprender y reimplementar. Su código, modelos, texturas, sonidos, música, textos y niveles **no**
  pasan a nuestro juego ni a Sparkloom, ni reescritos línea a línea. Lo nuestro se diseña y se escribe desde cero.
- Solo juegos que el usuario tiene. Lo extraído vive en `estudio/<juego>/` (fuera de git) y no se reparte.
- **El estudio va al vault de Obsidian, nunca a git**: `30 Aprendizajes/Estudios/Estudio - <Juego>.md`,
  enlazado en *MOC Aprendizajes*. Nada en `docs/` del repo ni en commits.
- Con anti-cheat o juegos online: solo leer archivos. Nunca inyectar, leer memoria, conectarse a sus servidores ni
  saltarse DRM o protecciones.
- No soy abogado y lo digo si preguntan: en la UE se puede observar y estudiar un programa para entender sus ideas y
  principios; copiar su expresión (código, arte) no.

## Pasos

1. Una vez: `sparkloom herramienta universal-modder` (escáner, guías por motor y notas de la comunidad; MIT).
   Para Godot, además `sparkloom herramienta gdre` (GDRE Tools, MIT). Para Unity Mono/.NET: SDK de .NET y
   `dotnet tool install -g ilspycmd`.
2. Localizar: `sparkloom estudiar lista` (Steam, Epic, Xbox) y `sparkloom estudiar escanear "<nombre o carpeta>"` →
   motor, anti-cheat, rutas y `guia` (léela con Read: explica cómo está montado ese tipo de juego).
3. Antes de abrir nada: `sparkloom estudiar notas "<juego o técnica>"` por si alguien ya lo documentó.
4. Extraer: `sparkloom estudiar extraer "<juego>"`. Automático en LÖVE (Lua), RPG Maker MV/MZ, Electron/NW.js,
   Godot (proyecto recuperado) y Unity Mono / XNA / .NET (C# decompilado). En Godot sin GDRE Tools, el lector de
   `.pck` propio lista el paquete y saca lo que ya es texto (shaders, listas, datos); los scripts `.gdc` necesitan
   GDRE. Un `.pck` **cifrado** no se abre ni se busca su clave: es una protección del autor, elige otro juego.
   En el resto devuelve `manual` con las
   herramientas de su guía:
   - Unity IL2CPP: Il2CppDumper o Cpp2IL (tipos y nombres), AssetRipper para escenas y prefabs.
   - Unreal: FModel para assets y datos; UE4SS para ver objetos en vivo (solo juegos sin anti-cheat).
   - GameMaker: UndertaleModTool. Ren'Py: unrpyc. Nativo: Ghidra.
   Son programas con ventana: explica al usuario qué pulsar o, si se puede, hazlo con computer use.
   - **REA** (Reverse Engineer Anything, MIT): en juegos web, Electron y JavaScript, `extraer` añade su análisis
     (`rea_analisis.json`, con la prueba de dónde sale cada dato). Para nativos, .NET o un juego en marcha, su MCP
     hace de puente con Ghidra: el usuario lo registra una vez con `npx rea-agents setup` (elige **Ghidra**, gratis;
     Hopper e IDA son de pago) y luego le preguntas a REA desde la sesión. Bájalo solo de npm (`rea-agents`),
     de github.com/morluto/rea o de rea.tools: hay copias falsas. Lo que diga REA sin prueba adjunta, es una hipótesis.
5. Efectos visuales ("cómo hace esa niebla, ese contorno, ese brillo"): **RenderDoc** (MIT). El usuario abre el juego
   con RenderDoc, captura un fotograma y te pasa la captura o capturas de pantalla de los pases de render; se lee qué
   shaders, texturas intermedias y post-procesos usa.
6. Analizar con un objetivo concreto (no leerlo todo): busca el sistema pedido (grep de nombres de funciones,
   tablas de datos), sigue el flujo y apúntalo en la nota del vault que devuelve `extraer` como `estudio_vault`
   (`30 Aprendizajes/Estudios/Estudio - <Juego>.md`, ya enlazada en *MOC Aprendizajes*; si no hay vault
   configurado, `[vault] ruta` en `sparkloom.toml`). `estudio/<juego>/NOTAS.md` es solo borrador local. En la nota:
   - dónde está (archivo y línea), qué datos usa, fórmulas y valores, estados y transiciones;
   - lo que funciona bien y por qué, y lo que no;
   - **"Cómo lo haríamos nosotros"**: diseño propio para nuestro motor, con nuestros nombres y datos.
7. Rellena la ficha técnica y las etiquetas de tema (`tema/...`) del frontmatter, y completa en el MOC la línea del
   estudio con un resumen de una frase. Enseña al usuario el resumen y el diseño propio. Si se lleva a un juego, va a
   `design/` del juego como decisión ("inspirado en el sistema X de Y", enlazando el estudio del vault), nunca el
   código extraído.

## Para qué sirve mejor

- Balance y fórmulas (daño, economía, curvas de experiencia, probabilidades de botín).
- Estructura de datos de cartas, objetos, enemigos y niveles (cómo los definen y cargan).
- Máquinas de estados de IA, cámaras, controladores de personaje, sistemas de guardado.
- Técnicas de render y post-procesado (con RenderDoc).
