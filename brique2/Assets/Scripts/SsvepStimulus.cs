using UnityEngine;
using UnityEngine.UI;

public class SsvepStimulus : MonoBehaviour
{
    public float frequencyHz = 10f;
    public Graphic panelGraphic;
    public Renderer panelRenderer;
    public Color onColor = Color.white;
    public Color offColor = Color.black;

    private int lastCycle = -1;
    private Material matInstance;

    private void Awake()
    {
        if (panelRenderer != null)
            matInstance = panelRenderer.material;
    }

    private void Update()
    {
        int cycle = Mathf.FloorToInt(Time.time * frequencyHz);
        if (cycle == lastCycle)
            return;
        lastCycle = cycle;
        var color = cycle % 2 == 0 ? onColor : offColor;
        if (panelGraphic != null)
            panelGraphic.color = color;
        if (matInstance != null)
            matInstance.color = color;
    }
}
