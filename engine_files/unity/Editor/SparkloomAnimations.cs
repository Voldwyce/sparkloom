// Sparkloom · crea AnimationClips a partir de las hojas de sprites que instala Sparkloom.
// Menú: Sparkloom > Crear animaciones de sprites. Lo copia Sparkloom a <assets>/_sparkloom/Editor/.
// Las hojas ya llegan cortadas (el .meta trae los frames); aquí solo se montan las animaciones.
#if UNITY_EDITOR
using System.Collections.Generic;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEngine;

public static class SparkloomAnimations
{
    [System.Serializable] class Meta { public SparkloomInfo sparkloom; }
    [System.Serializable] class SparkloomInfo { public float fps = 8; }
    [System.Serializable] class Sheet { public Meta meta; }

    [MenuItem("Sparkloom/Crear animaciones de sprites")]
    public static void CreateAll()
    {
        int made = 0;
        foreach (var guid in AssetDatabase.FindAssets("t:TextAsset", new[] { "__SPARKLOOM_ASSETS__" }))
        {
            var jsonPath = AssetDatabase.GUIDToAssetPath(guid);
            if (!jsonPath.EndsWith(".json")) continue;
            var pngPath = Path.ChangeExtension(jsonPath, ".png");
            if (!File.Exists(pngPath)) continue;
            var text = File.ReadAllText(jsonPath);
            if (!text.Contains("\"animations\"")) continue;
            float fps = JsonUtility.FromJson<Sheet>(text)?.meta?.sparkloom?.fps ?? 8f;
            var sprites = AssetDatabase.LoadAllAssetsAtPath(pngPath).OfType<Sprite>().ToList();
            var stem = Path.GetFileNameWithoutExtension(pngPath);
            // frames llamados <hoja>_<anim>_<nnn>
            var groups = new Dictionary<string, List<Sprite>>();
            foreach (var s in sprites.OrderBy(s => s.name))
            {
                var rest = s.name.StartsWith(stem + "_") ? s.name.Substring(stem.Length + 1) : s.name;
                var cut = rest.LastIndexOf('_');
                if (cut <= 0) continue;
                var anim = rest.Substring(0, cut);
                if (!groups.ContainsKey(anim)) groups[anim] = new List<Sprite>();
                groups[anim].Add(s);
            }
            var dir = Path.Combine(Path.GetDirectoryName(pngPath), "Animaciones");
            Directory.CreateDirectory(dir);
            foreach (var kv in groups)
            {
                var clip = new AnimationClip { frameRate = fps };
                var binding = EditorCurveBinding.PPtrCurve("", typeof(SpriteRenderer), "m_Sprite");
                var keys = kv.Value.Select((sp, i) => new ObjectReferenceKeyframe { time = i / fps, value = sp }).ToArray();
                AnimationUtility.SetObjectReferenceCurve(clip, binding, keys);
                var settings = AnimationUtility.GetAnimationClipSettings(clip);
                settings.loopTime = true;
                AnimationUtility.SetAnimationClipSettings(clip, settings);
                AssetDatabase.CreateAsset(clip, Path.Combine(dir, $"{stem}_{kv.Key}.anim").Replace('\\', '/'));
                made++;
            }
        }
        AssetDatabase.SaveAssets();
        Debug.Log($"Sparkloom: {made} animaciones creadas");
    }
}
#endif
