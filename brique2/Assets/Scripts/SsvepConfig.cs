public static class SsvepConfig
{
    public const float ForwardHz = 8f;
    public const float LeftHz = 10f;
    public const float RightHz = 12f;
    public const float StopHz = 15f;

    public const string StreamUrl = "http://192.168.4.2/stream";
    public const int CommandListenPort = 8081;

    public static readonly bool CurvedScreen = true;
    public const float ScreenWidthMeters = 1.2f;
    public const float ScreenHeightMeters = 0.675f;
    public const float ScreenDistanceMeters = 2.0f;
    public const float ScreenCurveDegrees = 60f;

    // Affichage des 4 commandes SSVEP (couleurs + libelles en francais)
    public static readonly (string Label, float Hz, UnityEngine.Color Color)[] Commands =
    {
        ("AVANT",  ForwardHz, new UnityEngine.Color(0.20f, 0.90f, 0.35f)),  // vert
        ("GAUCHE", LeftHz,    new UnityEngine.Color(0.25f, 0.65f, 1.00f)),  // bleu
        ("DROITE", RightHz,   new UnityEngine.Color(1.00f, 0.65f, 0.20f)),  // orange
        ("STOP",   StopHz,    new UnityEngine.Color(1.00f, 0.25f, 0.25f)),  // rouge
    };
}
