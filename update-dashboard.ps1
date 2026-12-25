$projectRoot = "E:\DEV\TV Audio Conform Suite"
Set-Location -LiteralPath $projectRoot
$userClaude = "$env:USERPROFILE\.claude"

$expectedPlugins = @(
    "code-review",
    "context7",
    "code-simplifier",
    "github",
    "claude-md-management",
    "security-guidance"
)

$pluginRaw = (claude plugin list 2>&1) | Out-String
$pluginRows = foreach ($p in $expectedPlugins) {
    $ok = $pluginRaw -match [regex]::Escape($p)
    $cls = if ($ok) { "ok" } else { "miss" }
    $lbl = if ($ok) { "OK" } else { "MISSING" }
    "<tr><td><code>$p</code></td><td><span class='badge $cls'>$lbl</span></td></tr>"
}

$globalSkills = @(Get-ChildItem "$userClaude\skills" -Directory -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Name)
$localSkills = @(Get-ChildItem ".\.claude\skills" -Directory -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Name)
$allSkills = @($globalSkills + $localSkills | Sort-Object -Unique)
$skillRows = if ($allSkills.Count -gt 0) {
    foreach ($s in $allSkills) {
        $scope = if (($globalSkills -contains $s) -and ($localSkills -contains $s)) {
            "<span class='badge warn'>CONFLICT (global + project)</span>"
        } elseif ($globalSkills -contains $s) {
            "<span class='badge ok'>global</span>"
        } else {
            "<span class='badge ok'>project</span>"
        }
        "<tr><td><code>$s</code></td><td>$scope</td></tr>"
    }
} else {
    "<tr><td colspan='2' class='muted'>Скіли не знайдено</td></tr>"
}

$agentFiles = @(Get-ChildItem ".\.claude\agents" -Filter "*.md" -ErrorAction SilentlyContinue)
$agentRows = if ($agentFiles.Count -gt 0) {
    foreach ($af in $agentFiles) {
        $raw = [System.IO.File]::ReadAllText($af.FullName, [System.Text.Encoding]::UTF8)
        $name = if ($raw -match "(?m)^name:\s*(.+)$") { $matches[1].Trim() } else { $af.BaseName }
        $model = if ($raw -match "(?m)^model:\s*(.+)$") { $matches[1].Trim() } else { "default" }
        $perm = if ($raw -match "(?m)^permissionMode:\s*(.+)$") { $matches[1].Trim() } else { "default" }
        $mBadge = if ($model -in @("inherit", "default")) { "ok" } else { "warn" }
        "<tr><td><code>$name</code></td><td><span class='badge $mBadge'>$model</span></td><td><code>$perm</code></td></tr>"
    }
} else {
    "<tr><td colspan='3'><span class='badge miss'>MISSING (.claude\agents порожня)</span></td></tr>"
}

$settingsPath = "$userClaude\settings.json"
$defaultMode = "не задано"
$cfgModel = "маршрут сесії (OmniRoute)"
if (Test-Path $settingsPath) {
    $cfg = [System.IO.File]::ReadAllText($settingsPath, [System.Text.Encoding]::UTF8) | ConvertFrom-Json
    if ($cfg.permissions.defaultMode) { $defaultMode = $cfg.permissions.defaultMode }
    if ($cfg.model) { $cfgModel = $cfg.model }
}
$hasClaudeMd = Test-Path ".\CLAUDE.md"
$hasPreview = Test-Path ".\preview-ui.html"
$updatedAt = Get-Date -Format "yyyy-MM-dd HH:mm:ss"

$html = @"
<!DOCTYPE html>
<html lang="uk">
<head>
<meta charset="UTF-8">
<meta http-equiv="refresh" content="180">
<title>TV Audio Conform Suite — Claude Code Dashboard</title>
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body { background: #141619; color: #e6e9ef; font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; padding: 24px; font-variant-numeric: tabular-nums; }
  header { display: flex; justify-content: space-between; align-items: baseline; border-bottom: 1px solid #2a2f37; padding-bottom: 12px; margin-bottom: 20px; }
  h1 { font-size: 18px; letter-spacing: 0.4px; }
  h2 { font-size: 13px; text-transform: uppercase; color: #9aa4b2; margin-bottom: 10px; letter-spacing: 0.8px; }
  .meta { color: #7f8a9a; font-size: 12px; }
  .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(320px, 1fr)); gap: 16px; }
  .card { background: #1c1f24; border: 1px solid #2a2f37; border-radius: 6px; padding: 16px; }
  table { width: 100%; border-collapse: collapse; font-size: 13px; }
  td, th { padding: 7px 4px; border-bottom: 1px solid #252a32; text-align: left; }
  th { color: #7f8a9a; font-weight: normal; font-size: 11px; text-transform: uppercase; }
  tr:last-child td { border-bottom: none; }
  .badge { display: inline-block; padding: 2px 8px; border-radius: 4px; font-size: 11px; font-weight: 600; }
  .ok { background: rgba(46, 204, 113, 0.16); color: #2ecc71; }
  .warn { background: rgba(241, 196, 15, 0.16); color: #f1c40f; }
  .miss { background: rgba(231, 76, 60, 0.18); color: #e74c3c; }
  .muted { color: #7f8a9a; }
  .note { margin-top: 10px; font-size: 12px; color: #b7c0cc; line-height: 1.5; }
</style>
</head>
<body>
  <header>
    <h1>TV Audio Conform Suite — Claude Code Dashboard</h1>
    <div class="meta">$projectRoot | $updatedAt | auto: 3m</div>
  </header>
  <div class="grid">
    <section class="card">
      <h2>Плагіни (6)</h2>
      <table>$($pluginRows -join "`n")</table>
    </section>
    <section class="card">
      <h2>Скіли ($($allSkills.Count))</h2>
      <table>$($skillRows -join "`n")</table>
    </section>
    <section class="card">
      <h2>Локальні агенти (.claude\agents)</h2>
      <table>
        <tr><th>Агент</th><th>Модель</th><th>Режим</th></tr>
        $($agentRows -join "`n")
      </table>
    </section>
    <section class="card">
      <h2>Git & Live Logs</h2>
      <table>
        <tr><th>HEAD</th><td><code>$(git rev-parse --short HEAD)</code></td></tr>
      </table>
      <h3>Dirty Files</h3>
      <pre style="font-size: 11px; color: #e74c3c; margin-top: 5px;">$(git status -s | Out-String)</pre>
      <h3>Останні події (logs/agents-live.jsonl)</h3>
      <pre style="font-size: 11px; color: #b7c0cc; margin-top: 5px; max-height: 150px; overflow: auto;">$(
        if (Test-Path "logs/agents-live.jsonl") {
            Get-Content "logs/agents-live.jsonl" -Tail 20
        } else {
            "Подій ще немає — підключіть хук"
        }
      )</pre>
    </section>
    <section class="card">
      <h2>Середовище та файли</h2>
      <table>
        <tr><td>defaultMode</td><td><code>$defaultMode</code></td></tr>
        <tr><td>model</td><td><code>$cfgModel</code></td></tr>
        <tr><td>CLAUDE.md</td><td><span class="badge $(if ($hasClaudeMd) { 'ok' } else { 'miss' })">$(if ($hasClaudeMd) { 'OK' } else { 'MISSING' })</span></td></tr>
        <tr><td>preview-ui.html</td><td><span class="badge $(if ($hasPreview) { 'ok' } else { 'warn' })">$(if ($hasPreview) { 'OK' } else { 'NOT FOUND' })</span></td></tr>
      </table>
      <div class="note">
        <code>audio-qa-reviewer</code> тримай під потокобезпеку / JUCE / pluginval, а <code>code-review</code> запускай на diff перед комітом. Якщо OmniRoute впирається в ліміти, першим вимикай <code>security-guidance</code>.
      </div>
    </section>
  </div>
</body>
</html>
"@

$outFile = Join-Path $projectRoot "claude-dashboard.html"
[System.IO.File]::WriteAllText($outFile, $html, (New-Object System.Text.UTF8Encoding($false)))