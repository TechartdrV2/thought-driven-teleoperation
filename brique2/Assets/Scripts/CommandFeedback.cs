using System;
using System.Globalization;
using System.Net;
using System.Net.Sockets;
using System.Text;
using System.Threading;
using TMPro;
using UnityEngine;

public class CommandFeedback : MonoBehaviour
{
    public TMP_Text label;
    public TMP_Text statusLabel;
    public int listenPort = SsvepConfig.CommandListenPort;

    private Thread listenerThread;
    private volatile bool running;
    // Les mises a jour UI (TMP) doivent se faire sur le thread principal :
    // le thread TCP empile des actions, Update() les execute.
    private readonly System.Collections.Concurrent.ConcurrentQueue<System.Action> uiQueue =
        new System.Collections.Concurrent.ConcurrentQueue<System.Action>();

    private void Start()
    {
        running = true;
        listenerThread = new Thread(ListenLoop) { IsBackground = true };
        listenerThread.Start();
    }

    private void Update()
    {
        while (uiQueue.TryDequeue(out var action))
            action();
    }

    private static readonly System.Collections.Generic.Dictionary<string, string> FrLabels =
        new System.Collections.Generic.Dictionary<string, string>
        {
            { "forward", "AVANT" }, { "left", "GAUCHE" }, { "right", "DROITE" }, { "stop", "STOP" },
        };

    public void SetCommand(string command)
    {
        uiQueue.Enqueue(() =>
        {
            if (label == null)
                return;
            var fr = FrLabels.TryGetValue(command, out var f) ? f : command.ToUpperInvariant();
            label.text = $"COMMANDE : {fr}";
            foreach (var c in SsvepConfig.Commands)
                if (c.Label == fr)
                    label.color = c.Color;
        });
    }

    public void SetStatus(string status, Color color)
    {
        uiQueue.Enqueue(() =>
        {
            if (statusLabel != null)
            {
                statusLabel.text = status;
                statusLabel.color = color;
            }
        });
    }

    private void ListenLoop()
    {
        while (running)
        {
            try
            {
                var listener = new TcpListener(IPAddress.Any, listenPort);
                listener.Start();
                SetStatus($"écoute commandes :{listenPort}", Color.green);
                while (running)
                {
                    using var client = listener.AcceptTcpClient();
                    using var stream = client.GetStream();
                    var buffer = new byte[1024];
                    int n = stream.Read(buffer, 0, buffer.Length);
                    if (n <= 0)
                        continue;
                    var msg = Encoding.UTF8.GetString(buffer, 0, n);
                    if (msg.Contains("\"ping\""))
                    {
                        var pong = "{\"pong\":" + Time.time.ToString("F6", CultureInfo.InvariantCulture) + "}\n";
                        var bytes = Encoding.UTF8.GetBytes(pong);
                        stream.Write(bytes, 0, bytes.Length);
                    }
                    else
                    {
                        var cmd = msg.Replace("{\"command\":", "").Replace("\"", "").Replace("}", "").Trim();
                        SetCommand(cmd);
                    }
                }
            }
            catch (Exception)
            {
                SetStatus("écoute commandes interrompue, reconnexion...", Color.yellow);
                Thread.Sleep(1000);
            }
        }
    }

    private void OnDestroy()
    {
        running = false;
    }
}
