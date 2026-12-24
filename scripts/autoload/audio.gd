extends Node
## Audio playback: pooled sound effects, an announcer voice channel, and crossfading
## music, on the Music / SFX / Voice / Ambience buses (created here; Ambience carries each
## stage's background sound and crowd, so it can be turned down on its own). Every Button in the game gets
## focus/press sounds automatically. Purely cosmetic: nothing here affects gameplay.

const SFX_DIR := "res://assets/audio/sfx/"
const FIGHTER_VOICE_DIR := "res://assets/audio/voice/fighters/"

## Stopgap for the guest voices (handoff Gap #2): fighters without their own takes
## of a kind borrow these. The guests have no takes of their own yet, so they all
## borrow Kenji's shouts until their <id>_<kind>_N.ogg files are recorded — a guest's
## own files take priority per kind, so recorded takes replace the borrowed ones file
## by file. Shouts follow the guest's persona, not the moveset they borrow.
const SHOUT_BORROWS := {
	&"raver": &"kenji",
	&"spacechad": &"kenji",
	&"beefytommy": &"kenji",
	&"coolduck": &"kenji",
	&"kite": &"kenji",
	&"austrim0": &"kenji",
}
const VOICE_DIR := "res://assets/audio/voice/"
const MUSIC_DIR := "res://assets/audio/music/"
const SFX := {
	&"hit_light": ["impactPunch_medium_000", "impactPunch_medium_001", "impactPunch_medium_002", "impactPunch_medium_003", "impactPunch_medium_004"],
	&"hit_heavy": ["impactPunch_heavy_000", "impactPunch_heavy_001", "impactPunch_heavy_002", "impactPunch_heavy_003", "impactPunch_heavy_004"],
	&"block": ["impactPlate_light_000", "impactPlate_light_001", "impactPlate_light_002", "impactPlate_light_003", "impactPlate_light_004"],
	&"fall": ["impactSoft_heavy_000", "impactSoft_heavy_001", "impactSoft_heavy_002", "impactSoft_heavy_003", "impactSoft_heavy_004"],
	&"bell": ["impactBell_heavy_000", "impactBell_heavy_001"],
	&"armor": ["impactPlate_light_000", "impactPlate_light_002", "impactPlate_light_004"], # played pitched down
	&"swing_light": ["swing_light.wav"],
	&"swing_heavy": ["swing_heavy.wav"],
	&"energy": ["energy.wav"],
	&"super": ["super.wav"],
	&"ui_focus": ["select_001", "select_002", "select_003"],
	&"ui_accept": ["confirmation_001"],
	&"ui_back": ["back_001"],
}
const MUSIC := {
	&"menu": "menu_pixelated_thump",
	&"fight": "fight_heavy_pixelated_thump",
	&"dojo": "fight_dojo_jazz_droid",
	&"rooftop": "fight_rooftop_ass_city",
	&"temple": "fight_temple_hardees_remix",
	&"beach": "fight_beach_pixelated_thump",
	&"market": "fight_market_jazz_droid",
	&"train": "fight_train_hardees_turnpike",
	&"courtyard": "fight_courtyard_ass_city",
}
const SFX_VOICES := 16
const MUSIC_FADE := 1.2

var _sfx: Dictionary = {} # name -> Array[AudioStream]
var _pool: Array[AudioStreamPlayer] = []
var _next_player := 0
var _voice: AudioStreamPlayer
var _music: Array[AudioStreamPlayer] = []
var _music_name: StringName
var _active_music := 0
var _rng := RandomNumberGenerator.new() # cosmetic only, never gameplay RNG
var _voice_queue: Array[String] = []
var _shouts := {} # "<id>_<kind>" -> Array[AudioStream]

const LIMITER_CEILING_DB := -1.0


func _has_limiter() -> bool:
	for i in AudioServer.get_bus_effect_count(0):
		if AudioServer.get_bus_effect(0, i) is AudioEffectHardLimiter:
			return true
	return false


func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS
	for bus in ["Music", "SFX", "Voice", "Ambience"]:
		if AudioServer.get_bus_index(bus) < 0:
			AudioServer.add_bus()
			AudioServer.set_bus_name(AudioServer.bus_count - 1, bus)
	# Announcer, hits and music together used to reach 0 dBFS and clip. A limiter on the
	# master keeps peaks just under it and leaves everything quieter untouched.
	if not _has_limiter():
		var limiter := AudioEffectHardLimiter.new()
		limiter.ceiling_db = LIMITER_CEILING_DB
		limiter.release = 0.12
		AudioServer.add_bus_effect(0, limiter)
	for sound: StringName in SFX:
		var streams: Array[AudioStream] = []
		for file: String in SFX[sound]:
			streams.append(load(SFX_DIR + (file if file.contains(".") else file + ".ogg")))
		_sfx[sound] = streams
	for i in SFX_VOICES:
		_pool.append(_make_player("SFX"))
	_voice = _make_player("Voice")
	_voice.finished.connect(_play_next_voice)
	for i in 2:
		_music.append(_make_player("Music"))
	get_tree().node_added.connect(_on_node_added)


func _make_player(bus: String) -> AudioStreamPlayer:
	var player := AudioStreamPlayer.new()
	player.bus = bus
	add_child(player)
	return player


## Plays a named effect (random variant, slight pitch variation).
func sfx(sound: StringName, volume_db: float = 0.0, pitch: float = 1.0) -> void:
	var streams: Array = _sfx.get(sound, [])
	if streams.is_empty():
		return
	var player := _pool[_next_player]
	_next_player = (_next_player + 1) % _pool.size()
	player.stream = streams[_rng.randi() % streams.size()]
	player.volume_db = volume_db
	player.pitch_scale = pitch * _rng.randf_range(0.94, 1.06)
	player.play()


## Takes for one "<id>_<kind>" key, numbered 1..8; empty when none exist.
func _load_shout_takes(key: String) -> Array[AudioStream]:
	var takes: Array[AudioStream] = []
	for n in range(1, 9):
		var path := FIGHTER_VOICE_DIR + "%s_%d.ogg" % [key, n]
		if ResourceLoader.exists(path):
			takes.append(load(path))
	return takes


## A fighter's shout: a random take of assets/audio/voice/fighters/<id>_<kind>_N.ogg
## (kinds: "special", "super", "ko"). Silently does nothing if there are none. Returns the
## player it started (FighterModel.speak moves the mouth with it), or null.
func shout(fighter_id: StringName, kind: String, volume_db: float = 0.0) -> AudioStreamPlayer:
	var key := "%s_%s" % [fighter_id, kind]
	if not _shouts.has(key):
		var takes: Array[AudioStream] = _load_shout_takes(key)
		if takes.is_empty() and SHOUT_BORROWS.has(fighter_id):
			takes = _load_shout_takes("%s_%s" % [SHOUT_BORROWS[fighter_id], kind])
		_shouts[key] = takes
	var streams: Array = _shouts[key]
	if streams.is_empty():
		return null
	var player := _pool[_next_player]
	_next_player = (_next_player + 1) % _pool.size()
	player.stream = streams[_rng.randi() % streams.size()]
	player.volume_db = volume_db
	player.pitch_scale = _rng.randf_range(0.97, 1.03)
	player.play()
	return player


## Announcer line from assets/audio/voice/<line>.ogg. A new line cuts off the old one
## and cancels any queued sequence.
func voice(line: String) -> void:
	_voice_queue.clear()
	_play_voice(line)


func _play_voice(line: String) -> void:
	var path := VOICE_DIR + line + ".ogg"
	if not ResourceLoader.exists(path):
		return
	_voice.stream = load(path)
	_voice.play()


## Plays announcer lines back to back ("player_1", "winner"). Replaces any queued lines.
func voice_sequence(lines: Array[String]) -> void:
	_voice_queue = lines.duplicate()
	_play_next_voice()


func _play_next_voice() -> void:
	if _voice_queue.is_empty():
		return
	_play_voice(_voice_queue.pop_front())


## Crossfades to a looping track; does nothing if it's already playing.
func music(track: StringName) -> void:
	if track == _music_name:
		return
	_music_name = track
	var old := _music[_active_music]
	_active_music = 1 - _active_music
	var new := _music[_active_music]
	var stream := load(MUSIC_DIR + MUSIC[track] + ".ogg") as AudioStreamOggVorbis
	stream.loop = true
	new.stream = stream
	new.volume_db = -40.0
	new.play()
	var tween := create_tween().set_parallel()
	tween.tween_property(new, "volume_db", 0.0, MUSIC_FADE)
	if old.playing:
		tween.tween_property(old, "volume_db", -40.0, MUSIC_FADE)
		tween.chain().tween_callback(old.stop)


func set_bus_volume(bus: String, linear: float) -> void:
	var index := AudioServer.get_bus_index(bus)
	if index >= 0:
		AudioServer.set_bus_volume_db(index, linear_to_db(maxf(linear, 0.0001)))
		AudioServer.set_bus_mute(index, linear <= 0.001)


func _on_node_added(node: Node) -> void:
	# node_added also fires when a node is reparented; connect each button only once.
	if node is BaseButton and not node.has_meta(&"ui_sounds"):
		node.set_meta(&"ui_sounds", true)
		var button := node as BaseButton
		button.focus_entered.connect(sfx.bind(&"ui_focus", -6.0))
		button.pressed.connect(sfx.bind(&"ui_accept", -4.0))
