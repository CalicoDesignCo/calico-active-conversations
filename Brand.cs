using System;
using System.IO;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;

class Brand {
    static void Logo(Graphics g, float x, float y, float size) {
        var s = g.Save();
        g.TranslateTransform(x,y);
        g.ScaleTransform(size/40,size/40);
        var box = new GraphicsPath();
        box.AddArc(0,0,22,22,180,90);
        box.AddArc(18,0,22,22,270,90);
        box.AddArc(18,18,22,22,0,90);
        box.AddArc(0,18,22,22,90,90);
        box.CloseFigure();
        Color green = Color.FromArgb(18,96,84);
        g.FillPath(new SolidBrush(green),box);
        box.Reset();
        box.AddArc(10,9,8,8,180,90);
        box.AddArc(22,9,8,8,270,90);
        box.AddArc(22,19,8,8,0,90);
        box.AddLine(18,27,10,32);
        box.CloseFigure();
        g.FillPath(new SolidBrush(Color.FromArgb(195,248,212)),box);
        var pen = new Pen(green,2.7f);
        pen.StartCap=pen.EndCap=LineCap.Round;
        pen.LineJoin=LineJoin.Round;
        g.DrawLines(pen,new PointF[]{new PointF(15,18),new PointF(18.5f,21.5f),new PointF(25,15)});
        g.Restore(s);
        pen.Dispose();
        box.Dispose();
    }
    static void Main() {
        int[] sizes={16,24,32,48,64,128,256};
        using (var f=new BinaryWriter(File.Create("board.ico"))) {
            f.Write((ushort)0); f.Write((ushort)1); f.Write((ushort)sizes.Length);
            int offset=6+sizes.Length*16;
            var arrays=new byte[sizes.Length][];
            for (int n=0;n<sizes.Length;n++) {
                int size=sizes[n];
                using (var bmp=new Bitmap(size,size))
                using (var g=Graphics.FromImage(bmp))
                using (var ms=new MemoryStream()) {
                    g.SmoothingMode=SmoothingMode.AntiAlias;
                    Logo(g,0,0,size);
                    bmp.Save(ms,ImageFormat.Png);
                    arrays[n]=ms.ToArray();
                }
                f.Write((byte)size);f.Write((byte)size);f.Write((ushort)0);
                f.Write((ushort)1);f.Write((ushort)32);
                f.Write(arrays[n].Length);f.Write(offset);offset+=arrays[n].Length;
            }
            foreach(var data in arrays) f.Write(data);
        }
        using(var bmp=new Bitmap(164,314,PixelFormat.Format24bppRgb))
        using(var g=Graphics.FromImage(bmp)) {
            g.SmoothingMode=SmoothingMode.AntiAlias;
            g.TextRenderingHint=System.Drawing.Text.TextRenderingHint.AntiAliasGridFit;
            var bounds=new Rectangle(0,0,164,314);
            g.FillRectangle(new LinearGradientBrush(bounds,Color.FromArgb(17,35,40),Color.FromArgb(15,80,70),85f),bounds);
            var ring=new Pen(Color.FromArgb(34,159,246,217),1.1f);
            for (int r=62;r<=242;r+=18) g.DrawEllipse(ring,156-r,219-r,2*r,2*r);
            var bold=new Font("Segoe UI",21,FontStyle.Bold,GraphicsUnit.Pixel);
            var small=new Font("Segoe UI",11,FontStyle.Regular,GraphicsUnit.Pixel);
            g.DrawString("Calico",bold,Brushes.White,16,16);
            g.DrawString("DESIGN CO.",small,new SolidBrush(Color.FromArgb(156,228,205)),19,45);
            Logo(g,42,127,80);
            bmp.Save("welcome.bmp",ImageFormat.Bmp);
        }
    }
}
