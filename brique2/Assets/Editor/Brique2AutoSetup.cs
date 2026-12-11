using System;
using System.Linq;
using System.IO;
using System.Reflection;
using System.Text.RegularExpressions;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.SceneManagement;

/// <summary>
/// Auto-configuration de la brique 2 au premier lancement apres un clone :
///  1. cree l'asset URP (URP_Quest + renderer data) et l'assigne dans Graphics + Quality ;
///  2. Active Input Handling = Input System Package (New) via m_ActiveInputHandler ;
///  3. active le loader OpenXR pour Android (Quest 3) ;
///  4. genere le contenu statique de Assets/Scenes/Main.unity si vide.
/// Idempotent, re-essaie apres resolution des packages (projectChanged).
/// Toute l'API package (URP / XR) passe par reflection + CompilationPipeline/TypeCache.
/// </summary>
[Unity.Scripting.LifecycleManagement.NoAutoStaticsCleanup]
public static class Brique2AutoSetup
{
    private static int _sceneRetries;

    [InitializeOnLoadMethod]
    private static void Init()
    {
        EditorSceneManager.sceneOpened += (sc, mode) => Safe("Scene", () => FillSceneIfNeeded(sc));
        EditorApplication.projectChanged += () =>
        {
            Safe("URP", EnsureUrp);
            Safe("OpenXR", EnsureOpenxrAndroid);
        };
        EditorApplication.delayCall += Ensure;
    }

    private static void Ensure()
    {
        if (EditorApplication.isPlayingOrWillChangePlaymode)
            return;
        Safe("URP", EnsureUrp);
        Safe("Input", EnsureInputSystem);
        Safe("OpenXR", EnsureOpenxrAndroid);
        Safe("Scene", EnsureSceneContent);
    }

    private static void Safe(string tag, Action a)
    {
        try { a(); }
        catch (Exception e) { Debug.LogWarning("[Brique2AutoSetup] " + tag + ": " + e.GetType().Name + " " + e.Message); }
    }

    private static Type FindTypeByName(string simpleName)
    {
#pragma warning disable UAC0005
        foreach (var asm in AppDomain.CurrentDomain.GetAssemblies())
#pragma warning restore UAC0005
        {
            Type[] types;
            try { types = asm.GetTypes(); } catch { continue; }
            foreach (var t in types)
                if (t != null && t.Name == simpleName)
                    return t;
        }
        return null;
    }

    private static Type FindType(string fullName)
    {
#pragma warning disable UAC0005 // AppDomain.GetAssemblies est OK ici (lecture seule, au 1er lancement)
        foreach (var asm in AppDomain.CurrentDomain.GetAssemblies())
#pragma warning restore UAC0005
        {
            Type t = null;
            try { t = asm.GetType(fullName); } catch { }
            if (t != null)
                return t;
        }
        return null;
    }

    private static void EnsureUrp()
    {
        if (GraphicsSettings.defaultRenderPipeline != null)
            return;
        const string dir = "Assets/Rendering";
        if (!AssetDatabase.IsValidFolder(dir))
            AssetDatabase.CreateFolder("Assets", "Rendering");

        var tUrp = FindType("UnityEngine.Rendering.Universal.UniversalRenderPipelineAsset");
        var tRd = FindType("UnityEngine.Rendering.Universal.UniversalRendererData");
        if (tUrp == null || tRd == null)
        {
            Debug.LogWarning("[Brique2AutoSetup] URP: package URP non resolu, reessai apres import.");
            return;
        }

        var rendererData = ScriptableObject.CreateInstance(tRd);
        AssetDatabase.CreateAsset(rendererData, dir + "/UniversalRendererData_Quest.asset");

        var urp = ScriptableObject.CreateInstance(tUrp);
        AssetDatabase.CreateAsset(urp, dir + "/URP_Quest.asset");

        var so = new SerializedObject(urp);
        var list = so.FindProperty("m_RendererDataList");
        if (list != null && list.isArray)
        {
            list.arraySize = 1;
            list.GetArrayElementAtIndex(0).objectReferenceValue = rendererData;
            so.ApplyModifiedPropertiesWithoutUndo();
        }
        EditorUtility.SetDirty(urp);
        AssetDatabase.SaveAssets();

        GraphicsSettings.defaultRenderPipeline = (RenderPipelineAsset)urp;
        QualitySettings.renderPipeline = (RenderPipelineAsset)urp;
        AssetDatabase.SaveAssets();
        Debug.Log("[Brique2AutoSetup] URP_Quest cree (avec renderer data) et assigne dans Graphics + Quality.");
    }

    private static void EnsureInputSystem()
    {
        // Unity 6 : API publique activeInputHandler supprimee. PlayerSettings.asset n'est pas
        // chargeable via AssetDatabase -> on edite le YAML directement (fichier texte).
        // Valeurs : 0 = Input Manager (Old), 1 = Input System Package (New), 2 = Both
        var path = Path.Combine(Directory.GetCurrentDirectory(), "ProjectSettings", "PlayerSettings.asset");
        if (!File.Exists(path))
        {
            Debug.LogWarning("[Brique2AutoSetup] Input: PlayerSettings.asset introuvable sur disque.");
            return;
        }
        var text = File.ReadAllText(path);
        var m = Regex.Match(text, @"^(\s*)activeInputHandler:\s*(\d+)", RegexOptions.Multiline);
        if (m.Success)
        {
            int val = int.Parse(m.Groups[2].Value);
            Debug.Log("[Brique2AutoSetup] Input: activeInputHandler actuel = " + val);
            if (val != 1)
            {
                text = Regex.Replace(text, @"^(\s*)activeInputHandler:\s*\d+",
                    me => me.Groups[1].Value + "activeInputHandler: 1", RegexOptions.Multiline);
                File.WriteAllText(path, text);
                AssetDatabase.Refresh();
                Debug.Log("[Brique2AutoSetup] Active Input Handling = Input System Package (New). REDEMARRAGE de l'editeur necessaire.");
            }
        }
        else
        {
            // champ absent : on l'insere sous l'en-tete PlayerSettings
            text = Regex.Replace(text, @"^(PlayerSettings:\s*)$",
                "$1\n  activeInputHandler: 1", RegexOptions.Multiline);
            File.WriteAllText(path, text);
            AssetDatabase.Refresh();
            Debug.Log("[Brique2AutoSetup] activeInputHandler ajoute (=1). REDEMARRAGE de l'editeur necessaire.");
        }
    }

    private static void EnsureOpenxrAndroid()
    {
        var tSettings = FindType("UnityEditor.XR.Management.XRGeneralSettings")
                        ?? FindType("UnityEngine.XR.Management.XRGeneralSettings")
                        ?? FindTypeByName("XRGeneralSettings");
        if (tSettings == null)
        {
            Debug.LogWarning("[Brique2AutoSetup] OpenXR: XR Management non resolu, reessai apres import.");
            return;
        }
        // OpenXRLoader : recherche par nom simple (le namespace varie selon les versions du package OpenXR)
        Type tLoader = FindTypeByName("OpenXRLoader")
                      ?? FindType("UnityEditor.XR.OpenXR.OpenXRLoader")
                      ?? FindType("UnityEngine.XR.OpenXR.OpenXRLoader");
        if (tLoader == null)
        {
            Debug.LogWarning("[Brique2AutoSetup] OpenXR: OpenXRLoader introuvable, reessai apres import.");
            return;
        }
        var settings = tSettings.GetProperty("Instance", BindingFlags.Public | BindingFlags.Static)?.GetValue(null);
        if (settings == null)
            return;
        var perBt = tSettings.GetProperty("PerBuildTarget")?.GetValue(settings);
        if (perBt == null)
            return;
        var androidGroup = Enum.Parse(FindType("UnityEditor.BuildTargetGroup"), "Android");
        var mgr = perBt.GetType().GetMethod("SettingsForBuildTarget")?.Invoke(perBt, new object[] { androidGroup });
        if (mgr == null)
            return;
        var loaders = mgr.GetType().GetProperty("loaders")?.GetValue(mgr) as System.Collections.IList;
        bool has = false;
        if (loaders != null)
            foreach (var l in loaders)
                if (l != null && tLoader.IsInstanceOfType(l)) { has = true; break; }
        if (has)
            return;
        var createLoader = mgr.GetType().GetMethods()
            .FirstOrDefault(m => m.Name == "CreateLoader" && m.IsGenericMethodDefinition);
        var loader = createLoader?.MakeGenericMethod(tLoader).Invoke(mgr, null);
        var active = mgr.GetType().GetProperty("activeLoaders")?.GetValue(mgr) as System.Collections.IList;
        if (loader != null && active != null && !active.Contains(loader))
            active.Add(loader);
        EditorUtility.SetDirty((UnityEngine.Object)mgr);
        AssetDatabase.SaveAssets();
        Debug.Log("[Brique2AutoSetup] Loader OpenXR active pour Android (Quest 3).");
    }

    private static void EnsureSceneContent()
    {
        Scene scene;
        try { scene = EditorSceneManager.GetActiveScene(); }
        catch { return; }
        if (!scene.IsValid())
            return;
        string path = scene.path;
        if (string.IsNullOrEmpty(path))
        {
            // pas encore de scene ouverte : reessayer un peu plus tard, puis ouvrir Main.unity
            if (_sceneRetries++ < 20)
                EditorApplication.delayCall += EnsureSceneContent;
            else
                EditorSceneManager.OpenScene("Assets/Scenes/Main.unity", OpenSceneMode.Single);
            return;
        }
        FillSceneIfNeeded(scene);
    }

    private static void FillSceneIfNeeded(Scene scene)
    {
        if (!scene.IsValid() || scene.path != "Assets/Scenes/Main.unity")
            return;
        if (GameObject.Find("XR Origin") != null)
            return;
        // différé : on ne modifie/sauvegarde pas la scene pendant le callback sceneOpened
        EditorApplication.delayCall += () => Safe("SceneFill", () =>
        {
            if (GameObject.Find("XR Origin") != null)
                return;
            RigFactory.BuildAll();
            var sc = EditorSceneManager.GetActiveScene();
            EditorSceneManager.MarkSceneDirty(sc);
            EditorSceneManager.SaveScene(sc);
            Debug.Log("[Brique2AutoSetup] Contenu de Main.unity genere et sauvegarde (rig XR, ecran courbe, 4 panneaux SSVEP, HUD).");
        });
    }
}
