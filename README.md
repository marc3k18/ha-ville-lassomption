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

Toutes les entités sont regroupées dans l'appareil **Ville de L'Assomption**.

| Entité | Description |
| --- | --- |
| `binary_sensor` Stationnement de nuit permis | Allumé quand le stationnement est permis cette nuit. |
| `sensor` Stationnement de nuit | `permis` ou `interdit`. Attributs : **Pourquoi** (la raison en une phrase), source, nuit, nuit de l'avis, texte de l'avis, page de la Ville. |
| `sensor` Avis de la page d'accueil | Le titre de l'avis affiché sur la page d'accueil, peu importe le sujet (stationnement, eau, etc.). |

### Diagnostic

Ces entités sont dans la section « Diagnostic » de l'appareil. Elles restent disponibles même quand
le site de la Ville ne répond pas, pour montrer pourquoi.

| Entité | Description |
| --- | --- |
| `binary_sensor` Site de la Ville joignable | Allumé quand la dernière lecture a réussi. |
| `sensor` Dernière lecture | Heure de la dernière tentative de lecture. |
| `sensor` Dernière lecture réussie | Heure de la dernière lecture réussie. |
| `sensor` Prochaine lecture | Heure prévue de la prochaine lecture. |
| `sensor` Résultat de la dernière lecture | OK avis trouvé, OK aucun avis, site injoignable, erreur HTTP ou réponse illisible. Attribut : le message d'erreur. |
| `sensor` Code HTTP | Le code HTTP de la dernière réponse (200 quand tout va bien). |
| `sensor` Durée de la lecture | En millisecondes. Désactivé par défaut. |
| `button` Lire maintenant | Lit le site sans attendre la prochaine lecture. |

Les diagnostics téléchargeables (page de l'intégration, menu, **Télécharger les diagnostics**)
contiennent aussi la réponse brute du site.

## Mise à jour des données

- Le site est lu aux 15 minutes, et aussi à 16 h 31, juste après la publication de l'avis du soir.
- À minuit et à 6 h, l'état est recalculé à la seconde près, sans attendre la prochaine lecture.
- Le bouton **Lire maintenant** force une lecture.

## Cas d'usage

- Recevoir une notification en fin d'après-midi quand le stationnement est permis cette nuit.
- Rappeler de rentrer l'auto dans l'entrée quand il est interdit.
- Afficher l'état sur un tableau de bord ou une tablette murale.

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

## Limites connues

- L'intégration lit le pop-up de la page d'accueil. Si la Ville change son site, la lecture peut
  échouer : une alerte apparaît alors dans **Paramètres > Réparations**.
- Avant 16 h 30, l'avis de la nuit à venir n'est pas encore publié : l'état suit la règle d'hiver
  (interdit) jusqu'à la publication.
- Les levées d'interdiction ne s'appliquent pas aux rues où la signalisation l'interdit.

## Dépannage

- **Les entités sont indisponibles** : regarder « Résultat de la dernière lecture » et « Code HTTP »
  dans la section Diagnostic. « Site injoignable » veut dire que Home Assistant n'arrive pas à joindre
  le site de la Ville (Internet, DNS, pare-feu).
- **L'état ne correspond pas à l'avis** : lire l'attribut **Pourquoi** du capteur « Stationnement de
  nuit », puis appuyer sur **Lire maintenant**.
- **Toujours un problème** : ouvrir un [billet](https://github.com/marc3k18/ha-ville-lassomption/issues)
  avec les diagnostics téléchargés.

## Désinstallation

1. **Paramètres > Appareils et services > Ville de L'Assomption**, menu, **Supprimer**.
2. Dans le Marketplace, retirer **Ville de L'Assomption**, puis redémarrer Home Assistant.

## Licence

[MIT](LICENSE)
