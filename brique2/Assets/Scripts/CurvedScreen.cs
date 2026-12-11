using UnityEngine;

public class CurvedScreen : MonoBehaviour
{
    public float width = SsvepConfig.ScreenWidthMeters;
    public float height = SsvepConfig.ScreenHeightMeters;
    public float curveDegrees = SsvepConfig.ScreenCurveDegrees;
    public int segments = 48;

    private void Awake()
    {
        // En scene statique (generee par le menu Brique2), le MeshFilter n'a pas
        // de mesh serialise : on le construit ici.
        var mf = GetComponent<MeshFilter>();
        if (mf != null && mf.sharedMesh == null)
            mf.sharedMesh = BuildMesh();
    }

    public Mesh BuildMesh()
    {
        float radius = width / (2f * Mathf.Sin(curveDegrees * 0.5f * Mathf.Deg2Rad));
        var mesh = new Mesh();
        var verts = new Vector3[segments + 1];
        var uvs = new Vector2[segments + 1];
        float half = curveDegrees * 0.5f * Mathf.Deg2Rad;
        for (int i = 0; i <= segments; i++)
        {
            float a = Mathf.Lerp(-half, half, i / (float)segments);
            verts[i] = new Vector3(Mathf.Sin(a) * radius, 0f, Mathf.Cos(a) * radius - radius);
            uvs[i] = new Vector2(i / (float)segments, 0f);
        }
        var tris = new int[segments * 6];
        int t = 0;
        for (int i = 0; i < segments; i++)
        {
            tris[t++] = i; tris[t++] = i + 1; tris[t++] = segments + 1 + i;
            tris[t++] = i + 1; tris[t++] = segments + 2 + i; tris[t++] = segments + 1 + i;
        }
        var allVerts = new Vector3[(segments + 1) * 2];
        var allUvs = new Vector2[(segments + 1) * 2];
        for (int i = 0; i <= segments; i++)
        {
            allVerts[i] = verts[i] + Vector3.up * (height / 2f);
            allVerts[segments + 1 + i] = verts[i] - Vector3.up * (height / 2f);
            allUvs[i] = new Vector2(uvs[i].x, 1f);
            allUvs[segments + 1 + i] = uvs[i];
        }
        mesh.vertices = allVerts;
        mesh.uv = allUvs;
        mesh.triangles = tris;
        mesh.RecalculateNormals();
        return mesh;
    }
}
