# Draws src\app.ico: three bunks on a post, the last one still a blueprint.
Add-Type -AssemblyName System.Drawing
$pngs = foreach ($s in 16, 32, 48, 256) {
    $b = New-Object Drawing.Bitmap $s, $s
    $g = [Drawing.Graphics]::FromImage($b); $g.SmoothingMode = 'AntiAlias'; $k = $s / 32.0
    $g.FillRectangle((New-Object Drawing.SolidBrush ([Drawing.Color]::FromArgb(34, 49, 47))), 0, 0, $s, $s)
    $g.FillRectangle([Drawing.Brushes]::Gainsboro, 4 * $k, 4 * $k, 3 * $k, 24 * $k)
    $g.FillRectangle((New-Object Drawing.SolidBrush ([Drawing.Color]::FromArgb(233, 104, 78))), 9 * $k, 5 * $k, 18 * $k, 5 * $k)
    $g.FillRectangle((New-Object Drawing.SolidBrush ([Drawing.Color]::FromArgb(243, 194, 91))), 9 * $k, 13.5 * $k, 18 * $k, 5 * $k)
    $p = New-Object Drawing.Pen ([Drawing.Color]::FromArgb(111, 195, 255)), ([Math]::Max(1, 1.6 * $k)); if ($s -ge 32) { $p.DashPattern = 2, 1.3 }
    $g.DrawRectangle($p, [single](10 * $k), [single](22.5 * $k), [single](16 * $k), [single](4 * $k)); $g.Dispose()
    $m = New-Object IO.MemoryStream; $b.Save($m, [Drawing.Imaging.ImageFormat]::Png); , $m.ToArray()
}
$f = New-Object IO.MemoryStream; $w = New-Object IO.BinaryWriter $f
$w.Write([uint16]0); $w.Write([uint16]1); $w.Write([uint16]4); $at = 6 + 16 * 4; $i = 0
foreach ($s in 16, 32, 48, 256) { $w.Write([byte]($s % 256)); $w.Write([byte]($s % 256)); $w.Write([uint16]0); $w.Write([uint16]1); $w.Write([uint16]32); $w.Write([uint32]$pngs[$i].Length); $w.Write([uint32]$at); $at += $pngs[$i].Length; $i++ }
foreach ($p in $pngs) { $w.Write([byte[]]$p) }
[IO.File]::WriteAllBytes((Join-Path $PSScriptRoot '..\src\app.ico'), $f.ToArray())
