# Builds BibTeX entries for the literature-comparison references directly from Crossref (no hand-typed fields).
# Output: literature_neu_crossref.bib
$refs = [ordered]@{
  "zhang2022fdsnet"   = "10.1109/ICASSP43922.2022.9747311"
  "guo2023speed"      = "10.1109/TII.2022.3233674"
  "zuo2023pixel"      = "10.1109/TIM.2023.3323004"
  "yin2024ddsnet"     = "10.1109/TIM.2024.3427806"
  "leinena2024ldm"    = "10.3390/s24186016"
  "xiao2025wffnet"    = "10.1016/j.aei.2024.103073"
  "yan2025pfenet"     = "10.1109/TETCI.2024.3523770"
  "wang2025easegnet"  = "10.1109/RCAR65431.2025.11139516"
  "zou2026survey"     = "10.3390/s26216705"
  "he2016resnet"      = "10.1109/CVPR.2016.90"
}
$out = @()
foreach ($k in $refs.Keys) {
  $r = Invoke-RestMethod -Uri ("https://api.crossref.org/works/" + $refs[$k]) -TimeoutSec 30 -Headers @{ "User-Agent" = "paper-reference-check/1.0" }
  $i = $r.message
  $authors = ($i.author | ForEach-Object { if ($_.given) { "$($_.family), $($_.given)" } else { "$($_.family)" } }) -join " and "
  $year = $i.issued.'date-parts'[0][0]
  $isConf = ($i.type -eq "proceedings-article")
  $venue = $i.'container-title'[0]
  $pages = if ($i.page) { $i.page -replace "-", "--" } elseif ($i.'article-number') { $i.'article-number' } else { "" }
  $e = if ($isConf) { "@inproceedings{$k,`n  author={$authors},`n  title={$($i.title[0])},`n  booktitle={$venue}," } else { "@article{$k,`n  author={$authors},`n  title={$($i.title[0])},`n  journal={$venue}," }
  if ($i.volume) { $e += "`n  volume={$($i.volume)}," }
  if ($pages) { $e += "`n  pages={$pages}," }
  $e += "`n  year={$year},`n  doi={$($i.DOI)}`n}"
  $out += $e
  Start-Sleep -Seconds 2
}
$out -join "`n`n" | Out-File -Encoding utf8 (Join-Path $PSScriptRoot "literature_neu_crossref.bib")
"wrote $($out.Count) entries"
