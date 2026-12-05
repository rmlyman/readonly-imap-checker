# Read-only IMAP count of INBOX from Windows PowerShell, using only EXAMINE and SEARCH.
# Set the password once as a user environment variable (hidden prompt), then run this script:
#   $p = Read-Host "App password" -AsSecureString
#   [Environment]::SetEnvironmentVariable("IMAP_PASSWORD", [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($p)), "User")
param(
  [string]$ImapHost = "imap.example.com",
  [string]$User = $env:IMAP_USER
)
$pw = ([Environment]::GetEnvironmentVariable('IMAP_PASSWORD','User') -replace '\s','')
$login = ('LOGIN "' + $User + '" "' + $pw + '"')      # build first so PowerShell doesn't split it
$c = New-Object Net.Sockets.TcpClient
try {
  $t = $c.ConnectAsync($ImapHost, 993); if (-not $t.Wait(15000)) { throw 'connect timeout' }
  $s = New-Object Net.Security.SslStream($c.GetStream()); $s.ReadTimeout = 30000; $s.WriteTimeout = 30000
  $s.AuthenticateAsClient($ImapHost)
  $r = New-Object IO.StreamReader($s); $w = New-Object IO.StreamWriter($s)
  $w.AutoFlush = $true; $w.NewLine = "`r`n"            # IMAP needs CRLF or LOGIN fails
  $null = $r.ReadLine()
  function Send($tag, $cmd) {
    $w.WriteLine("$tag $cmd")
    $lines = @()
    while ($true) { $l = $r.ReadLine().Replace($pw, '***'); $lines += $l; if ($l.StartsWith("$tag ")) { break } }
    $lines
  }
  $null = Send 'a1' $login
  (Send 'a2' 'EXAMINE INBOX') | Where-Object { $_ -match 'EXISTS' }
  (Send 'a3' 'SEARCH UNSEEN')
  $null = Send 'a4' 'LOGOUT'
} finally { $c.Close() }
