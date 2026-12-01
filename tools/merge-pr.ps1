# Merges a reviewed PR only when every CI check passes, then updates local main.
# Usage: powershell -ExecutionPolicy Bypass -File tools/merge-pr.ps1 feat/<task>
param([Parameter(Mandatory = $true)][string]$Branch)

# Another branch checked out means a session is working in this folder.
# The script switches to main at the end, which would move that session's work.
$Current = (git branch --show-current).Trim()
if ($Current -ne "main" -and $Current -ne $Branch) {
    Write-Host "Not merged: this folder has $Current checked out, so a session is working here."
    Write-Host "Wait for that session to hand off, or switch to main or $Branch first."
    exit 1
}

gh pr checks $Branch --watch
if ($LASTEXITCODE -ne 0) {
    Write-Host "Not merged: a check failed or the PR is missing. Send the output to Cowork."
    exit 1
}
gh pr merge $Branch --squash --delete-branch
if ($LASTEXITCODE -ne 0) {
    Write-Host "Not merged: gh pr merge failed."
    exit 1
}
git switch main
git pull --ff-only
git log --oneline -n 3
