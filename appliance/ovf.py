#!/usr/bin/env python3
"""Descripteur OVF de l'appliance kbmc : 2 vCPU, 4 Gio, EFI, contrôleur SCSI paravirtuel, carte vmxnet3, propriétés
de déploiement (ProductSection, transport com.vmware.guestInfo) lues au premier démarrage par « kbmc firstboot ».
Usage : ovf.py --version <v> --vmdk <fichier> --capacite <octets> --sortie <fichier.ovf>"""
import argparse
import os
from xml.sax.saxutils import escape

# Règle commune des appliances du projet (propriétés de déploiement) : catégories Système,
# Réseau, Compte administrateur, puis les propriétés propres à kbmc. Textes en français (langue de l'enveloppe) et
# en anglais (section Strings en-US), affichés par le client vSphere selon la langue de la session.
# clé, type OVF, qualificatifs, mot de passe, défaut, libellé, description, catégorie, libellé EN, description EN,
# catégorie EN
SYS, RES, ADM, CFG = ('Système', 'System'), ('Réseau', 'Network'), \
    ('Compte administrateur', 'Administrator account'), ('Fichier de configuration', 'Configuration file')
PROPS = [
    ('kbmc.hostname', 'string', 'MaxLen(253)', False, '', 'Nom d\'hôte',
     'Nom d\'hôte (FQDN conseillé) ; il figure aussi dans le certificat du serveur.', SYS,
     'Host name', 'Host name (FQDN recommended); it is also included in the server certificate.'),
    ('kbmc.ntp', 'string', 'MaxLen(255)', False, '', 'Serveurs NTP',
     'Noms ou adresses séparés par des virgules.', SYS, 'NTP servers', 'Comma-separated names or addresses.'),
    ('kbmc.ip', 'string', 'MaxLen(43)', False, '', 'Adresse IPv4 / préfixe',
     'Exemple : 192.0.2.20/24. Vide : DHCP.', RES, 'IPv4 address / prefix', 'Example: 192.0.2.20/24. Empty: DHCP.'),
    ('kbmc.gateway', 'string', 'MaxLen(39)', False, '', 'Passerelle', 'Passerelle par défaut (adresse statique).', RES,
     'Gateway', 'Default gateway (static address).'),
    ('kbmc.dns', 'string', 'MaxLen(255)', False, '', 'Serveurs DNS', 'Adresses séparées par des virgules.', RES,
     'DNS servers', 'Comma-separated addresses.'),
    ('kbmc.domain', 'string', 'MaxLen(253)', False, '', 'Domaine de recherche', 'Domaine DNS de recherche.', RES,
     'Search domain', 'DNS search domain.'),
    ('kbmc.admin_user', 'string', 'MinLen(3),MaxLen(32)', False, 'kbmc-admin', 'Identifiant administrateur',
     'Compte de l\'interface d\'administration https://<adresse>/ : minuscules, 3 à 32 caractères, lettre en tête, '
     'puis lettres, chiffres, « _ » ou « - ».', ADM, 'Administrator username',
     'Account of the administration interface https://<address>/: lowercase, 3 to 32 characters, starting with a '
     'letter, then letters, digits, "_" or "-".'),
    ('kbmc.admin_password', 'string', 'MaxLen(200)', True, '', 'Mot de passe administrateur',
     '12 caractères minimum. Vide : un code d\'enrôlement est affiché sur la console de la VM.', ADM,
     'Administrator password', 'At least 12 characters. Empty: an enrolment code is shown on the VM console.'),
    ('kbmc.admin_totp', 'boolean', '', False, 'false', 'Activer la double authentification (TOTP)',
     'Cochée : la première connexion demande d\'enregistrer une application d\'authentification (QR code), puis '
     'chaque connexion demande le code à 6 chiffres.', ADM, 'Enable two-factor authentication (TOTP)',
     'Checked: the first sign-in asks to register an authenticator app (QR code), then every sign-in asks for the '
     '6-digit code.'),
    ('kbmc.config', 'string', '', False, '', 'Fichier de configuration (base64)',
     'Fichier kbmc-config (YAML ou JSON) encodé en base64, appliqué au premier démarrage.', CFG,
     'Configuration file (base64)', 'kbmc-config file (YAML or JSON), base64-encoded, applied at first boot.'),
    ('kbmc.config_url', 'string', 'MaxLen(2048)', False, '', 'URL du fichier de configuration',
     'Adresse HTTP(S) d\'un fichier kbmc-config, téléchargé au premier démarrage.', CFG,
     'Configuration file URL', 'HTTP(S) address of a kbmc-config file, downloaded at first boot.'),
    ('kbmc.passphrase', 'string', 'MaxLen(1024)', True, '', 'Phrase de passe des secrets',
     'Déchiffre la section « secrets » du fichier de configuration.', CFG,
     'Secrets passphrase', 'Decrypts the "secrets" section of the configuration file.'),
]


def _msg(identifiant: str, texte: str) -> str:
    return f' ovf:msgid="{identifiant}">{escape(texte)}'


def proprietes() -> tuple[str, str]:
    """Éléments Category / Property de la ProductSection (français) et messages Msg anglais (section Strings)."""
    props, en = [], []
    cat = None
    for cle, typ, qual, mdp, defaut, lib, desc, c, lib_en, desc_en in PROPS:
        if c != cat:
            i = [x[7] for x in PROPS].index(c)
            props.append(f'      <Category{_msg(f"cat.{i}", c[0])}</Category>')
            en.append(f'    <Msg ovf:msgid="cat.{i}">{escape(c[1])}</Msg>')
            cat = c
        q = f' ovf:qualifiers="{qual}"' if qual else ''
        pw = ' ovf:password="true"' if mdp else ''
        props.append(f'      <Property ovf:key="{cle}" ovf:type="{typ}" ovf:userConfigurable="true" '
                     f'ovf:value="{escape(defaut)}"{q}{pw}>\n'
                     f'        <Label{_msg(cle + ".label", lib)}</Label>\n'
                     f'        <Description{_msg(cle + ".description", desc)}</Description>\n'
                     '      </Property>')
        en.append(f'    <Msg ovf:msgid="{cle}.label">{escape(lib_en)}</Msg>')
        en.append(f'    <Msg ovf:msgid="{cle}.description">{escape(desc_en)}</Msg>')
    return '\n'.join(props), '\n'.join(en)


def ovf(v: str, vmdk: str, taille: int, cap: int) -> str:
    p, chaines = proprietes()
    return f'''<?xml version="1.0" encoding="UTF-8"?>
<Envelope xml:lang="fr-FR" xmlns="http://schemas.dmtf.org/ovf/envelope/1" xmlns:ovf="http://schemas.dmtf.org/ovf/envelope/1"
 xmlns:rasd="http://schemas.dmtf.org/wbem/wscim/1/cim-schema/2/CIM_ResourceAllocationSettingData"
 xmlns:vssd="http://schemas.dmtf.org/wbem/wscim/1/cim-schema/2/CIM_VirtualSystemSettingData"
 xmlns:vmw="http://www.vmware.com/schema/ovf" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
  <References><File ovf:id="disque1" ovf:href="{os.path.basename(vmdk)}" ovf:size="{taille}"/></References>
  <DiskSection><Info>Disque virtuel</Info>
    <Disk ovf:diskId="vmdisk1" ovf:fileRef="disque1" ovf:capacity="{cap}" ovf:capacityAllocationUnits="byte"
     ovf:format="http://www.vmware.com/interfaces/specifications/vmdk.html#streamOptimized"/>
  </DiskSection>
  <NetworkSection><Info>Réseau</Info>
    <Network ovf:name="VM Network"><Description>Réseau d'administration et des IP dédiées des BMC simulées</Description></Network>
  </NetworkSection>
  <VirtualSystem ovf:id="kbmc">
    <Info>kbmc {v}</Info>
    <Name>kbmc</Name>
    <ProductSection ovf:required="false">
      <Info>Propriétés de déploiement</Info>
      <Product>kbmc</Product>
      <Vendor>kbmc</Vendor>
      <Version>{v}</Version>
      <FullVersion>{v}</FullVersion>
{p}
    </ProductSection>
    <AnnotationSection ovf:required="false"><Info>Description</Info>
      <Annotation>kbmc {v} : simulateur de BMC (BMC simulées sur IP dédiées pilotant des VM). Administration : https://&lt;adresse&gt;/ ; sans lien avec les constructeurs de serveurs.</Annotation>
    </AnnotationSection>
    <OperatingSystemSection ovf:id="96" ovf:version="11" vmw:osType="debian11_64Guest"><Info>Debian 13 (type invité Debian 11 64 bits : le type Debian 12 exige le matériel vmx-20, ESXi 8.0 ; vmx-19 garde ESXi 7.0 U2 et suivants)</Info></OperatingSystemSection>
    <VirtualHardwareSection ovf:transport="com.vmware.guestInfo"><Info>Matériel virtuel</Info>
      <System><vssd:ElementName>Virtual Hardware Family</vssd:ElementName><vssd:InstanceID>0</vssd:InstanceID>
        <vssd:VirtualSystemIdentifier>kbmc</vssd:VirtualSystemIdentifier><vssd:VirtualSystemType>vmx-19</vssd:VirtualSystemType></System>
      <Item><rasd:AllocationUnits>hertz * 10^6</rasd:AllocationUnits><rasd:Description>Processeurs virtuels</rasd:Description>
        <rasd:ElementName>2 processeurs virtuels</rasd:ElementName><rasd:InstanceID>1</rasd:InstanceID>
        <rasd:ResourceType>3</rasd:ResourceType><rasd:VirtualQuantity>2</rasd:VirtualQuantity></Item>
      <Item><rasd:AllocationUnits>byte * 2^20</rasd:AllocationUnits><rasd:Description>Mémoire</rasd:Description>
        <rasd:ElementName>4096 Mo de mémoire</rasd:ElementName><rasd:InstanceID>2</rasd:InstanceID>
        <rasd:ResourceType>4</rasd:ResourceType><rasd:VirtualQuantity>4096</rasd:VirtualQuantity></Item>
      <Item><rasd:Address>0</rasd:Address><rasd:ElementName>SCSI 0</rasd:ElementName><rasd:InstanceID>3</rasd:InstanceID>
        <rasd:ResourceSubType>VirtualSCSI</rasd:ResourceSubType><rasd:ResourceType>6</rasd:ResourceType></Item>
      <Item><rasd:AddressOnParent>0</rasd:AddressOnParent><rasd:ElementName>Disque 1</rasd:ElementName>
        <rasd:HostResource>ovf:/disk/vmdisk1</rasd:HostResource><rasd:InstanceID>4</rasd:InstanceID>
        <rasd:Parent>3</rasd:Parent><rasd:ResourceType>17</rasd:ResourceType></Item>
      <Item><rasd:AddressOnParent>7</rasd:AddressOnParent><rasd:AutomaticAllocation>true</rasd:AutomaticAllocation>
        <rasd:Connection>VM Network</rasd:Connection><rasd:ElementName>Carte réseau 1</rasd:ElementName>
        <rasd:InstanceID>5</rasd:InstanceID><rasd:ResourceSubType>VmxNet3</rasd:ResourceSubType>
        <rasd:ResourceType>10</rasd:ResourceType></Item>
      <vmw:Config ovf:required="false" vmw:key="firmware" vmw:value="efi"/>
      <vmw:Config ovf:required="false" vmw:key="bootOptions.efiSecureBootEnabled" vmw:value="false"/>
      <vmw:Config ovf:required="false" vmw:key="tools.syncTimeWithHost" vmw:value="false"/>
    </VirtualHardwareSection>
  </VirtualSystem>
  <Strings xml:lang="en-US">
{chaines}
  </Strings>
</Envelope>
'''


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--version', required=True)
    ap.add_argument('--vmdk', required=True)
    ap.add_argument('--capacite', type=int, required=True)
    ap.add_argument('--sortie', required=True)
    a = ap.parse_args()
    with open(a.sortie, 'w', encoding='utf-8') as f:
        f.write(ovf(a.version, a.vmdk, os.path.getsize(a.vmdk), a.capacite))
