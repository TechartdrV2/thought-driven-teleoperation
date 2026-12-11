using System.Collections.Generic;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;

/// <summary>
/// Genere le contenu statique de la scene (rig XR, ecran video courbe,
/// 4 panneaux SSVEP, HUD) directement dans Main.unity, visible dans la
/// hierarchie en mode Edit. A lancer une fois, puis sauvegarder (Ctrl+S).
/// </summary>
public static class SceneBuilder
{
    [MenuItem("Brique2/Generer le contenu de Main.unity")]
    public static void BuildSceneContent()
    {
        if (GameObject.Find("XR Origin") != null)
        {
            EditorUtility.DisplayDialog("Brique 2",
                "La scene contient deja le rig XR. Rien a faire.", "OK");
            return;
        }
        var roots = new List<GameObject>();
        RigFactory.BuildAll(roots);
        foreach (var root in roots)
            Undo.RegisterCreatedObjectUndo(root, "Generer contenu brique2");
        var origin = GameObject.Find("XR Origin");
        if (origin != null)
            Selection.activeGameObject = origin;
        EditorSceneManager.MarkSceneDirty(EditorSceneManager.GetActiveScene());
        EditorUtility.DisplayDialog("Brique 2",
            "Contenu genere dans la scene : XR Origin + camera, ecran video courbe, 4 panneaux SSVEP (8/10/12/15 Hz), HUD.\n\nSauvegarde la scene maintenant : Ctrl+S", "OK");
    }
}
