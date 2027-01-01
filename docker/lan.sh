# Bash helper shared by the local and SSH deployers.
printerdesk_lan_ip() {
  local address="$1" first second third fourth part
  [[ "$address" =~ ^([0-9]{1,3}\.){3}[0-9]{1,3}$ ]] || return 1
  IFS=. read -r first second third fourth <<< "$address"
  for part in "$first" "$second" "$third" "$fourth"; do
    [[ "$part" == 0 || "$part" != 0* ]] || return 1
    (( 10#$part <= 255 )) || return 1
  done
  [[ "$first" == 10 || ( "$first" == 192 && "$second" == 168 ) ]] ||
    [[ "$first" == 172 && "$second" -ge 16 && "$second" -le 31 ]]
}
