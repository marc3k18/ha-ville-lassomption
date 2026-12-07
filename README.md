<p align="center">
  <img src="custom_components/ville_lassomption/brand/icon@2x.png" width="128" alt="Icône Ville de L'Assomption">
</p>

# Ville de L'Assomption pour Home Assistant

[![Validation](https://github.com/marc3k18/ha-ville-lassomption/actions/workflows/validate.yml/badge.svg)](https://github.com/marc3k18/ha-ville-lassomption/actions/workflows/validate.yml)
[![Marketplace](https://img.shields.io/badge/Marketplace-Custom-41BDF5.svg)](https://www.home-assistant.io/integrations/marketplace/)
[![Licence : MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

Savoir dans Home Assistant si le **stationnement de nuit dans la rue** est permis ou interdit à
L'Assomption (Québec), selon les avis publiés chaque jour par la Ville.

Projet communautaire indépendant. Il n'est pas lié à la Ville de L'Assomption ni appuyé par elle.
En cas de doute, l'avis publié sur le [site de la Ville](https://www.ville.lassomption.qc.ca/stationnement-hivernal-vla/)
a toujours raison.

## La règle de la Ville

Du 15 novembre au 1er avril, le stationnement de nuit dans les rues est interdit de minuit à 6 h.
Certaines nuits, la Ville lève l'interdiction quand la météo le permet et qu'aucune opération
d'entretien hivernal n'est prévue. L'avis est publié dès 16 h 30 sur la page d'accueil du site.

## Ce que fait l'intégration

Elle lit l'avis de la page d'accueil aux 15 minutes, puis décide pour la nuit en cours ou à venir :

| Situation | État | Source |
| --- | --- | --- |
| Avis de la Ville pour cette nuit | Permis ou Interdit, selon l'avis | Avis de la Ville |
| Avis sans date reconnue | Selon l'avis | Avis de la Ville (sans date) |
| Aucun avis, ou avis d'une autre nuit (avant 16 h 30) | Interdit | Règle d'hiver |
| Du 1er avril au 14 novembre | Permis | Hors saison |

Une nuit porte la date du soir où elle commence : à 3 h le 7 décembre, c'est encore la nuit du 6
au 7.

Les levées d'interdiction ne s'appliquent pas aux endroits où la signalisation interdit le
stationnement.

## Entités

| Entité | Description |
| --- | --- |
| `binary_sensor` Stationnement de nuit permis | Allumé quand le stationnement est permis cette nuit. |
| `sensor` Stationnement de nuit | `permis` ou `interdit`, avec la source, la nuit et le texte de l'avis en attributs. |
| `sensor` Avis de la page d'accueil | Le titre de l'avis affiché sur la page d'accueil, peu importe le sujet (stationnement, eau, etc.). |

## Installation

### Marketplace (recommandé)

[![Ouvrir Home Assistant et ajouter ce dépôt au Marketplace.](https://img.shields.io/badge/Home_Assistant-Add_to_Marketplace-41BDF5?style=for-the-badge&logo=homeassistant&logoColor=white)](https://my.home-assistant.io/redirect/hacs_repository/?owner=marc3k18&repository=ha-ville-lassomption&category=integration)

Choisir le bouton ci-dessus, puis **Installer**, puis redémarrer Home Assistant.
Ensuite, **Paramètres > Appareils et services > Ajouter une intégration > Ville de L'Assomption**.

### Manuelle

Copier `custom_components/ville_lassomption` dans le dossier `custom_components` de Home Assistant,
redémarrer, puis ajouter l'intégration.

## Exemple d'automatisation

```yaml
alias: Stationnement de nuit - avis
triggers:
  - trigger: time
    at: "17:00:00"
conditions:
  - condition: state
    entity_id: binary_sensor.ville_de_l_assomption_stationnement_de_nuit_permis
    state: "on"
actions:
  - action: notify.notify
    data:
      message: "Stationnement de nuit PERMIS dans les rues de L'Assomption cette nuit."
```

## Licence

[MIT](LICENSE)
