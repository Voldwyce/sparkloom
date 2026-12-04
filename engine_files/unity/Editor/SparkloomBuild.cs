// Sparkloom · builds de Unity desde la línea de comandos (sparkloom build).
//   Unity -batchmode -quit -projectPath <proyecto> -executeMethod SparkloomBuild.Windows -sparkloomOut <carpeta>
#if UNITY_EDITOR
using System.Linq;
using UnityEditor;
using UnityEditor.Build.Reporting;
using UnityEngine;

public static class SparkloomBuild
{
    static string Out(string fallback)
    {
        var args = System.Environment.GetCommandLineArgs();
        var i = System.Array.IndexOf(args, "-sparkloomOut");
        return i >= 0 && i + 1 < args.Length ? args[i + 1] : fallback;
    }

    static string[] Scenes() => EditorBuildSettings.scenes.Where(s => s.enabled).Select(s => s.path).ToArray();

    static void Build(BuildTarget target, string path)
    {
        var report = BuildPipeline.BuildPlayer(new BuildPlayerOptions
        {
            scenes = Scenes(), locationPathName = path, target = target, options = BuildOptions.None,
        });
        Debug.Log($"SPARKLOOM_BUILD {report.summary.result} {report.summary.totalSize} bytes -> {path}");
        if (report.summary.result != BuildResult.Succeeded) EditorApplication.Exit(1);
    }

    public static void Windows() => Build(BuildTarget.StandaloneWindows64, Out("Builds/windows") + "/" + Application.productName + ".exe");
    public static void Linux() => Build(BuildTarget.StandaloneLinux64, Out("Builds/linux") + "/" + Application.productName);
    public static void WebGL() => Build(BuildTarget.WebGL, Out("Builds/web"));
}
#endif
