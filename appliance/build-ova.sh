#!/usr/bin/env bash
# Construit l'OVA de l'appliance kbmc (Debian 13 « trixie »).
#
# Système par mmdebstrap en mode unshare (sans root) : noyau, open-vm-tools, Python 3 et les paquets Debian du service
# (fastapi, uvicorn, pyvmomi, cryptography, asyncssh, pyghmi, pydantic, yaml, qrcode, websockets), noVNC (core et
# vendor, MPL-2.0), nftables, systemd-networkd, outils de partage (libnfs-utils, smbclient), ipmitool (diagnostic),
# sauvegarde de l'application (.kbak) : smbclient, libnfs14 (NFS v3 sans montage), sshpass + openssh-client (SFTP),
# python3-zstandard et zstd ; sudo et login (compte console kbmc-ops limité à /usr/sbin/kbmc-ctl ; login n'est plus « Essential » dans trixie :
# sans lui, agetty ne peut pas ouvrir de session à la console).
# Disque GPT : ESP (GRUB EFI autonome) + racine ext4 remplie par « mke2fs -d <archive> » ; VMDK streamOptimized ;
# OVF avec propriétés de déploiement (ProductSection, transport com.vmware.guestInfo).
#
# Usage : appliance/build-ova.sh <version>      → dist/kbmc-<version>.ova et dist/SHA256SUMS
# Paquets hôtes : mmdebstrap uidmap e2fsprogs fdisk mtools grub-efi-amd64-bin qemu-utils python3
set -euo pipefail
umask 022
V="${1:?version attendue (ex. 0.1.0)}"
[[ "$V" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || { echo "version x.y.z attendue" >&2; exit 2; }
ICI="$(cd "$(dirname "$0")" && pwd)"
RACINE="$(cd "$ICI/.." && pwd)"
DIST="$RACINE/dist"
W="${KBMC_BUILD_DIR:-/var/tmp/kbmc-build}/$V"
DISQUE_GIO="${KBMC_DISQUE_GIO:-64}"      # racine + cache de médias (images ISO)
ESP_MIO=128
export PATH="$PATH:/usr/sbin:/sbin"
mkdir -p "$DIST" "$W"
chmod 755 "$(dirname "$W")" "$W"
rm -rf "$W/stage" "$W"/*.img "$W"/*.vmdk "$W"/ova "$W/rootfs.tar"
mkdir -p "$W/stage/kbmc" "$W/ova"

echo "== paquet kbmc $V"
grep -q "VERSION = '$V'" "$RACINE/kbmc/__init__.py" || { echo "kbmc/__init__.py : VERSION différente de $V" >&2; exit 2; }
cp -r "$RACINE/kbmc" "$W/stage/kbmc/"
cp "$RACINE/LICENSE" "$RACINE/README.md" "$RACINE/CHANGELOG.md" "$W/stage/kbmc/"
# code source complet servi par l'appliance (AGPL-3.0 § 13, page « À propos ») : outils, documents, tests
cp -r "$RACINE/appliance" "$RACINE/docs" "$RACINE/tools" "$RACINE/tests" "$W/stage/kbmc/"
date +%Y-%m-%d > "$W/stage/kbmc/BUILD"
find "$W/stage" -name __pycache__ -prune -exec rm -rf {} +
chmod -R u=rwX,go=rX "$W/stage"

echo "== système (mmdebstrap)"
ROOTUUID="$(cat /proc/sys/kernel/random/uuid)"
PAQUETS=linux-image-amd64,systemd-sysv,systemd-resolved,udev,dbus,open-vm-tools,python3,python3-fastapi,\
python3-uvicorn,python3-websockets,python3-pyvmomi,python3-cryptography,python3-yaml,python3-pydantic,\
python3-asyncssh,python3-pyghmi,python3-qrcode,python3-jwt,python3-ldap3,ca-certificates,nftables,iproute2,iputils-ping,\
iputils-arping,novnc,libnfs-utils,smbclient,ipmitool,less,nano,e2fsprogs,initramfs-tools,zstd,passwd,\
systemd-timesyncd,sqlite3,openssh-client,sudo,login,libnfs14,sshpass,python3-zstandard
TMPDIR="$W" mmdebstrap --mode=unshare --variant=apt --components=main --include="$PAQUETS" \
  --customize-hook="mkdir -p \"\$1/opt/kbmc\" \"\$1/var/lib/kbmc\" \"\$1/usr/share/kbmc\"" \
  --customize-hook="copy-in $W/stage/kbmc /opt" \
  --customize-hook="copy-in $ICI/systemd/kbmc.service $ICI/systemd/kbmc-echec.service $ICI/systemd/kbmc-firstboot.service $ICI/systemd/kbmc-systeme.path $ICI/systemd/kbmc-systeme.service $ICI/systemd/kbmc-console.path $ICI/systemd/kbmc-console.service $ICI/systemd/kbmc-action.path $ICI/systemd/kbmc-action.service /etc/systemd/system" \
  --customize-hook="copy-in $ICI/kbmc-ctl /usr/sbin" \
  --customize-hook="copy-in $ICI/nftables.conf /etc" \
  --customize-hook="copy-in $ICI/configurer-systeme.sh /tmp" \
  --customize-hook="chroot \"\$1\" sh /tmp/configurer-systeme.sh $V $ROOTUUID" \
  --customize-hook='rm -f "$1/tmp/configurer-systeme.sh"' \
  --customize-hook='for f in /usr/bin/login /usr/sbin/nologin /usr/bin/sudo /etc/pam.d/login; do [ -e "$1$f" ] || { echo "image : $f absent" >&2; exit 1; }; done' \
  trixie "$W/rootfs.tar" http://deb.debian.org/debian

echo "== disque"
TOTAL=$((DISQUE_GIO * 1024))
ROOT_MIO=$((TOTAL - ESP_MIO - 2))
truncate -s 0 "$W/disque.img"; truncate -s "${TOTAL}M" "$W/disque.img"
sfdisk -q "$W/disque.img" <<SF
label: gpt
start=1MiB, size=${ESP_MIO}MiB, type=C12A7328-F81F-11D2-BA4B-00A0C93EC93B, name=ESP
start=$((ESP_MIO + 1))MiB, size=${ROOT_MIO}MiB, type=0FC63DAF-8483-4772-8E79-3D69D8477DE4, name=racine
SF
cat > "$W/grub.cfg" <<GC
set timeout=2
search --no-floppy --fs-uuid --set=root $ROOTUUID
menuentry "kbmc $V" {
  linux /vmlinuz root=UUID=$ROOTUUID ro quiet console=tty0
  initrd /initrd.img
}
GC
grub-mkstandalone -O x86_64-efi -o "$W/BOOTX64.EFI" --modules="part_gpt ext2 search linux normal" \
  "boot/grub/grub.cfg=$W/grub.cfg"
truncate -s "${ESP_MIO}M" "$W/esp.img"
mformat -i "$W/esp.img" -F -v ESP ::
mmd -i "$W/esp.img" ::/EFI ::/EFI/BOOT
mcopy -i "$W/esp.img" "$W/BOOTX64.EFI" ::/EFI/BOOT/BOOTX64.EFI
mke2fs -q -t ext4 -L kbmc-racine -U "$ROOTUUID" -d "$W/rootfs.tar" "$W/racine.img" "${ROOT_MIO}M"
[ -n "${KBMC_GARDER_RACINE:-}" ] || rm -f "$W/rootfs.tar"
dd if="$W/esp.img" of="$W/disque.img" bs=1M seek=1 conv=notrunc,sparse status=none
dd if="$W/racine.img" of="$W/disque.img" bs=1M seek=$((ESP_MIO + 1)) conv=notrunc,sparse status=none
rm -f "$W/racine.img" "$W/esp.img"
VMDK="kbmc-$V-disk1.vmdk"
qemu-img convert -O vmdk -o subformat=streamOptimized "$W/disque.img" "$W/ova/$VMDK"
rm -f "$W/disque.img"

echo "== OVF / OVA"
python3 "$ICI/ovf.py" --version "$V" --vmdk "$W/ova/$VMDK" --capacite $((TOTAL * 1024 * 1024)) \
  --sortie "$W/ova/kbmc-$V.ovf"
( cd "$W/ova" && for f in "kbmc-$V.ovf" "$VMDK"; do
    echo "SHA256($f)= $(sha256sum "$f" | cut -d' ' -f1)"; done > "kbmc-$V.mf" )
OVA="kbmc-$V.ova"
tar -C "$W/ova" --owner=0 --group=0 --format=ustar -cf "$DIST/$OVA" "kbmc-$V.ovf" "kbmc-$V.mf" "$VMDK"
( cd "$DIST" && sha256sum "$OVA" > SHA256SUMS )
chmod 644 "$DIST/$OVA" "$DIST/SHA256SUMS"
rm -rf "$W/ova"
ls -l "$DIST/$OVA"
cat "$DIST/SHA256SUMS"
