<p align="center">
  <img src="custom_components/ville_lassomption/brand/icon@2x.png" width="128" alt="Icône Ville de L'Assomption">
</p>

# Ville de L'Assomption pour Home Assistant

[![Validation](https://github.com/marc3k18/ha-ville-lassomption/actions/workflows/validate.yml/badge.svg)](https://github.com/marc3k18/ha-ville-lassomption/actions/workflows/validate.yml)
[![Marketplace](https://img.shields.io/badge/Marketplace-Custom-41BDF5.svg)](https://www.home-assistant.io/integrations/marketplace/)
[![Licence : MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

Les données publiques de la Ville de L'Assomption (Québec) dans Home Assistant :

- le **stationnement de nuit dans la rue**, permis ou interdit, selon l'avis publié chaque jour;
- les **collectes** (déchets, recyclage, organiques, encombrants, gazon et feuilles) de votre secteur,
  en calendriers et en capteurs « prochaine collecte dans X jours »;
- les **séances du conseil** et les **activités** de la Ville, en calendriers;
- les **alertes Info-Travaux** (bris d'aqueduc, avis d'ébullition, travaux, rues fermées), avec une
  alerte « près de chez moi »;
- la **dernière nouvelle** publiée par la Ville;
- les échéances des **taxes municipales**;
- en option, l'état des **patinoires extérieures** et des rappels pour la **licence de chien**.

Chaque groupe s'active ou se désactive dans les options : un groupe désactivé n'a aucune entité et
son site n'est pas lu.

Projet communautaire indépendant. Il n'est pas lié à la Ville de L'Assomption ni appuyé par elle.
En cas de doute, l'avis publié sur le [site de la Ville](https://www.ville.lassomption.qc.ca/stationnement-hivernal-vla/)
a toujours raison.

## La règle de la Ville

Du 15 novembre au 1er avril, le stationnement de nuit dans les rues est interdit de minuit à 6 h.
Certaines nuits, la Ville lève l'interdiction quand la météo le permet et qu'aucune opération
d'entretien hivernal n'est prévue. L'avis est publié dès 16 h 30 sur la page d'accueil du site.

## Stationnement de nuit

L'intégration lit l'avis de la page d'accueil aux 15 minutes, puis décide pour la nuit en cours ou à venir :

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

## Appareils et entités

Chaque groupe a son propre appareil, rattaché à l'appareil **Ville de L'Assomption** :

| Appareil | Contenu |
| --- | --- |
| Ville de L'Assomption | Le diagnostic, le bouton **Lire maintenant** et le capteur **Groupes activés**. |
| Stationnement de nuit | Permis cette nuit, État, Avis de la page d'accueil. |
| Collecte : déchets, recyclage, organiques, encombrants, gazon et feuilles | Un appareil par type : son calendrier, Aujourd'hui, Demain, Jours avant la prochaine. |
| Alertes Info-Travaux | Les alertes et l'événement Nouvelle alerte. |
| Conseil et activités | Les deux calendriers. |
| Nouvelles de la Ville | Dernière nouvelle. |
| Taxes municipales | Le calendrier et Jours avant le prochain versement. |
| Licence pour chien, Patinoires extérieures, Plage du parc Léo-Jacques | Seulement quand l'option est activée. |

Le nom d'une entité commence par le nom de son appareil : « Collecte : recyclage Demain ». Une
installation existante garde ses entity_id; seuls les noms affichés changent.

### Stationnement et avis

| Entité | Description |
| --- | --- |
| `binary_sensor` Permis cette nuit | Allumé quand le stationnement est permis cette nuit. |
| `sensor` État | `permis` ou `interdit`. Attributs : **Pourquoi** (la raison en une phrase), source, nuit, nuit de l'avis, texte de l'avis, page de la Ville. |
| `sensor` Avis de la page d'accueil | Le titre de l'avis affiché sur la page d'accueil, peu importe le sujet (stationnement, eau, etc.). |

### Collectes

Pour chaque type de collecte (déchets, recyclage, matières organiques, encombrants, gazon et feuilles) :

| Entité | Description |
| --- | --- |
| `calendar` Collecte : … | Toutes les dates publiées par la Ville (en général jusqu'à la fin de l'année suivante). |
| `sensor` Jours avant la prochaine | Nombre de jours avant la prochaine collecte : 0 aujourd'hui, 1 demain. Attributs : date, jour en toutes lettres, titre, secteur. |
| `binary_sensor` Demain | Allumé toute la journée quand la collecte a lieu demain. |
| `binary_sensor` Aujourd'hui | Allumé toute la journée quand la collecte a lieu aujourd'hui. |

Les déchets et les encombrants sont ramassés par secteur (est ou ouest). Les autres collectes sont
les mêmes pour toute la ville.

### Conseil et activités

| Entité | Description |
| --- | --- |
| `calendar` Séances du conseil | Les séances du conseil municipal. |
| `calendar` Activités de la Ville | Les autres événements du calendrier de la Ville. |
| `sensor` Dernière nouvelle | Le titre de la dernière nouvelle. Attributs : le texte au complet, la date et le lien. |

### Alertes Info-Travaux

Les alertes viennent de la carte [Info-Travaux](https://bit.ly/Info-travauxVLA) de la Ville.

| Entité | Description |
| --- | --- |
| `sensor` Alertes en cours | Nombre d'alertes en cours. Attribut : la liste (titre, texte, type, début, fin, distance). |
| `sensor` Dernière alerte | Le titre de l'alerte la plus récente (ex. « Bris d'aqueduc : 790, montée Saint-Sulpice »). Attribut : le texte au complet. |
| `binary_sensor` Alerte près de chez moi | Allumé quand une alerte en cours touche votre adresse ou est à moins du rayon choisi. |
| `binary_sensor` Avis d'ébullition près de chez moi | Allumé quand un avis d'ébullition en vigueur touche votre adresse ou est proche. |
| `event` Nouvelle alerte | Se déclenche à chaque nouvelle alerte, avec le titre et le texte. Pratique pour une notification. |

« Chez moi » est l'emplacement de la maison dans **Paramètres > Système > Général**.

### Taxes municipales

Les dates viennent de la page [Paiement de taxes](https://www.ville.lassomption.qc.ca/paiement-taxes/)
de la Ville.

| Entité | Description |
| --- | --- |
| `calendar` Taxes municipales | Les échéances des versements et l'envoi des comptes. |
| `sensor` Jours avant le prochain versement | Nombre de jours avant le prochain versement : 0 aujourd'hui. Attributs : date, jour en toutes lettres, titre, page. Vide tant que la Ville n'a pas publié les dates de l'année. |

### Licence pour chien (option)

| Entité | Description |
| --- | --- |
| `calendar` Licence pour chien | Renouvellement le 1er janvier, et dernier jour au prix normal (le prix double le 1er mars). Règle fixe tirée de la [page de la Ville](https://www.ville.lassomption.qc.ca/licence-chiens/) : rien n'est lu. |

### Patinoires (option)

Quand l'option est activée, un capteur par patinoire extérieure : ouverte, fermée ou ouverte
(glace passable). Attributs : état de la glace, horaires, commentaires, adresse.

### Plage du parc Léo-Jacques (option)

L'état de la plage vient de la page [Loisirs estivaux](https://storymaps.arcgis.com/stories/ffab69c8431b4e52b3ae0cfc365a66c0)
de la Ville, lue chaque heure. La Ville l'écrit à la main pendant l'été.

| Entité | Description |
| --- | --- |
| `sensor` État | L'état publié (ex. « Accessible »). Attributs : qualité de l'eau en texte, surveillance, heures, mise à jour, page. |
| `sensor` Qualité de l'eau | A, B, C ou D (cote Environnement-Plage). |
| `binary_sensor` Baignade surveillée | Allumé quand la Ville annonce une surveillance en cours. |

Hors saison, rien n'est publié : les entités sont inconnues et le résultat de lecture est « OK,
aucun avis », sans alerte.

### Diagnostic

Ces entités sont dans la section « Diagnostic » de l'appareil. Elles restent disponibles même quand
le site de la Ville ne répond pas, pour montrer pourquoi. Les entités de l'avis (site joignable, code
HTTP, etc.) viennent avec le groupe Stationnement de nuit.

| Entité | Description |
| --- | --- |
| `binary_sensor` Site de la Ville joignable | Allumé quand la dernière lecture de l'avis a réussi. |
| `sensor` Dernière lecture | Heure de la dernière tentative de lecture de l'avis. |
| `sensor` Dernière lecture réussie | Heure de la dernière lecture réussie de l'avis. |
| `sensor` Prochaine lecture | Heure prévue de la prochaine lecture de l'avis. |
| `sensor` Résultat de la dernière lecture | OK avis trouvé, OK aucun avis, site injoignable, erreur HTTP ou réponse illisible. Attribut : le message d'erreur. |
| `sensor` Code HTTP | Le code HTTP de la dernière réponse (200 quand tout va bien). |
| `sensor` Durée de la lecture | En millisecondes. Désactivé par défaut. |
| `sensor` Dernière lecture et Résultat de la lecture, pour chaque autre source | Calendrier, alertes, nouvelles, patinoires et taxes. Attributs du résultat : erreur, code HTTP, durée. |
| `sensor` Dernière lecture et Résultat de la lecture, pour la plage | Quand l'option est activée. |
| `sensor` Groupes activés | Le nombre de groupes activés. Attributs : chaque groupe, activé ou non. |
| `button` Lire maintenant | Relit toutes les sources sans attendre. |

Les diagnostics téléchargeables (page de l'intégration, menu, **Télécharger les diagnostics**)
contiennent aussi la réponse brute du site et le détail de chaque source.

## Mise à jour des données

| Source | Fréquence |
| --- | --- |
| Avis de stationnement | Aux 15 minutes, et à 16 h 31, juste après la publication de l'avis du soir. |
| Calendrier (collectes, conseil, activités) | Aux 12 heures. À minuit, « demain » devient « aujourd'hui » sans nouvelle lecture. |
| Alertes Info-Travaux | Aux 15 minutes. |
| Dernière nouvelle | Chaque heure. |
| Patinoires | Aux 30 minutes. |
| Taxes municipales | Aux 12 heures. |
| Plage | Chaque heure. |

À minuit et à 6 h, l'état du stationnement est recalculé à la seconde près. Si une source ne répond
pas, les autres continuent; le calendrier et la dernière nouvelle gardent les dernières données lues.

## Configuration

À l'ajout, l'intégration trouve votre **secteur de collecte** (est ou ouest) à partir de
l'emplacement de la maison et le propose. Vous pouvez le changer.

Options (**Paramètres > Appareils et services > Ville de L'Assomption > Configurer**) :

| Option | Par défaut | Description |
| --- | --- | --- |
| Stationnement de nuit | Activé | Stationnement, avis de la page d'accueil et leur diagnostic. |
| Collectes | Activé | Calendriers et capteurs des collectes. |
| Alertes Info-Travaux | Activé | Alertes, alerte près de chez moi et événement Nouvelle alerte. |
| Séances du conseil et activités | Activé | Les deux calendriers. |
| Dernière nouvelle | Activé | Le capteur Dernière nouvelle. |
| Patinoires extérieures | Désactivé | Un capteur par patinoire. |
| Taxes municipales | Activé | Le calendrier et le capteur des taxes. |
| Rappels de la licence pour chien | Désactivé | Le calendrier Licence pour chien. |
| Plage du parc Léo-Jacques | Désactivé | État, qualité de l'eau et surveillance (l'été). |
| Secteur de collecte | Trouvé | Est ou ouest. Sert aux déchets et aux encombrants. |
| Rayon des alertes | 500 m | Une alerte plus proche allume « Alerte près de chez moi ». |

Quand un groupe est désactivé, ses entités et son appareil sont retirés et sa source n'est plus lue. Le bouton
**Lire maintenant** relit les sources des groupes activés.

Si le secteur ne peut pas être trouvé (maison hors de L'Assomption, carte de la Ville en panne), une
alerte apparaît dans **Paramètres > Réparations** : choisir le secteur dans les options.

## Cas d'usage

- Recevoir une notification en fin d'après-midi quand le stationnement est permis cette nuit.
- Rappeler de sortir le bac la veille de la collecte (« Collecte : recyclage Demain »).
- Rappeler un versement de taxes une semaine avant l'échéance.
- Être averti d'un bris d'aqueduc ou d'un avis d'ébullition près de chez soi.
- Afficher les collectes et les séances du conseil dans la carte calendrier d'un tableau de bord.

## Installation

### Marketplace (recommandé)

[![Ouvrir Home Assistant et ajouter ce dépôt au Marketplace.](https://img.shields.io/badge/Home_Assistant-Add_to_Marketplace-41BDF5?style=for-the-badge&logo=homeassistant&logoColor=white)](https://my.home-assistant.io/redirect/hacs_repository/?owner=marc3k18&repository=ha-ville-lassomption&category=integration)

Choisir le bouton ci-dessus, puis **Installer**, puis redémarrer Home Assistant.
Ensuite, **Paramètres > Appareils et services > Ajouter une intégration > Ville de L'Assomption**.

### Manuelle

Copier `custom_components/ville_lassomption` dans le dossier `custom_components` de Home Assistant,
redémarrer, puis ajouter l'intégration.

## Exemple d'automatisation

Les entity_id ci-dessous sont ceux d'une nouvelle installation en français. Une installation plus
ancienne garde les siens (voir **Paramètres > Appareils et services > Entités**).

```yaml
alias: Stationnement de nuit - avis
triggers:
  - trigger: time
    at: "17:00:00"
conditions:
  - condition: state
    entity_id: binary_sensor.stationnement_de_nuit_permis_cette_nuit
    state: "on"
actions:
  - action: notify.notify
    data:
      message: "Stationnement de nuit PERMIS dans les rues de L'Assomption cette nuit."
```

```yaml
alias: Bac de recyclage - rappel
triggers:
  - trigger: time
    at: "19:00:00"
conditions:
  - condition: state
    entity_id: binary_sensor.collecte_recyclage_demain
    state: "on"
actions:
  - action: notify.notify
    data:
      message: "Collecte du recyclage demain : sortir le bac ce soir."
```

```yaml
alias: Alerte Info-Travaux près de chez moi
triggers:
  - trigger: state
    entity_id: event.alertes_info_travaux_nouvelle_alerte
conditions:
  - condition: template
    value_template: "{{ trigger.to_state.attributes.pres_de_chez_moi }}"
actions:
  - action: notify.notify
    data:
      title: "{{ trigger.to_state.attributes.titre }}"
      message: "{{ trigger.to_state.attributes.texte }}"
```

```yaml
alias: Taxes municipales - rappel
triggers:
  - trigger: numeric_state
    entity_id: sensor.taxes_municipales_jours_avant_le_prochain_versement
    below: 8
conditions: []
actions:
  - action: notify.notify
    data:
      message: >-
        {{ state_attr('sensor.taxes_municipales_jours_avant_le_prochain_versement', 'titre') }}
        le {{ state_attr('sensor.taxes_municipales_jours_avant_le_prochain_versement', 'jour') }}.
```

## Limites connues

- L'intégration lit le pop-up de la page d'accueil. Si la Ville change son site, la lecture peut
  échouer : une alerte apparaît alors dans **Paramètres > Réparations**.
- Avant 16 h 30, l'avis de la nuit à venir n'est pas encore publié : l'état suit la règle d'hiver
  (interdit) jusqu'à la publication.
- Les levées d'interdiction ne s'appliquent pas aux rues où la signalisation l'interdit.
- Les collectes viennent du calendrier publié par la Ville. Une date changée à la dernière minute
  apparaît à la lecture suivante (aux 12 heures, ou avec **Lire maintenant**).
- Les dates des taxes sont publiées une fois par année, en général en janvier. Avant, le capteur
  du prochain versement est vide.
- L'état de la plage est écrit à la main par la Ville, l'été seulement. Il peut tarder.
- La carte Info-Travaux efface les fiches terminées : une alerte finie disparaît de la liste.
- La distance d'une alerte est mesurée jusqu'au point de la fiche; la zone touchée, quand la Ville
  la dessine, compte aussi.

## Dépannage

- **Les entités sont indisponibles** : regarder « Résultat de la dernière lecture » et « Code HTTP »
  dans la section Diagnostic. « Site injoignable » veut dire que Home Assistant n'arrive pas à joindre
  le site de la Ville (Internet, DNS, pare-feu).
- **Les collectes de déchets ou d'encombrants sont indisponibles** : le secteur n'est pas choisi.
  Le choisir dans les options.
- **Une source en particulier ne se met pas à jour** : regarder son capteur « Résultat de la lecture »
  dans la section Diagnostic.
- **L'état ne correspond pas à l'avis** : lire l'attribut **Pourquoi** du capteur « Stationnement de
  nuit », puis appuyer sur **Lire maintenant**.
- **Toujours un problème** : ouvrir un [billet](https://github.com/marc3k18/ha-ville-lassomption/issues)
  avec les diagnostics téléchargés.

## Désinstallation

1. **Paramètres > Appareils et services > Ville de L'Assomption**, menu, **Supprimer**.
2. Dans le Marketplace, retirer **Ville de L'Assomption**, puis redémarrer Home Assistant.

## Licence

[MIT](LICENSE)
