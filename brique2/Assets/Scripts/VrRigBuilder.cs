using UnityEngine;

/// <summary>
/// Filet de securite : si la scene Main.unity contient deja le rig XR
/// (genere via le menu "Brique2 > Generer le contenu de Main.unity"),
/// on ne reconstruit rien, on branche juste les evenements.
/// Sinon (scene vide), on construit tout le rig au runtime.
/// </summary>
public class VrRigBuilder : MonoBehaviour
{
    private void Awake()
    {
        var existing = GameObject.Find("XR Origin");
        if (existing == null)
        {
            RigFactory.BuildAll();
            return;
        }
        var player = FindAnyObjectByType<MjpegStreamPlayer>();
        var fb = FindAnyObjectByType<CommandFeedback>();
        if (player != null && fb != null)
            player.onConnectionChanged = ok =>
                fb.SetStatus(ok ? "flux cam\u00e9ra OK" : "PERTE DU FLUX CAM\u00c9RA (rover injoignable)", ok ? Color.green : Color.red);
    }
}
