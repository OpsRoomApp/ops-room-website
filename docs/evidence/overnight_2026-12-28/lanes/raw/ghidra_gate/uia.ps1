param([string]$Win = "OPS ROOM", [string]$Do = "list", [string]$Name = "", [string]$Match = "exact", [string]$Value = "", [int]$Index = 0, [int]$Max = 120)
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
Add-Type @"
using System;
using System.Runtime.InteropServices;
public class U32b {
  [DllImport("user32.dll")] public static extern bool SetCursorPos(int x, int y);
  [DllImport("user32.dll")] public static extern void mouse_event(uint f, uint dx, uint dy, uint d, UIntPtr e);
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
}
"@
function Get-Win([string]$title) {
  $root = [System.Windows.Automation.AutomationElement]::RootElement
  $cond = New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::NameProperty, $title)
  $w = $root.FindFirst([System.Windows.Automation.TreeScope]::Children, $cond)
  return $w
}
$w = Get-Win $Win
if ($w -eq $null) { Write-Output "NOWIN $Win"; exit 1 }
if ($Do -eq "list") {
  $all = $w.FindAll([System.Windows.Automation.TreeScope]::Descendants, [System.Windows.Automation.Condition]::TrueCondition)
  $n = 0
  foreach ($e in $all) {
    $nm = $e.Current.Name
    $ct = $e.Current.ControlType.ProgrammaticName.Replace("ControlType.","")
    if ($nm -eq "") { continue }
    if ($ct -eq "Text" -or $ct -eq "Image" -or $ct -eq "Document" -or $ct -eq "Pane" -or $ct -eq "Group") { continue }
    $r = $e.Current.BoundingRectangle
    $en = $e.Current.IsEnabled
    $val = ""
    try { $vp = $e.GetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern); if ($vp) { $val = " val=[" + $vp.Current.Value + "]" } } catch {}
    Write-Output ("{0} | {1} | {2},{3} {4}x{5} | en={6}{7}" -f $ct, $nm.Replace("`n"," "), [int]$r.X, [int]$r.Y, [int]$r.Width, [int]$r.Height, $en, $val)
    $n++
    if ($n -ge $Max) { break }
  }
  exit 0
}
# find target
$all = $w.FindAll([System.Windows.Automation.TreeScope]::Descendants, [System.Windows.Automation.Condition]::TrueCondition)
$hits = @()
foreach ($e in $all) {
  $nm = $e.Current.Name
  if ($nm -eq "") { continue }
  $ok = $false
  if ($Match -eq "exact") { $ok = ($nm -eq $Name) } else { $ok = ($nm -like "*$Name*") }
  if ($ok) { $hits += $e }
}
if ($hits.Count -le $Index) { Write-Output ("NOHIT " + $Name + " hits=" + $hits.Count); exit 1 }
$t = $hits[$Index]
if ($Do -eq "click") {
  $r = $t.Current.BoundingRectangle
  $x = [int]($r.X + $r.Width / 2); $y = [int]($r.Y + $r.Height / 2)
  $h = [IntPtr]$w.Current.NativeWindowHandle
  [U32b]::SetForegroundWindow($h) | Out-Null
  Start-Sleep -Milliseconds 150
  [U32b]::SetCursorPos($x, $y) | Out-Null
  Start-Sleep -Milliseconds 80
  [U32b]::mouse_event(2,0,0,0,[UIntPtr]::Zero); [U32b]::mouse_event(4,0,0,0,[UIntPtr]::Zero)
  Write-Output ("CLICK " + $t.Current.Name.Replace("`n"," ") + " @ " + $x + "," + $y)
} elseif ($Do -eq "setvalue") {
  try {
    $vp = $t.GetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern)
    $vp.SetValue($Value)
    Write-Output ("SET " + $t.Current.Name)
  } catch { Write-Output ("NOVALUEPATTERN " + $_.Exception.Message) }
}
