---
titulo: Grabar el juego con el Movie Maker de Godot
etiquetas: [godot, video, trailer, grabacion]
fecha: 2026-12-03
---

`--write-movie archivo.avi --fixed-fps 30` graba cada fotograma aunque el PC vaya lento (el juego va más lento al grabar, el vídeo sale fluido). El AVI ocupa mucho: Sparkloom lo pasa a MP4. No funciona con `--headless`: hace falta ventana. Para capturas, igual: el renderizador "dummy" no dibuja nada.
