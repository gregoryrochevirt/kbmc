#!/usr/bin/env python3
"""Descripteur OVF de l'appliance kbmc : 2 vCPU, 4 Gio, EFI, contrôleur SCSI paravirtuel, carte vmxnet3, propriétés
de déploiement (ProductSection, transport com.vmware.guestInfo) lues au premier démarrage par « kbmc firstboot ».
Usage : ovf.py --version <v> --vmdk <fichier> --capacite <octets> --sortie <fichier.ovf>"""
import argparse
import os
from xml.sax.saxutils import escape

PROPS = [  # clé, type, qualificatifs, mot de passe, libellé, description, catégorie
    ('kbmc.hostname', 'string', 'MaxLen(253)', False, 'Nom d\'hôte',
     'Nom d\'hôte de l\'appliance (FQDN conseillé ; figure dans le certificat d\'administration).', 'Réseau'),
    ('kbmc.ip', 'string', 'MaxLen(43)', False, 'Adresse IPv4 / préfixe',
     'Exemple : 10.0.10.20/24. Vide : DHCP.', 'Réseau'),
    ('kbmc.gateway', 'string', 'MaxLen(39)', False, 'Passerelle', 'Passerelle par défaut (adresse statique).', 'Réseau'),
    ('kbmc.dns', 'string', 'MaxLen(255)', False, 'Serveurs DNS', 'Adresses séparées par des virgules.', 'Réseau'),
    ('kbmc.admin_password', 'password', 'MinLen(12)', True, 'Mot de passe du compte admin',
     'Compte « admin » de https://<adresse>/ (12 caractères minimum). Vide : un code d\'installation est affiché '
     'sur la console de la VM.', 'Appliance'),
    ('kbmc.config', 'string', '', False, 'Fichier de configuration (base64)',
     'Fichier kbmc-config (YAML ou JSON) encodé en base64, appliqué au premier démarrage.', 'Configuration'),
    ('kbmc.config_url', 'string', 'MaxLen(2048)', False, 'URL du fichier de configuration',
     'Adresse HTTP(S) d\'un fichier kbmc-config, téléchargé au premier démarrage.', 'Configuration'),
    ('kbmc.passphrase', 'password', 'MaxLen(1024)', True, 'Phrase de passe des secrets',
     'Déchiffre la section « secrets » du fichier de configuration.', 'Configuration'),
]


def ovf(v: str, vmdk: str, taille: int, cap: int) -> str:
    props = []
    cat = None
    for cle, typ, qual, mdp, lib, desc, c in PROPS:
        if c != cat:
            props.append(f'      <Category>{escape(c)}</Category>')
            cat = c
        t = 'string'
        q = f' ovf:qualifiers="{qual}"' if qual else ''
        pw = ' ovf:password="true"' if mdp else ''
        props.append(f'      <Property ovf:key="{cle}" ovf:type="{t}" ovf:userConfigurable="true" ovf:value=""{q}{pw}>\n'
                     f'        <Label>{escape(lib)}</Label>\n        <Description>{escape(desc)}</Description>\n'
                     '      </Property>')
    p = '\n'.join(props)
    return f'''<?xml version="1.0" encoding="UTF-8"?>
<Envelope xmlns="http://schemas.dmtf.org/ovf/envelope/1" xmlns:ovf="http://schemas.dmtf.org/ovf/envelope/1"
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
