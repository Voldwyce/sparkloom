from sparkloom import comfy


def _wf():
    n = lambda ct, ins, t=None: {"class_type": ct, "inputs": ins, **({"_meta": {"title": t}} if t else {})}
    return {
        "1": n("PrimitiveStringMultiline", {"value": ""}, "SPARKLOOM_PROMPT"),
        "2": n("PrimitiveStringMultiline", {"value": ""}, "SPARKLOOM_VOICE_DESC"),
        "4": n("VoiceDesign", {"text": ["1", 0], "voice_description": ["2", 0]}),
        "5": n("SaveAudio", {"audio": ["4", 0]}),
        "6": n("LoadAudio", {"audio": "a.wav"}, "SPARKLOOM_AUDIO"),
        "8": n("VoiceClone", {"text": ["1", 0], "ref_audio": ["6", 0], "ref_text": "", "x_vector_only_mode": True}),
        "9": n("SaveAudio", {"audio": ["8", 0]}),
    }


def test_voz_quita_la_rama_que_no_se_usa():
    a = comfy.patch(_wf(), prompt="hola", fields={"SPARKLOOM_VOICE_DESC": "grave"})
    assert sorted(a) == ["1", "2", "4", "5"]
    b = comfy.patch(_wf(), prompt="hola", fields={"SPARKLOOM_AUDIO": "x.wav"})
    assert sorted(b) == ["1", "6", "8", "9"] and b["6"]["inputs"]["audio"] == "x.wav"


def test_duracion_ace_step_en_el_codificador():
    wf = {"1": {"class_type": "TextEncodeAceStepAudio1.5", "inputs": {"tags": "", "lyrics": "", "duration": 120},
                "_meta": {"title": "SPARKLOOM_PROMPT"}},
          "2": {"class_type": "EmptyAceStep1.5LatentAudio", "inputs": {"seconds": 120},
                "_meta": {"title": "SPARKLOOM_DURATION"}}}
    out = comfy.patch(wf, prompt="lofi", fields={"SPARKLOOM_DURATION": 30})
    assert out["1"]["inputs"]["duration"] == 30 and out["2"]["inputs"]["seconds"] == 30


def test_bpm_de_la_descripcion():
    wf = {"1": {"class_type": "TextEncodeAceStepAudio1.5", "inputs": {"tags": "", "bpm": 95},
                "_meta": {"title": "SPARKLOOM_PROMPT"}}}
    assert comfy.patch(wf, prompt="calm village, 90 bpm")["1"]["inputs"]["bpm"] == 90
    assert comfy.patch(wf, prompt="calm village")["1"]["inputs"]["bpm"] == 95


def test_el_plazo_no_cuenta_la_cola(monkeypatch):
    c = comfy.Comfy("http://x", timeout=5)
    reloj = [0.0]
    monkeypatch.setattr(comfy.time, "time", lambda: reloj[0])
    monkeypatch.setattr(comfy.time, "sleep", lambda s: reloj.__setitem__(0, reloj[0] + s))
    llamadas = {"cola": 0}

    def req(path, *a, **k):
        if path == "/queue":  # 10 vueltas en cola (20 s, más que el plazo de 5 s), luego en marcha
            llamadas["cola"] += 1
            pend = [[0, "p1"]] if llamadas["cola"] <= 10 else []
            return comfy.json.dumps({"queue_pending": pend, "queue_running": []}).encode()
        return comfy.json.dumps({"p1": {"status": {"completed": True}, "outputs": {}}}).encode()

    monkeypatch.setattr(c, "_req", req)
    assert c.wait("p1")["status"]["completed"]


def test_malla_con_ruta_absoluta_para_make_it_animatable():
    wf = {"1": {"class_type": "MakeItAnimatableRig", "inputs": {"input_model_path": "", "no_fingers": True},
                "_meta": {"title": "SPARKLOOM_MESH"}},
          "2": {"class_type": "Load3D", "inputs": {"model_file": ""}, "_meta": {"title": "SPARKLOOM_MESH"}}}
    out = comfy.patch(wf, mesh="3d/x.glb", mesh_abs="C:/C/input/3d/x.glb")
    assert out["1"]["inputs"]["input_model_path"] == "C:/C/input/3d/x.glb"
    assert out["2"]["inputs"]["model_file"] == "3d/x.glb"


def test_segunda_referencia_repite_la_principal_si_falta():
    li = lambda t: {"class_type": "LoadImage", "inputs": {"image": "x.png"}, "_meta": {"title": t}}
    wf = {"1": li("SPARKLOOM_IMAGE"), "2": li("SPARKLOOM_IMAGE_2"),
          "3": {"class_type": "CLIPTextEncode", "inputs": {"text": ""}, "_meta": {"title": "SPARKLOOM_PROMPT"}}}
    a = comfy.patch(wf, prompt="p", image="a.png")
    assert a["1"]["inputs"]["image"] == a["2"]["inputs"]["image"] == "a.png"
    b = comfy.patch(wf, prompt="p", image="a.png", images={"SPARKLOOM_IMAGE_2": "b.png"})
    assert b["2"]["inputs"]["image"] == "b.png"


def test_clonar_con_texto_de_referencia():
    a = comfy.patch(_wf(), prompt="hola", fields={"SPARKLOOM_AUDIO": "x.wav", "SPARKLOOM_REF_TEXT": "Buenas, pasa."})
    assert a["8"]["inputs"]["ref_text"] == "Buenas, pasa." and a["8"]["inputs"]["x_vector_only_mode"] is False
    b = comfy.patch(_wf(), prompt="hola", fields={"SPARKLOOM_AUDIO": "x.wav"})   # sin texto: solo el timbre
    assert b["8"]["inputs"]["ref_text"] == "" and b["8"]["inputs"]["x_vector_only_mode"] is True
