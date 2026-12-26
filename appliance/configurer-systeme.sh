#!/bin/sh
# Configuration du système de l'appliance, exécutée dans l'image par build-ova.sh (mmdebstrap --customize-hook).
# Usage : configurer-systeme.sh <version> <uuid de la racine>
set -e
V="$1"; ROOTUUID="$2"
chown -R root:root /opt/kbmc /etc/nftables.conf /etc/systemd/system/kbmc* /usr/sbin/kbmc-ctl
chmod -R u=rwX,go=rX /opt/kbmc
chmod 644 /etc/nftables.conf /etc/systemd/system/kbmc*
chmod 755 /usr/sbin/kbmc-ctl
# noVNC (paquet Debian « novnc ») : seuls core/ et vendor/ sont servis par la console virtuelle des BMC
ln -sfn /usr/share/novnc /usr/share/kbmc/novnc
useradd --system --home-dir /var/lib/kbmc --shell /usr/sbin/nologin kbmc
chown -R kbmc:kbmc /var/lib/kbmc
chmod 750 /var/lib/kbmc
# Compte console de secours (règle commune des appliances) : verrouillé dans l'OVA, il prend le mot de passe du
# compte administrateur (propriété OVF kbmc.admin_password, ou enrôlement web) ; sudo limité à /usr/sbin/kbmc-ctl.
# Pas de serveur SSH dans l'appliance : connexion à la console de la VM seulement.
useradd --create-home --shell /bin/bash --comment "kbmc console" kbmc-ops
passwd -l kbmc-ops
printf 'kbmc-ops ALL=(root) /usr/sbin/kbmc-ctl\n' > /etc/sudoers.d/kbmc-ops
chmod 440 /etc/sudoers.d/kbmc-ops
visudo -cf /etc/sudoers.d/kbmc-ops
systemctl enable kbmc.service kbmc-firstboot.service kbmc-systeme.path kbmc-console.path kbmc-action.path systemd-networkd.service \
  systemd-resolved.service nftables.service open-vm-tools.service systemd-timesyncd.service
# websockify (dépendance du paquet novnc) n'est pas utilisé : la console passe par le service kbmc
systemctl disable websockify.service 2>/dev/null || true
ln -sf /run/systemd/resolve/stub-resolv.conf /etc/resolv.conf
# copie du resolv.conf de la machine de construction gardée par le paquet systemd-resolved : jamais dans l'image
rm -f /etc/.resolv.conf.systemd-resolved.bak
# Résolution de noms locale seulement : pas de LLMNR ni de mDNS (5355, 5353), absents du tableau des ports et
# relevés par le relevé interne « ss -tulpn » de la page Ports
mkdir -p /etc/systemd/resolved.conf.d
printf '[Resolve]\nLLMNR=no\nMulticastDNS=no\n' > /etc/systemd/resolved.conf.d/kbmc.conf
echo kbmc > /etc/hostname
printf '127.0.0.1 localhost\n127.0.1.1 kbmc\n' > /etc/hosts
printf 'UUID=%s / ext4 errors=remount-ro 0 1\n' "$ROOTUUID" > /etc/fstab
echo Europe/Paris > /etc/timezone
ln -sf /usr/share/zoneinfo/Europe/Paris /etc/localtime
passwd -l root
printf '[Match]\nName=en* eth*\n\n[Network]\nDHCP=ipv4\nKeepConfiguration=static\n' > /etc/systemd/network/10-kbmc-admin.network
# /etc/issue : identification Debian ; la bannière kbmc (adresse, compte, code, secours) est dans /etc/issue.d/
printf 'Debian GNU/Linux 13 \\n \\l\n' > /etc/issue
echo "$V" > /opt/kbmc/VERSION
rm -f /var/lib/dbus/machine-id
: > /etc/machine-id
apt-get clean
rm -rf /var/lib/apt/lists/*
