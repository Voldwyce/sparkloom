extends Node
## Sparkloom · multijugador en Godot con su red integrada (ENet, sin servidor aparte): un jugador hace de anfitrión
## y los demás se unen por IP. Autoload "Red".
##
##   Red.hospedar()                 # puerto 7777
##   Red.unirse("192.168.1.20")
##   Red.jugador_entro.connect(func(id): crear_jugador(id))
##   Red.jugador_salio.connect(func(id): borrar_jugador(id))
##
## Sincroniza con nodos MultiplayerSpawner y MultiplayerSynchronizer, y las acciones con @rpc. Regla de oro: el
## anfitrión decide (los demás mandan intención con rpc_id(1, ...)); comprueba `multiplayer.is_server()`.
## Pruebas: sparkloom multi test lanza varias copias con --sparkloom-net=host:PUERTO / --sparkloom-net=join:IP:PUERTO.
## Para partidas por Internet sin abrir puertos, usa el servidor Colyseus de Sparkloom (SDK de Godot de Colyseus) o
## un relay (Steam, WebRTC).

signal jugador_entro(id: int)
signal jugador_salio(id: int)
signal conectado
signal fallo(motivo: String)

const PUERTO := 7777
var jugadores := {}   # id -> {nombre}
var nombre := "Jugador"


func _ready() -> void:
	multiplayer.peer_connected.connect(func(id): _alta(id))
	multiplayer.peer_disconnected.connect(func(id):
		jugadores.erase(id)
		jugador_salio.emit(id))
	multiplayer.connected_to_server.connect(func():
		_alta(multiplayer.get_unique_id())
		conectado.emit())
	multiplayer.connection_failed.connect(func(): fallo.emit("no se pudo conectar"))
	multiplayer.server_disconnected.connect(func(): fallo.emit("el anfitrión se fue"))
	for arg in OS.get_cmdline_user_args() + OS.get_cmdline_args():
		if arg.begins_with("--sparkloom-net="):
			var p := arg.substr(12).split(":")
			if p[0] == "host":
				hospedar(int(p[1]) if p.size() > 1 else PUERTO)
			elif p[0] == "join":
				unirse(p[1] if p.size() > 1 else "127.0.0.1", int(p[2]) if p.size() > 2 else PUERTO)


func hospedar(puerto: int = PUERTO, max_jugadores: int = 8) -> Error:
	var peer := ENetMultiplayerPeer.new()
	var e := peer.create_server(puerto, max_jugadores)
	if e != OK:
		fallo.emit("no se pudo abrir el puerto %d" % puerto)
		return e
	multiplayer.multiplayer_peer = peer
	_alta(1)
	conectado.emit()
	return OK


func unirse(ip: String, puerto: int = PUERTO) -> Error:
	var peer := ENetMultiplayerPeer.new()
	var e := peer.create_client(ip, puerto)
	if e != OK:
		fallo.emit("no se pudo conectar a %s:%d" % [ip, puerto])
		return e
	multiplayer.multiplayer_peer = peer
	return OK


func salir() -> void:
	multiplayer.multiplayer_peer = null
	jugadores.clear()


func soy_anfitrion() -> bool:
	return multiplayer.multiplayer_peer != null and multiplayer.is_server()


func _alta(id: int) -> void:
	if not jugadores.has(id):
		jugadores[id] = {"nombre": nombre if id == multiplayer.get_unique_id() else "Jugador %d" % id}
		jugador_entro.emit(id)


## Para el playtest multijugador: estado comparable entre copias del juego
func snapshot() -> Dictionary:
	return {"yo": multiplayer.get_unique_id(), "jugadores": jugadores.keys(), "anfitrion": soy_anfitrion()}
