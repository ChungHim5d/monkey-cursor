// Test-only WinForms helper for real OLE drags, window move and slider drags.
// Modes:
//   file <srcfile> <destdir> <resultfile> <holdMs>
//   text <resultfile> <holdMs>
//   move <resultfile> <holdMs>
//   slider <resultfile> <holdMs>
// It drives real mouse input and writes key=value results; it never prints file names/content.
using System;
using System.IO;
using System.Drawing;
using System.Runtime.InteropServices;
using System.Threading;
using System.Windows.Forms;

class OleDragHelper {
  [DllImport("user32.dll")] static extern bool SetCursorPos(int x, int y);
  [DllImport("user32.dll")] static extern void mouse_event(uint f, uint dx, uint dy, uint data, UIntPtr extra);
  [DllImport("user32.dll")] static extern bool GetCursorPos(out POINT p);
  struct POINT { public int X, Y; }
  static void Move(int x, int y) { SetCursorPos(x, y); Thread.Sleep(25); }
  static void Down() { mouse_event(0x0002, 0, 0, 0, UIntPtr.Zero); Thread.Sleep(120); }
  static void Up() { mouse_event(0x0004, 0, 0, 0, UIntPtr.Zero); }
  static string P(Point p, Control c) { Point s = c.PointToScreen(p); return s.X + "," + s.Y; }

  static void WriteResult(string path, string body) {
    File.WriteAllText(path, body);
    Console.WriteLine("DONE");
  }

  [STAThread] static void Main(string[] args) {
    try {
      string mode = args[0];
      if (mode == "file" || mode == "text") {
        string srcFile = mode == "file" ? args[1] : null;
        string destDir = mode == "file" ? args[2] : null;
        string result = mode == "file" ? args[3] : args[1];
        int holdMs = int.Parse(mode == "file" ? args[4] : args[2]);
        string enterFormats = "", dropFormats = "", enterEffect = "", dropEffect = "", dropScreen = "", pointerBeforeUp = "";
        int copied = 0, textLen = 0;
        bool dropped = false;
        Form source = new Form { Text = "MC drag source", StartPosition = FormStartPosition.Manual, Location = new Point(120, 180), Size = new Size(320, 220), BackColor = Color.White, TopMost = true };
        Form target = new Form { Text = "MC drop target", StartPosition = FormStartPosition.Manual, Location = new Point(760, 180), Size = new Size(380, 280), BackColor = Color.White, TopMost = true, AllowDrop = true };
        source.Paint += (s, e) => e.Graphics.DrawString("drag from here", SystemFonts.DefaultFont, Brushes.Black, 20, 20);
        target.Paint += (s, e) => e.Graphics.DrawString("drop here", SystemFonts.DefaultFont, Brushes.Black, 20, 20);
        target.DragEnter += (s, e) => {
          enterFormats = string.Join(",", e.Data.GetFormats(false));
          enterEffect = e.Effect.ToString();
          e.Effect = DragDropEffects.Copy;
        };
        target.DragOver += (s, e) => { e.Effect = DragDropEffects.Copy; };
        target.DragDrop += (s, e) => {
          dropped = true;
          dropFormats = string.Join(",", e.Data.GetFormats(false));
          dropEffect = e.Effect.ToString();
          dropScreen = e.X + "," + e.Y;  // DragEventArgs X/Y are already screen coordinates
          try {
            if (e.Data.GetDataPresent(DataFormats.FileDrop)) {
              string[] files = (string[])e.Data.GetData(DataFormats.FileDrop);
              foreach (string f in files) {
                string dst = Path.Combine(destDir, "landed_" + Guid.NewGuid().ToString("N") + Path.GetExtension(f));
                File.Copy(f, dst, false);
                copied++;
              }
            } else if (e.Data.GetDataPresent(DataFormats.UnicodeText)) {
              string txt = (string)e.Data.GetData(DataFormats.UnicodeText);
              textLen = txt == null ? 0 : txt.Length;
            }
          } catch (Exception ex) { dropEffect += " ERR:" + ex.GetType().Name; }
        };
        source.MouseDown += (s, e) => {
          if (e.Button != MouseButtons.Left) return;
          DataObject d = mode == "file"
            ? new DataObject(DataFormats.FileDrop, new string[] { srcFile })
            : new DataObject(DataFormats.UnicodeText, "drag test text");
          source.DoDragDrop(d, DragDropEffects.Copy);
        };
        target.Show(); source.Show(); source.Activate();
        Application.DoEvents();
        Thread t = new Thread(() => {
          Thread.Sleep(500);
          Point sp = source.PointToScreen(new Point(120, 110));
          Move(sp.X, sp.Y); Down();
          for (int i = 1; i <= 12; i++) Move(sp.X + i * 40, sp.Y);
          Point tp = target.PointToScreen(new Point(150, 120));
          for (int i = 1; i <= 14; i++) Move(sp.X + 480 + (tp.X - (sp.X + 480)) * i / 14, sp.Y + (tp.Y - sp.Y) * i / 14);
          Move(tp.X, tp.Y);
          Thread.Sleep(holdMs);
          POINT pp; GetCursorPos(out pp); pointerBeforeUp = pp.X + "," + pp.Y;
          Up();
          Thread.Sleep(600);
          WriteResult(result, string.Format("mode={0}\nenter_formats={1}\nenter_effect={2}\ndropped={3}\ndrop_formats={4}\ndrop_effect={5}\ndrop_screen={6}\npointer_before_up={7}\ncopied={8}\ntext_len={9}\n",
            mode, enterFormats, enterEffect, dropped, dropFormats, dropEffect, dropScreen, pointerBeforeUp, copied, textLen));
          Environment.Exit(0);
        });
        t.IsBackground = true; t.Start();
        Application.Run(source);
      } else if (mode == "move") {
        string result = args[1]; int holdMs = int.Parse(args[2]);
        Form f = new Form { Text = "MC move window", StartPosition = FormStartPosition.Manual, Location = new Point(300, 320), Size = new Size(380, 240), BackColor = Color.White };
        f.Show(); f.Activate(); Application.DoEvents();
        Thread t = new Thread(() => {
          Thread.Sleep(450);
          Point start = new Point(f.Location.X, f.Location.Y);
          int sx = f.Left + f.Width / 2, sy = f.Top + 15;
          Move(sx, sy); Down();
          for (int i = 1; i <= 16; i++) Move(sx + 160 * i / 16, sy + 90 * i / 16);
          Thread.Sleep(holdMs);
          Up(); Thread.Sleep(500);
          Point end = f.Location;
          WriteResult(result, string.Format("mode=move\nstart={0},{1}\nend={2},{3}\ndx={4}\ndy={5}\n", start.X, start.Y, end.X, end.Y, end.X - start.X, end.Y - start.Y));
          Environment.Exit(0);
        });
        t.IsBackground = true; t.Start();
        Application.Run(f);
      } else if (mode == "slider") {
        string result = args[1]; int holdMs = int.Parse(args[2]);
        Form f = new Form { Text = "MC slider", StartPosition = FormStartPosition.Manual, Location = new Point(420, 340), Size = new Size(420, 220), BackColor = Color.White, TopMost = true };
        TrackBar tb = new TrackBar { Minimum = 0, Maximum = 100, Value = 0, TickFrequency = 10, LargeChange = 10, SmallChange = 1, Location = new Point(30, 70), Width = 340, Height = 45, AutoSize = false };
        f.Controls.Add(tb);
        f.Show(); f.Activate(); Application.DoEvents();
        Thread t = new Thread(() => {
          Thread.Sleep(450);
          int v0 = tb.Value;
          Point p0 = tb.PointToScreen(new Point(12, tb.Height / 2));
          Move(p0.X, p0.Y); Down();
          for (int i = 1; i <= 20; i++) Move(p0.X + 240 * i / 20, p0.Y);
          Thread.Sleep(holdMs);
          Up(); Thread.Sleep(500);
          WriteResult(result, string.Format("mode=slider\nvalue_start={0}\nvalue_end={1}\n", v0, tb.Value));
          Environment.Exit(0);
        });
        t.IsBackground = true; t.Start();
        Application.Run(f);
      } else {
        WriteResult(args[args.Length - 1], "error=unknown_mode\n");
      }
    } catch (Exception ex) {
      File.WriteAllText(args[args.Length - 1], "error=" + ex.GetType().Name + ":" + ex.Message + "\n");
      Console.WriteLine("DONE");
      Environment.Exit(1);
    }
  }
}
