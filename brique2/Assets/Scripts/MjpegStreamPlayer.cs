using System;
using System.IO;
using System.Net.Sockets;
using System.Threading;
using UnityEngine;

public class MjpegStreamPlayer : MonoBehaviour
{
    public string streamUrl = SsvepConfig.StreamUrl;
    public Renderer targetRenderer;
    public Action<bool> onConnectionChanged;

    private Texture2D texture;
    private Material materialInstance;
    private Thread readerThread;
    private volatile bool running;
    private byte[] pendingFrame;
    private readonly object frameLock = new object();
    private volatile bool connected;

    private void Start()
    {
        texture = new Texture2D(2, 2, TextureFormat.RGB24, false);
        if (targetRenderer != null)
        {
            // Materiau dedie (compatible URP et built-in) pour afficher la texture MJPEG.
            var shader = Shader.Find("Universal Render Pipeline/Unlit");
            if (shader == null)
                shader = Shader.Find("Unlit/Texture");
            materialInstance = new Material(shader);
            materialInstance.mainTexture = texture;
            targetRenderer.material = materialInstance;
        }
        running = true;
        readerThread = new Thread(ReadLoop) { IsBackground = true };
        readerThread.Start();
    }

    private void Update()
    {
        byte[] frame;
        lock (frameLock)
        {
            frame = pendingFrame;
            pendingFrame = null;
        }
        if (frame != null)
            texture.LoadImage(frame);
        bool now = connected;
        if (now != lastReported)
        {
            lastReported = now;
            onConnectionChanged?.Invoke(now);
        }
    }

    private bool lastReported;

    private void ReadLoop()
    {
        while (running)
        {
            try
            {
                ReadOnce();
            }
            catch (Exception)
            {
                SetConnected(false);
                Thread.Sleep(1000);
            }
        }
    }

    private void SetConnected(bool value)
    {
        connected = value;
    }

    private void ReadOnce()
    {
        var uri = new Uri(streamUrl);
        using var client = new TcpClient();
        client.Connect(uri.Host, uri.Port <= 0 ? 80 : uri.Port);
        SetConnected(true);
        using var stream = client.GetStream();
        var request = $"GET {uri.PathAndQuery} HTTP/1.0\r\nHost: {uri.Host}\r\n\r\n";
        var reqBytes = System.Text.Encoding.ASCII.GetBytes(request);
        stream.Write(reqBytes, 0, reqBytes.Length);
        var buffer = new byte[65536];
        var ms = new MemoryStream();
        int read;
        while (running && (read = stream.Read(buffer, 0, buffer.Length)) > 0)
        {
            ms.Write(buffer, 0, read);
            if (ms.Length > 8 * 1024 * 1024)
                ms.SetLength(0);
            ExtractFrames(ms);
        }
        SetConnected(false);
    }

    private void ExtractFrames(MemoryStream ms)
    {
        var data = ms.ToArray();
        int start = IndexOf(data, 0xFF, 0xD8, 0);
        while (start >= 0)
        {
            int end = IndexOf(data, 0xFF, 0xD9, start + 2);
            if (end < 0)
                break;
            var frame = new byte[end + 2 - start];
            Array.Copy(data, start, frame, 0, frame.Length);
            lock (frameLock)
                pendingFrame = frame;
            start = IndexOf(data, 0xFF, 0xD8, end + 2);
        }
    }

    private static int IndexOf(byte[] data, byte b0, byte b1, int from)
    {
        for (int i = from; i < data.Length - 1; i++)
            if (data[i] == b0 && data[i + 1] == b1)
                return i;
        return -1;
    }

    private void OnDestroy()
    {
        running = false;
    }
}
