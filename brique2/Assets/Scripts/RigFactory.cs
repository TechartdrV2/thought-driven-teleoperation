using TMPro;
using UnityEngine;
using UnityEngine.UI;

/// <summary>
/// Construction du rig VR complet de la brique 2 (utilisee en runtime par
/// VrRigBuilder et en edit mode par Assets/Editor/SceneBuilder.cs pour
/// generer le contenu statique de Main.unity).
/// </summary>
public static class RigFactory
{
    public class RigRefs
    {
        public CommandFeedback feedback;
        public MjpegStreamPlayer player;
        public System.Collections.Generic.List<GameObject> roots = new System.Collections.Generic.List<GameObject>();
    }

    public static RigRefs BuildAll(System.Collections.Generic.List<GameObject> roots = null)
    {
        var refs = new RigRefs();
        if (roots != null)
            refs.roots = roots;
        BuildXRRig(refs);
        BuildLight(refs);
        var screen = BuildVideoScreen(refs);
        BuildPanels(refs);
        BuildHud(refs);
        var player = screen.GetComponentInChildren<MjpegStreamPlayer>();
        refs.player = player;
        if (player != null && refs.feedback != null)
            player.onConnectionChanged = ok =>
                refs.feedback.SetStatus(ok ? "flux cam\u00e9ra OK" : "PERTE DU FLUX CAM\u00c9RA (rover injoignable)", ok ? Color.green : Color.red);
        return refs;
    }


    private static void SetFontSafe(TMP_Text tmp)
    {
        try
        {
            var f = TMP_Settings.defaultFontAsset;
            if (f != null)
                tmp.font = f;
        }
        catch { /* TMP Settings pas encore importé : la police par defaut sera utilisée */ }
    }

    private static void BuildXRRig(RigRefs refs)
    {
        var origin = new GameObject("XR Origin");
        refs.roots.Add(origin);
        var camGo = new GameObject("Main Camera");
        camGo.tag = "MainCamera";
        camGo.transform.SetParent(origin.transform);
        var cam = camGo.AddComponent<Camera>();
        cam.clearFlags = CameraClearFlags.SolidColor;
        cam.backgroundColor = new Color(0.05f, 0.05f, 0.08f);
        cam.fieldOfView = 70f;
        camGo.transform.localPosition = new Vector3(0f, 1.6f, 0f);
        camGo.AddComponent<AudioListener>();
        AddTrackedPoseDriver(camGo);
    }


    private static void AddTrackedPoseDriver(GameObject camGo)
    {
        // via reflection : compile meme si le package legacyinputhelpers n'est pas encore resolu
        var t = System.Type.GetType("UnityEngine.SpatialTracking.TrackedPoseDriver, Unity.XR.LegacyInputHelpers");
        if (t != null)
            camGo.AddComponent(t);
    }

    private static void BuildLight(RigRefs refs)
    {
        var lightGo = new GameObject("Directional Light");
        refs.roots.Add(lightGo);
        var light = lightGo.AddComponent<Light>();
        light.type = LightType.Directional;
        light.intensity = 0.6f;
        lightGo.transform.rotation = Quaternion.Euler(50f, -30f, 0f);
    }

    private static GameObject BuildVideoScreen(RigRefs refs)
    {
        var go = new GameObject("VideoScreen");
        refs.roots.Add(go);
        go.transform.position = new Vector3(0f, 1.6f, SsvepConfig.ScreenDistanceMeters);
        if (SsvepConfig.CurvedScreen)
        {
            var curved = go.AddComponent<CurvedScreen>();
            go.AddComponent<MeshFilter>();
            var mr = go.AddComponent<MeshRenderer>();
            // fond noir tant qu'aucune frame MJPEG n'est recue (remplace au runtime par MjpegStreamPlayer)
            var black = new Material(Shader.Find("Unlit/Color"));
            black.color = Color.black;
            mr.sharedMaterial = black;
            var player = go.AddComponent<MjpegStreamPlayer>();
            player.targetRenderer = mr;
        }
        else
        {
            var quad = GameObject.CreatePrimitive(PrimitiveType.Quad);
            quad.transform.SetParent(go.transform, false);
            quad.transform.localScale = new Vector3(SsvepConfig.ScreenWidthMeters, SsvepConfig.ScreenHeightMeters, 1f);
            var player = quad.AddComponent<MjpegStreamPlayer>();
            player.targetRenderer = quad.GetComponent<Renderer>();
        }
        return go;
    }

    private static void BuildPanels(RigRefs refs)
    {
        var canvasGo = new GameObject("SSVEP_Panels");
        refs.roots.Add(canvasGo);
        var canvas = canvasGo.AddComponent<Canvas>();
        canvas.renderMode = RenderMode.WorldSpace;
        canvasGo.AddComponent<CanvasScaler>().dynamicPixelsPerUnit = 8f;   // nettete x3 (Quest 3 a la puissance pour)
        canvasGo.transform.position = new Vector3(0f, 1.18f, SsvepConfig.ScreenDistanceMeters);
        canvasGo.transform.localScale = Vector3.one * 0.0012f;
        canvasGo.AddComponent<GraphicRaycaster>();

        // Titre en haut du champ de vision
        var titleGo = new GameObject("Title");
        titleGo.transform.SetParent(canvasGo.transform, false);
        var titleRect = titleGo.AddComponent<RectTransform>();
        titleRect.sizeDelta = new Vector2(1200f, 70f);
        titleRect.anchoredPosition = new Vector2(0f, 330f);
        var title = titleGo.AddComponent<TextMeshProUGUI>();
        SetFontSafe(title);
        title.text = "ROVER  \u00b7  COMMANDE SSVEP";
        title.fontSize = 40f;
        title.fontStyle = FontStyles.Bold;
        title.alignment = TextAlignmentOptions.Center;
        title.color = new Color(0.9f, 0.9f, 0.95f);

        // Consigne en bas
        var hintGo = new GameObject("Hint");
        hintGo.transform.SetParent(canvasGo.transform, false);
        var hintRect = hintGo.AddComponent<RectTransform>();
        hintRect.sizeDelta = new Vector2(1400f, 50f);
        hintRect.anchoredPosition = new Vector2(0f, -420f);
        var hint = hintGo.AddComponent<TextMeshProUGUI>();
        SetFontSafe(hint);
        hint.text = "Regardez un panneau clignotant pour envoyer sa commande";
        hint.fontSize = 26f;
        hint.alignment = TextAlignmentOptions.Center;
        hint.color = new Color(0.75f, 0.75f, 0.8f);

        float[] xs = { -0.78f, -0.26f, 0.26f, 0.78f };  // ~15 deg entre centres a 2 m (anti-crosstalk SSVEP)
        for (int i = 0; i < SsvepConfig.Commands.Length; i++)
            BuildPanel(canvasGo.transform, SsvepConfig.Commands[i], xs[i]);
    }

    private static void BuildPanel(Transform parent, (string Label, float Hz, Color Color) cmd, float xMeters)
    {
        // Cadre colore fixe (couleur de la commande) = repere visuel permanent
        var panelGo = new GameObject($"Panel_{cmd.Label}");
        panelGo.transform.SetParent(parent, false);
        var rect = panelGo.AddComponent<RectTransform>();
        rect.sizeDelta = new Vector2(280f, 280f);
        rect.anchoredPosition = new Vector2(xMeters / 0.0012f, -80f);
        var border = panelGo.AddComponent<Image>();
        border.color = new Color(cmd.Color.r, cmd.Color.g, cmd.Color.b, 0.30f);

        // Carre interieur clignotant noir/blanc (contraste max pour le SSVEP)
        var flickerGo = new GameObject($"Flicker_{cmd.Label}");
        flickerGo.transform.SetParent(panelGo.transform, false);
        var fr = flickerGo.AddComponent<RectTransform>();
        fr.sizeDelta = new Vector2(210f, 210f);
        fr.anchoredPosition = Vector2.zero;
        var flickerImage = flickerGo.AddComponent<Image>();
        flickerImage.color = Color.black;
        var stimulus = flickerGo.AddComponent<SsvepStimulus>();
        stimulus.frequencyHz = cmd.Hz;
        stimulus.panelGraphic = flickerImage;   // bascule noir <-> blanc
        stimulus.onColor = Color.white;
        stimulus.offColor = Color.black;

        // Label de la commande sous le panneau
        var labelGo = new GameObject($"Label_{cmd.Label}");
        labelGo.transform.SetParent(parent, false);
        var labelRect = labelGo.AddComponent<RectTransform>();
        labelRect.sizeDelta = new Vector2(360f, 60f);
        labelRect.anchoredPosition = new Vector2(xMeters / 0.0012f, -260f);
        var label = labelGo.AddComponent<TextMeshProUGUI>();
        SetFontSafe(label);
        label.text = $"{cmd.Label}  \u00b7  {cmd.Hz:0.#} Hz";
        label.fontSize = 34f;
        label.fontStyle = FontStyles.Bold;
        label.alignment = TextAlignmentOptions.Center;
        label.color = cmd.Color;
    }

    private static void BuildHud(RigRefs refs)
    {
        var canvasGo = new GameObject("HUD");
        refs.roots.Add(canvasGo);
        var canvas = canvasGo.AddComponent<Canvas>();
        canvas.renderMode = RenderMode.WorldSpace;
        canvasGo.AddComponent<CanvasScaler>().dynamicPixelsPerUnit = 8f;   // nettete x3
        canvasGo.transform.position = new Vector3(0f, 2.02f, SsvepConfig.ScreenDistanceMeters);
        canvasGo.transform.localScale = Vector3.one * 0.0012f;

        // Fond sombre translucide pour la lisibilite
        var bg = canvasGo.AddComponent<Image>();
        bg.color = new Color(0f, 0f, 0f, 0.55f);
        var bgRect = canvasGo.GetComponent<RectTransform>();
        bgRect.sizeDelta = new Vector2(1100f, 170f);

        var cmdGo = new GameObject("CommandLabel");
        cmdGo.transform.SetParent(canvasGo.transform, false);
        var cmdRect = cmdGo.AddComponent<RectTransform>();
        cmdRect.sizeDelta = new Vector2(1000f, 80f);
        cmdRect.anchoredPosition = new Vector2(0f, 30f);
        var cmdText = cmdGo.AddComponent<TextMeshProUGUI>();
        SetFontSafe(cmdText);
        cmdText.text = "COMMANDE : -";
        cmdText.fontSize = 44f;
        cmdText.fontStyle = FontStyles.Bold;
        cmdText.alignment = TextAlignmentOptions.Center;
        cmdText.color = Color.white;

        var statusGo = new GameObject("StatusLabel");
        statusGo.transform.SetParent(canvasGo.transform, false);
        var stRect = statusGo.AddComponent<RectTransform>();
        stRect.sizeDelta = new Vector2(1000f, 50f);
        stRect.anchoredPosition = new Vector2(0f, -40f);
        var stText = statusGo.AddComponent<TextMeshProUGUI>();
        SetFontSafe(stText);
        stText.text = "connexion au rover...";
        stText.fontSize = 26f;
        stText.alignment = TextAlignmentOptions.Center;
        stText.color = Color.yellow;

        var feedback = canvasGo.AddComponent<CommandFeedback>();
        feedback.label = cmdText;
        feedback.statusLabel = stText;
        refs.feedback = feedback;
    }
}
