#!/bin/sh
# ISO d'essai : Debian netinst officielle + preseed, installation sans question et sans miroir (paquets du CD), pour
# prouver une installation complète par le média virtuel d'une BMC simulée. Entrée « automatique » en tête des menus
# GRUB (EFI) et isolinux (BIOS) ; le système installé démarre ensuite sur son disque (GRUB aussi copié dans
# EFI/BOOT/BOOTX64.EFI) et affiche « Debian GNU/Linux 13 <nom> tty1 ».
#   iso-debian-auto.sh <netinst.iso> <sortie.iso> <nom d'hôte>   (hash du mot de passe root : KBMC_ESSAI_ROOT_HASH,
#                                                                   produit par « openssl passwd -6 »)
set -eu
SRC="${1:?ISO netinst attendue}"; OUT="${2:?ISO de sortie attendue}"; NOM="${3:?nom d'hôte attendu}"
: "${KBMC_ESSAI_ROOT_HASH:?hash du mot de passe root attendu (openssl passwd -6)}"
T="$(mktemp -d "${TMPDIR:-/tmp}/kbmc-iso.XXXXXX")"
trap 'rm -rf "$T"' EXIT
cat > "$T/preseed.cfg" <<PRE
d-i debian-installer/locale string en_US.UTF-8
d-i keyboard-configuration/xkb-keymap select fr
d-i netcfg/choose_interface select auto
d-i netcfg/get_hostname string $NOM
d-i netcfg/hostname string $NOM
d-i netcfg/get_domain string lab
d-i hw-detect/load_firmware boolean false
d-i passwd/make-user boolean false
d-i passwd/root-password-crypted password $KBMC_ESSAI_ROOT_HASH
d-i clock-setup/utc boolean true
d-i time/zone string Europe/Paris
d-i clock-setup/ntp boolean false
d-i partman/early_command string debconf-set partman-auto/disk "\$(list-devices disk | head -n1)"
d-i partman-auto/method string regular
d-i partman-auto/choose_recipe select atomic
d-i partman-partitioning/confirm_write_new_label boolean true
d-i partman/choose_partition select finish
d-i partman/confirm boolean true
d-i partman/confirm_nooverwrite boolean true
d-i partman-efi/non_efi_system boolean true
d-i apt-setup/use_mirror boolean false
d-i apt-setup/cdrom/set-first boolean false
d-i apt-setup/cdrom/set-next boolean false
d-i apt-setup/cdrom/set-failed boolean false
d-i apt-setup/services-select multiselect
d-i apt-setup/disable-cdrom-entries boolean true
d-i pkgsel/update-policy select none
d-i pkgsel/upgrade select none
tasksel tasksel/first multiselect
popularity-contest popularity-contest/participate boolean false
d-i grub-installer/only_debian boolean true
d-i grub-installer/bootdev string default
d-i grub-installer/force-efi-extra-removable boolean true
d-i finish-install/reboot_in_progress note
PRE
xorriso -osirrox on -indev "$SRC" -extract /boot/grub/grub.cfg "$T/grub.cfg" -extract /isolinux/isolinux.cfg "$T/isolinux.cfg" >/dev/null 2>&1
chmod u+w "$T/grub.cfg" "$T/isolinux.cfg"
ARGS="auto=true priority=critical preseed/file=/cdrom/preseed.cfg"
python3 - "$T/grub.cfg" "$T/isolinux.cfg" "$ARGS" <<'PY'
import sys
g, i, a = sys.argv[1:4]
t = open(g).read()
e = ('set default=0\nset timeout=3\nmenuentry "Automated install (kbmc test)" {\n'
     '    linux    /install.amd/vmlinuz %s --- quiet\n    initrd   /install.amd/initrd.gz\n}\n') % a
k = t.index('menuentry ')
open(g, 'w').write(t[:k] + e + t[k:])
open(i, 'w').write('default auto\nprompt 1\ntimeout 30\nlabel auto\n  kernel /install.amd/vmlinuz\n'
                   '  append initrd=/install.amd/initrd.gz %s --- quiet\n' % a)
PY
rm -f "$OUT"
xorriso -indev "$SRC" -outdev "$OUT" -map "$T/preseed.cfg" /preseed.cfg -map "$T/grub.cfg" /boot/grub/grub.cfg \
  -map "$T/isolinux.cfg" /isolinux/isolinux.cfg -boot_image any replay 2>&1 | grep -E "ISO image produced|FAILURE|SORRY" || true
[ -s "$OUT" ] || { echo "ISO non produite" >&2; exit 1; }
echo "$OUT"
