param([switch]$RetryLab)
$ErrorActionPreference='Stop'
$dir=Join-Path (Split-Path $PSScriptRoot) 'build\lab31'
$gh='C:\tools\ghidra\ghidra_12.1.4_PUBLIC\support\analyzeHeadless.bat'
if($RetryLab){$dir=Join-Path $dir 'retry-lab'}
$proj=Join-Path $dir 'gh31'; New-Item -ItemType Directory -Force $proj | Out-Null
foreach($name in 'stock','trial'){
 $dest="$dir\$name.pseudo.c"; $tmp="$dest.$([guid]::NewGuid().ToString('N')).tmp"; if(Test-Path $tmp){throw 'stale output'}
 $syms=@('3055f0:orig_call','26c40:work_post','f06a0:file_open','1ac28:file_size','1ac60:file_read','1abf0:file_close','2c9c:dcache_clean','2ce8:dcache_drop','2d40:icache_flush')
 if($name -eq 'trial' -and $RetryLab){$syms+=@('91b864:loader_v','91b884:hook_tick','91b940:ready','91b98c:plus_load')}
 elseif($name -eq 'trial'){$syms+=@('91b864:loader_v','91b884:hook_tick','91b914:ready','91b960:plus_load')}
 $syms+=@('191bb4:clock_ms','191bd4:clock_us','191a20:clock_scale','191a8c:clock_snapshot','26ca4:sync_file_job','315560:file_seek','261d0:main_loop')
 $id='cmp'+[guid]::NewGuid().ToString('N')
 $ErrorActionPreference='Continue'
 & $gh $proj $id -import "$dir\$name.arm" -loader BinaryLoader -loader-baseAddr 2000 -processor ARM:LE:32:v5t -noanalysis -scriptPath $PSScriptRoot -postScript Decomp31.java $tmp @syms -deleteProject *> "$dir\$name.ghidra.log"
 if($LASTEXITCODE -or !(Test-Path $tmp)){throw "inspect $name.ghidra.log"}
 Move-Item -Force $tmp $dest
}
