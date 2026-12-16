#!/usr/bin/env bash
# Passepartout: a quiet dark theme and a small rescue toolkit for Ventoy USB sticks.
set -euo pipefail

HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
VENTOY_VERSION=1.1.19
VENTOY_SHA256=7eaa775fc5ecaef75ee81b5f0e98c976560db8e1d4032190ea8d70144da1e4a9
FOLDERS=(Diagnostics Disk Disk-Wipe Network Rescue OS/{Windows,Linux,BSD,Android,Virtualization})

if [[ -t 1 ]]; then B=$'\e[1m' G=$'\e[32m' Y=$'\e[33m' R=$'\e[31m' N=$'\e[0m'; else B='' G='' Y='' R='' N=''; fi
say()  { printf '%s\n' "${B}$*${N}"; }
ok()   { printf '  %s %s\n' "${G}ok${N}" "$*"; }
warn() { printf '  %s %s\n' "${Y}!${N}" "$*" >&2; }
die()  { printf '%s %s\n' "${R}error:${N}" "$*" >&2; exit 1; }
need() { local c; for c in "$@"; do command -v "$c" >/dev/null || die "'$c' is required but not installed"; done; }

usage() {
  cat <<EOF
${B}Passepartout${N} for Ventoy

  ./install.sh theme [MOUNTPOINT]      install or update the theme, menu names and folders
  ./install.sh tools [MOUNTPOINT]      download the rescue tools (about 3.1 GB) and verify them
  ./install.sh uninstall [MOUNTPOINT]  remove the theme and restore the previous ventoy.json
  ./install.sh new /dev/sdX            install Ventoy on a blank USB disk (${R}erases it${N})

MOUNTPOINT is found automatically when one Ventoy stick is mounted.
EOF
}

# Print the mount point of the Ventoy data partition.
find_stick() {
  local m=${1:-}
  if [[ -n $m ]]; then
    [[ -d $m && -w $m ]] || die "$m is not a writable folder"
    (cd "$m" && pwd); return
  fi
  local found=()
  mapfile -t found < <(lsblk -Jo LABEL,MOUNTPOINT | python3 -c '
import json, sys
def walk(nodes):
    for n in nodes:
        if n["label"] == "Ventoy" and n["mountpoint"]: print(n["mountpoint"])
        walk(n.get("children", []))
walk(json.load(sys.stdin)["blockdevices"])')
  (( ${#found[@]} )) || die "no mounted Ventoy stick found. Open it in your file manager, or pass its mount point"
  (( ${#found[@]} == 1 )) || die "several Ventoy sticks are mounted (${found[*]}). Pass the one you want"
  [[ -w ${found[0]} ]] || die "${found[0]} is not writable"
  printf '%s\n' "${found[0]}"
}

cmd_theme() {
  need python3 lsblk
  local m; m=$(find_stick "${1:-}")
  say "Installing the theme on $m"
  local f; for f in "${FOLDERS[@]}"; do mkdir -p "$m/$f"; done
  ok "folders"
  mkdir -p "$m/ventoy/theme"
  rm -rf "$m/ventoy/theme/passepartout"
  cp -r "$HERE/theme" "$m/ventoy/theme/passepartout"
  ok "theme files"
  python3 "$HERE/tools/merge_config.py" "$HERE/config" "$m"
  ok "ventoy.json"
  sync -f "$m"
  say "Done. Eject the stick before unplugging it."
}

cmd_tools() {
  need python3 curl unzip sha256sum lsblk
  local m failed=0; m=$(find_stick "${1:-}")
  say "Downloading tools to $m"
  # Not local: the EXIT trap runs after this function returns.
  TMP=$(mktemp -d "$m/.passepartout.XXXXXX"); trap 'rm -rf "$TMP"' EXIT
  local path url sha member dl
  # "|" rather than a tab: read would merge the empty last column.
  while IFS='|' read -r path url sha member; do
    if [[ -f $m/$path ]] && sha256sum -c --status <<<"$sha  $m/$path"; then ok "$path (already there)"; continue; fi
    printf '  .. %s\n' "$path"
    dl=$TMP/download
    rm -f "$dl" "$TMP/file"
    if ! curl -fL --retry 3 --progress-bar -o "$dl" "$url"; then warn "download failed: $url"; failed=1; continue; fi
    if [[ -n $member ]]; then
      unzip -p "$dl" "$member" >"$TMP/file" || { warn "cannot unpack: $path"; failed=1; continue; }
    else mv "$dl" "$TMP/file"; fi
    if ! sha256sum -c --status <<<"$sha  $TMP/file"; then warn "checksum mismatch, not installed: $path"; failed=1; continue; fi
    mkdir -p "$m/$(dirname "$path")"
    mv "$TMP/file" "$m/$path"
    ok "$path"
  done < <(python3 -c '
import json, sys
for t in json.load(open(sys.argv[1])): print(t["path"], t["url"], t["sha256"], t.get("unzip", ""), sep="|")' "$HERE/config/tools.json")
  rm -rf "$TMP"
  # Give the new files their menu names, but only if the theme is in use.
  [[ ! -d $m/ventoy/theme/passepartout ]] || python3 "$HERE/tools/merge_config.py" "$HERE/config" "$m"
  sync -f "$m"
  (( ! failed )) || die "some tools were not installed, see above. Run the command again to retry them"
  say "Done. Eject the stick before unplugging it."
}

cmd_uninstall() {
  need lsblk
  local m; m=$(find_stick "${1:-}")
  say "Removing the theme from $m"
  if [[ -f $m/ventoy/ventoy.json.before-passepartout ]]; then
    mv "$m/ventoy/ventoy.json.before-passepartout" "$m/ventoy/ventoy.json"; ok "previous ventoy.json restored"
  elif [[ -d $m/ventoy/theme/passepartout ]]; then
    rm -f "$m/ventoy/ventoy.json"; ok "ventoy.json removed (there was none before)"
  fi
  rm -rf "$m/ventoy/theme/passepartout"
  sync -f "$m"; ok "theme files removed. Your ISOs and folders were not touched"
}

cmd_new() {
  need lsblk curl tar sha256sum sudo
  local dev=${1:-}
  [[ -n $dev ]] || die "which disk? For example: ./install.sh new /dev/sdX"
  dev=$(readlink -f "$dev")
  [[ -b $dev ]] || die "$dev is not a disk"
  [[ $(lsblk -dno TYPE "$dev") == disk ]] || die "$dev is not a whole disk. Use the disk, not a partition"
  [[ $(lsblk -dno TRAN "$dev") == usb ]] || die "$dev is not a USB disk, refusing to touch it"
  if lsblk -nro MOUNTPOINT "$dev" | grep -q .; then die "$dev is mounted. Unmount it first"; fi
  if lsblk -nro LABEL "$dev" | grep -qx Ventoy; then die "$dev already has Ventoy. Use: ./install.sh theme"; fi
  say "${R}Everything on this disk will be erased:${N}"
  lsblk -o NAME,SIZE,MODEL,FSTYPE,LABEL "$dev"
  local answer; read -rp "Type ${B}$dev${N} to continue: " answer
  [[ $answer == "$dev" ]] || die "cancelled, nothing was changed"
  # Not local: the EXIT trap runs after this function returns.
  TMP=$(mktemp -d); trap 'rm -rf "$TMP"' EXIT
  curl -fL --progress-bar -o "$TMP/ventoy.tgz" \
    "https://github.com/ventoy/Ventoy/releases/download/v$VENTOY_VERSION/ventoy-$VENTOY_VERSION-linux.tar.gz"
  sha256sum -c --status <<<"$VENTOY_SHA256  $TMP/ventoy.tgz" || die "Ventoy download does not match its checksum"
  tar -xzf "$TMP/ventoy.tgz" -C "$TMP"
  # The official installer asks for its own confirmation as well.
  (cd "$TMP/ventoy-$VENTOY_VERSION" && sudo sh ./Ventoy2Disk.sh -i "$dev")
  say "Ventoy is installed. Open the stick in your file manager, then run:"
  printf '  ./install.sh theme\n  ./install.sh tools   # optional\n'
}

case ${1:-} in
  theme|tools|uninstall|new) c=$1; shift; "cmd_$c" "$@" ;;
  ''|-h|--help|help) usage ;;
  *) usage >&2; exit 2 ;;
esac
