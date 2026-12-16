#!/usr/bin/env bash
# Boot the real Ventoy menu with this theme in a QEMU window. No USB stick or root needed.
# usage: tools/preview.sh [GFXMODE]     for example: tools/preview.sh 1024x768
# The ISOs shown are small dummies, so they do not start.
set -euo pipefail

HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
VERSION=1.1.19
SHA256=7eaa775fc5ecaef75ee81b5f0e98c976560db8e1d4032190ea8d70144da1e4a9
CACHE=${XDG_CACHE_HOME:-$HOME/.cache}/passepartout
for c in qemu-system-x86_64 mke2fs sfdisk curl xz python3; do
  command -v "$c" >/dev/null || { echo "'$c' is required but not installed" >&2; exit 1; }
done
OVMF=''
for f in /usr/share/edk2/x64/OVMF.4m.fd /usr/share/ovmf/OVMF.fd /usr/share/edk2/ovmf/OVMF_CODE.fd; do
  [[ -f $f ]] && { OVMF=$f; break; }
done
[[ -n $OVMF ]] || { echo "UEFI firmware (edk2-ovmf) not found" >&2; exit 1; }

mkdir -p "$CACHE"
tgz=$CACHE/ventoy-$VERSION.tar.gz
[[ -f $tgz ]] || curl -fL --progress-bar -o "$tgz" \
  "https://github.com/ventoy/Ventoy/releases/download/v$VERSION/ventoy-$VERSION-linux.tar.gz"
sha256sum -c --status <<<"$SHA256  $tgz" || { rm -f "$tgz"; echo "Ventoy checksum mismatch" >&2; exit 1; }

work=$(mktemp -d); trap 'rm -rf "$work"' EXIT
tar -xzf "$tgz" -C "$work"
boot=$work/ventoy-$VERSION root=$work/root img=$work/disk.img
mkdir -p "$root"

# Dummy ISOs for every tool, plus a few extra systems.
python3 - "$HERE/config/tools.json" "$root" <<'PY'
import json, sys
from pathlib import Path
paths = [t["path"] for t in json.load(open(sys.argv[1]))]
paths += ["OS/Windows/Win11_x64.iso", "OS/BSD/FreeBSD-amd64.iso", "OS/Android/Bliss-x86_64.iso",
          "OS/Virtualization/proxmox-ve.iso", "another-image.iso"]
paths += [f"OS/Linux/{n}-x86_64.iso" for n in ("archlinux", "debian", "fedora", "nixos", "ubuntu")]
paths += [f"OS/Linux/distro-{i:02}.iso" for i in range(1, 16)]
for p in paths:
    f = Path(sys.argv[2], p)
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_bytes(bytes(1 << 20))
PY
"$HERE/install.sh" theme "$root" >/dev/null
[[ -z ${1:-} ]] || sed -i "s/\"gfxmode\": \"[^\"]*\"/\"gfxmode\": \"$1\"/" "$root/ventoy/ventoy.json"

# Same layout as a real stick: data partition, then Ventoy's 32 MiB EFI partition.
p2=$((256 * 2048))
truncate -s $(((p2 + 65536 + 2048) * 512)) "$img"
printf 'label: dos\nstart=2048,size=%d,type=7,bootable\nstart=%d,size=65536,type=ef\n' $((p2 - 2048)) $p2 | sfdisk -q "$img"
put() { dd status=none conv=notrunc iflag=fullblock of="$img" "$@"; }
put if="$boot/boot/boot.img" bs=1 count=440
xz -dc "$boot/boot/core.img.xz" | put bs=512 count=2047 seek=1
xz -dc "$boot/ventoy/ventoy.disk.img.xz" | put bs=512 count=65536 seek=$p2
put if=/dev/urandom bs=1 count=16 seek=384
mke2fs -q -F -t ext4 -b 4096 -L Ventoy -O ^has_journal,^metadata_csum,^metadata_csum_seed,^orphan_file,^64bit \
  -E offset=$((2048 * 512)) -d "$root" "$img" $(((p2 - 2048) / 2))k

accel=tcg; [[ -w /dev/kvm ]] && accel=kvm
read -ra display <<<"${PREVIEW_DISPLAY:--display gtk,zoom-to-fit=on}"
qemu-system-x86_64 -name "Passepartout preview" -machine "q35,accel=$accel" -m 1024 -bios "$OVMF" \
  -drive "file=$img,format=raw,if=none,id=usb" -device qemu-xhci -device usb-storage,drive=usb,bootindex=0 \
  -vga none -device VGA,vgamem_mb=64 -nic none "${display[@]}"
