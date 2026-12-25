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
- le **stationnement permis la nuit l'hiver** le plus proche de la maison (terrains de la Ville);
- les **séances du conseil** (avec la dernière séance en vidéo et le dernier ordre du jour), les
  **activités** de la Ville et un calendrier par catégorie (sport et loisirs, culturel, cour
  municipale, autres);
- les **alertes Info-Travaux** (bris d'aqueduc, avis d'ébullition, travaux, rues fermées), avec une
  alerte « près de chez moi »;
- la **dernière nouvelle** et le dernier **avis public** publiés par la Ville;
- les **ventes-débarras**, la **collecte des sapins** et la **distribution de compost**;
- les échéances des **taxes municipales**, avec un plan d'automatisation prêt à importer pour le rappel;
- un **résumé du jour**, prêt pour une notification ou une annonce vocale;
- en option : **Ma propriété** (priorité de déneigement de la rue, district électoral et son élu,
  zone inondable, valeur au rôle d'évaluation), les **patinoires extérieures** (avec celle de l'étang
  du parc écologique), la **plage du parc Léo-Jacques**, les calendriers de la
  **bibliothèque**, l'**arrosage des pelouses** au boyau et par gicleurs (permis maintenant ou non), les heures de
  l'**écoparc** de la MRC, les échéances de la **taxe scolaire** (Centre de services scolaire des
  Affluents), et des rappels pour la **licence de chien** et la **lecture du compteur d'eau**.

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
| Avis sans date reconnue, la nuit où il apparaît | Selon l'avis | Avis de la Ville (sans date) |
| Aucun avis, ou avis d'une autre nuit (avant 16 h 30) | Interdit | Règle d'hiver |
| Du 1er avril au 14 novembre | Permis | Hors saison |

Un avis peut nommer plusieurs nuits : « du 24 au 27 décembre » vaut pour les trois nuits, jusqu'au 27 à
6 h. Un avis sans date reconnue vaut seulement pour la nuit où il est apparu; ensuite, la règle d'hiver
revient. « Non permis » et « n'est pas permis » veulent dire interdit.

Une nuit porte la date du soir où elle commence : à 3 h le 7 décembre, c'est encore la nuit du 6
au 7.

Les levées d'interdiction ne s'appliquent pas aux endroits où la signalisation interdit le
stationnement.

## Appareils et entités

Chaque groupe a son propre appareil, rattaché à l'appareil **Ville de L'Assomption** :

| Appareil | Contenu |
| --- | --- |
| Ville de L'Assomption | Le **Résumé du jour**, le diagnostic, le bouton **Lire maintenant** et le capteur **Groupes activés**. |
| Stationnement de nuit | Permis cette nuit, État, Avis de la page d'accueil, Stationnement permis le plus proche. |
| Collecte : déchets, recyclage, organiques, encombrants, gazon et feuilles | Un appareil par type : son calendrier, Aujourd'hui, Demain, Jours avant la prochaine. |
| Alertes Info-Travaux | Les alertes et l'événement Nouvelle alerte. |
| Calendriers de la Ville | Séances du conseil, activités, un calendrier par catégorie, Dernière séance en vidéo, Dernier ordre du jour. |
| Nouvelles de la Ville | Dernière nouvelle. |
| Avis publics | Dernier avis public. |
| Événements saisonniers | Ventes-débarras, collecte des sapins, distribution de compost : calendrier, Aujourd'hui, Jours avant le prochain. |
| Taxes municipales | Le calendrier et Jours avant le prochain versement. |
| Ma propriété, Taxe scolaire, Bibliothèque, Arrosage au boyau, Arrosage par gicleurs, Écoparc, Compteur d'eau, Licence pour chien, Patinoires extérieures, Plage du parc Léo-Jacques | Seulement quand l'option est activée. |

Le nom d'une entité commence par le nom de son appareil : « Collecte : recyclage Demain ». Une
installation existante garde ses entity_id; seuls les noms affichés changent.

### Stationnement et avis

| Entité | Description |
| --- | --- |
| `binary_sensor` Permis cette nuit | Allumé quand le stationnement est permis cette nuit. |
| `sensor` État | `permis` ou `interdit`. Attributs : **Pourquoi** (la raison en une phrase), source, nuit, nuit de l'avis, texte de l'avis, page de la Ville. |
| `sensor` Avis de la page d'accueil | Le titre de l'avis affiché sur la page d'accueil, peu importe le sujet (stationnement, eau, etc.). |
| `sensor` Stationnement permis le plus proche | Le terrain de la Ville le plus proche de la maison où le stationnement de nuit est permis l'hiver (de 22 h à 6 h). Attributs : adresse, places, heures, distance, la liste de tous les terrains et la [carte de la Ville](https://lassomption.maps.arcgis.com/apps/instant/basic/index.html?appid=2fdbf9ca7c794e378a5cdcc64975b601). |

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

### Calendriers de la Ville

| Entité | Description |
| --- | --- |
| `calendar` Séances du conseil | Les séances du conseil municipal. |
| `calendar` Activités de la Ville | Les autres événements du calendrier de la Ville (sauf les collectes). |
| `calendar` Sport et loisirs, Culturel, Cour municipale, Autres événements | Un calendrier par catégorie du [calendrier de la Ville](https://www.ville.lassomption.qc.ca/calendrier/), pour le mois en cours et les deux suivants. |
| `sensor` Dernière séance en vidéo | Le titre de la plus récente vidéo d'une séance du conseil sur la [chaîne YouTube de la Ville](https://www.youtube.com/channel/UCTq9pUFk55QBC-NPdnpPdxQ). Attributs : la date et le lien. |
| `sensor` Dernier ordre du jour | La séance du plus récent ordre du jour publié (ex. « Séance ordinaire du 8 décembre 2026 »). Attributs : la date, le lien du PDF, les autres ordres du jour du même jour (séance extraordinaire, budget) et la [page des séances](https://www.ville.lassomption.qc.ca/seances-conseil/). |
| `sensor` Dernière nouvelle | Appareil Nouvelles de la Ville. Le titre de la dernière nouvelle. Attributs : le texte au complet, la date et le lien. |

### Événements saisonniers

Repérés par leur titre dans le [calendrier de la Ville](https://www.ville.lassomption.qc.ca/calendrier/) :
les **ventes-débarras** (en général un week-end en mai et un en septembre), la **collecte des sapins
naturels** (janvier) et la **distribution de compost** (journée de l'environnement, en mai). Ces dates
restent aussi dans le calendrier Activités de la Ville.

| Entité | Description |
| --- | --- |
| `calendar` Ventes-débarras, Collecte des sapins, Distribution de compost | Les dates publiées. |
| `sensor` … dans | Nombre de jours avant la prochaine date : 0 aujourd'hui. Attributs : date, jour en toutes lettres, titre. |
| `binary_sensor` … aujourd'hui | Allumé toute la journée quand c'est aujourd'hui. |

La Ville publie ces dates quelques semaines d'avance : avant, les capteurs sont vides.

### Avis publics

La liste vient de la page [Avis publics](https://www.ville.lassomption.qc.ca/avis-publics/) de la Ville,
lue aux 3 heures (consultations, promulgations de règlements, dérogations mineures, séances
extraordinaires).

| Entité | Description |
| --- | --- |
| `sensor` Dernier avis public | Le titre du plus récent avis. Attributs : date, lien du PDF, les 10 avis les plus récents, page. |

### Bibliothèque (option)

Un calendrier par catégorie du [calendrier de la bibliothèque](https://www.ville.lassomption.qc.ca/calendrier-des-activites-bibliotheque/) :
activités pour adolescents, pour adultes, pour jeunes, bibliothèque et expositions. Le mois en cours et
les deux suivants.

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
de la Ville. Les rappels « Ne versement du compte de taxes municipales » du calendrier de la Ville
complètent la page : une échéance qui n'est que dans le calendrier est ajoutée, et si la page ne
répond pas, le calendrier suffit.

| Entité | Description |
| --- | --- |
| `calendar` Taxes municipales | Les échéances des versements et l'envoi des comptes. |
| `sensor` Jours avant le prochain versement | Nombre de jours avant le prochain versement : 0 aujourd'hui. Attributs : date, jour en toutes lettres, titre, page. Vide tant que la Ville n'a pas publié les dates de l'année. |

La Ville n'envoie **aucun avis de rappel** pour les versements 2, 3 et 4 : le plan d'automatisation
[Rappel de versement](#rappel-de-versement-plan-dautomatisation) s'en charge.

### Taxe scolaire (option)

La taxe scolaire n'est pas perçue par la Ville, mais par le **Centre de services scolaire des
Affluents**. Les dates viennent de sa page [Taxe scolaire](https://cssda.gouv.qc.ca/citoyens/taxe-scolaire/),
lue une fois par jour. L'option est désactivée par défaut.

| Entité | Description |
| --- | --- |
| `calendar` Taxe scolaire | L'envoi du compte (août) et les versements (septembre, et décembre pour les comptes de 300 $ et plus). |
| `sensor` Jours avant le prochain versement | Comme pour les taxes municipales. |

### Rappel de versement (plan d'automatisation)

[![Importer le plan d'automatisation dans Home Assistant.](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fmarc3k18%2Fha-ville-lassomption%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fville_lassomption%2Frappel_versement.yaml)

Le plan [rappel_versement.yaml](blueprints/automation/ville_lassomption/rappel_versement.yaml) crée en
quelques clics un rappel avant un versement :

1. Choisir le bouton ci-dessus, puis **Aperçu** et **Importer le plan**.
2. **Paramètres > Automatisations et scènes > Plans > Ville de L'Assomption - rappel de versement de
   taxes**, puis **Créer une automatisation**.
3. Choisir le capteur « Jours avant le prochain versement » (Taxes municipales ou Taxe scolaire), le
   nombre de jours avant l'échéance (7 par défaut), l'heure et l'action, par exemple une notification
   au téléphone. Dans le message, `{{ titre }}` donne le versement et `{{ jour }}` la date.

Pour les deux taxes, créer deux automatisations à partir du même plan.

### Licence pour chien (option)

| Entité | Description |
| --- | --- |
| `calendar` Licence pour chien | Renouvellement le 1er janvier, et dernier jour au prix normal (le prix double le 1er mars). Règle fixe tirée de la [page de la Ville](https://www.ville.lassomption.qc.ca/licence-chiens/) : rien n'est lu. |

### Patinoires (option)

Quand l'option est activée, un capteur par patinoire extérieure : ouverte, fermée ou ouverte
(glace passable). Attributs : état de la glace, horaires, commentaires, adresse. La patinoire de
l'**étang du parc écologique** en fait partie : son horaire de patin libre est en attribut et son
coût dans les commentaires.

### Ma propriété (option)

Ce que les cartes publiques de la Ville disent de la maison, trouvé à partir de son emplacement
(**Paramètres > Système > Général**). Lu une fois par semaine. L'option est désactivée par défaut.

| Entité | Description |
| --- | --- |
| `sensor` Priorité de déneigement | 1, 2 ou 3 : l'ordre de passage des déneigeuses dans la rue de la maison (1 en premier). Attributs : la rue trouvée, sa distance et la carte. |
| `sensor` District électoral | Le nom du district. Attributs : numéro, conseiller ou conseillère, son courriel et son téléphone publics, la page de la Ville. |
| `binary_sensor` Zone inondable | Allumé quand la maison est sur la liste des propriétés en zone inondable de la Ville. Attributs : catégorie de risque, adresse trouvée, correspondance (`adresse` ou `proximite`), distance en m, carte. |
| `sensor` Valeur au rôle d'évaluation | La valeur de l'immeuble au rôle en vigueur, en $. Inconnue quand la maison n'a pas sa propre fiche sur la carte publique. Attributs : fiche publique (oui ou non), numéro civique, adresse, terrain, bâtiment, valeur au rôle précédent, variation en %, carte. |

L'adresse de la maison est trouvée au rôle d'évaluation, à partir du lot où se trouve son
emplacement. Le nom du propriétaire n'est jamais demandé à la carte.

La zone inondable est cherchée d'abord par l'adresse (numéro civique et rue). Si l'adresse n'est pas
sur la liste, le point de la liste le plus proche de la maison compte, à 30 m au plus
(correspondance `proximite`).

**Maison dans un parc, un condo ou sur un terrain partagé** : le lot au rôle peut être celui du
terrain commun, avec un autre numéro civique et aucun bâtiment. La valeur au rôle reste alors
inconnue plutôt que d'afficher celle du terrain commun. Remplir l'option **Mon numéro civique** :
la zone inondable est alors cherchée avec ce numéro (sans proximité), et la valeur au rôle est celle
de la fiche de la maison, quand la Ville la publie. Les maisons d'un parc de maisons mobiles n'ont pas
de fiche sur la carte publique : leur valeur reste inconnue.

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

### Arrosage des pelouses (option)

La règle vient de la page [Arrosage des pelouses](https://www.ville.lassomption.qc.ca/arrosage-des-pelouses/)
(règlement 293-2022) : du 1er mai au 15 septembre, les jours pairs pour un numéro civique pair et les
jours impairs pour un numéro impair. Le numéro civique (pair ou impair) se choisit dans les options.

L'option crée deux appareils, un par système, sans rien en commun :

| Appareil | Heures permises |
| --- | --- |
| Arrosage au boyau | Boyau ou tourniquet : 6 h à 8 h et 19 h à 22 h. |
| Arrosage par gicleurs | Gicleurs automatiques : 6 h à 8 h et 22 h à minuit. |

Chaque appareil a ses propres entités :

| Entité | Description |
| --- | --- |
| `binary_sensor` Permis maintenant | Allumé pendant une période d'arrosage permise. Attributs : **Pourquoi**, interdiction temporaire, début et fin de la période, heures permises. |
| `binary_sensor` Permis aujourd'hui | Allumé toute la journée quand c'est votre jour d'arrosage. |
| `sensor` Prochaine période | Début de la période en cours, sinon de la prochaine. |
| `calendar` (nom de l'appareil) | Chaque période permise. Pratique pour piloter un arrosage automatique. |

**Interdiction temporaire** : quand l'avis de la page d'accueil ou la dernière nouvelle (de moins de
deux semaines) parle d'arrosage interdit ou défendu, l'arrosage passe à « non permis » et l'attribut
Pourquoi cite l'avis. Une « levée de l'interdiction » est ignorée. C'est une détection par mots : il
faut que le groupe Stationnement de nuit ou Dernière nouvelle soit activé.

### Écoparc (option)

Les heures viennent de la page [Coordonnées et horaires](https://www.mrclassomption.qc.ca/services/amenagement-du-territoire/environnement/gestion-des-matieres-residuelles/ecoparcs/coordonnees-et-horaires)
de la MRC de L'Assomption, lue une fois par jour (134, chemin des Commissaires).

| Entité | Description |
| --- | --- |
| `binary_sensor` Ouvert | Allumé pendant les heures d'ouverture. Attributs : les heures d'aujourd'hui, début et fin de l'ouverture visée. |
| `sensor` Prochaine ouverture | Début de l'ouverture en cours, sinon de la prochaine. |
| `calendar` Écoparc | Les heures d'ouverture, jour par jour. |

Les jours fermés et les heures spéciales écrits sur la page (24, 25 et 31 décembre, 1er janvier, 26
décembre et 2 janvier) sont pris en compte.

### Compteur d'eau (option)

La Ville demande la lecture annuelle du compteur d'eau vers la mi-juillet, à retourner dans les 30
jours ([page Compteur d'eau](https://www.ville.lassomption.qc.ca/compteur-eau/)). Règle fixe : rien
n'est lu.

| Entité | Description |
| --- | --- |
| `calendar` Compteur d'eau | La demande (15 juillet) et le dernier jour pour retourner la lecture (14 août). |
| `sensor` Jours avant la prochaine étape | Attributs : la date, l'étape et le lien du [formulaire de lecture](https://services.ville.lassomption.qc.ca/compteurs/entree_lecture). |

### Résumé du jour

Le capteur **Résumé du jour** (appareil Ville de L'Assomption) assemble ce qui compte aujourd'hui,
selon les groupes activés : stationnement de la nuit, collectes d'aujourd'hui et de demain (sinon la
prochaine), alertes près de chez vous, séance du conseil, versement de taxes municipales ou de taxe
scolaire dans les 7 jours, vente-débarras, collecte des sapins ou distribution de compost aujourd'hui ou
demain, arrosage, écoparc, plage, licence pour chien et compteur d'eau. Il est refait à minuit, à 6 h et à chaque
nouvelle lecture.

Tant que la Ville n'a pas publié d'avis pour la nuit (le matin, par exemple), la phrase dit
« interdit dans les rues cette nuit, sauf avis contraire de la Ville ».

- État : le nombre de sujets (ex. « 4 sujets aujourd'hui »).
- Attribut **texte** : le résumé complet, prêt pour une notification. Attribut **lignes** : chaque phrase.

Exemple de texte :

```text
Bonjour! Voici les nouvelles municipales pour aujourd'hui :
- Stationnement de nuit permis dans les rues cette nuit.
- Collecte du recyclage demain.
- Aucune alerte Info-Travaux près de chez vous.
- Écoparc ouvert aujourd'hui de 8 h 30 à 17 h.
```

Le texte est assemblé par l'intégration, sans service externe.

### Diagnostic

Ces entités sont dans la section « Diagnostic » de l'appareil. Elles restent disponibles même quand
le site de la Ville ne répond pas, pour montrer pourquoi. Les entités de l'avis (site joignable, code
HTTP, etc.) viennent avec le groupe Stationnement de nuit.

| Entité | Description |
| --- | --- |
| `binary_sensor` Site de la Ville joignable | Allumé quand le site a répondu à la dernière lecture de l'avis. Éteint quand la copie locale sert. |
| `sensor` Dernière lecture | Heure de la dernière tentative de lecture de l'avis. |
| `sensor` Dernière lecture réussie | Heure de la dernière lecture réussie de l'avis. |
| `sensor` Prochaine lecture | Heure prévue de la prochaine lecture de l'avis. |
| `sensor` Résultat de la dernière lecture | OK avis trouvé, OK aucun avis, site injoignable, erreur HTTP, réponse illisible ou copie locale (le site n'a pas répondu). Attribut : le message d'erreur. |
| `sensor` Code HTTP | Le code HTTP de la dernière réponse (200 quand tout va bien). |
| `sensor` Durée de la lecture | En millisecondes. Désactivé par défaut. |
| `sensor` Dernière lecture et Résultat de la lecture, pour chaque autre source | Calendrier, alertes, nouvelles, avis publics, patinoires, taxes, stationnements permis l'hiver et séances du conseil. Attributs du résultat : erreur, code HTTP, durée. |
| `sensor` Dernière lecture et Résultat de la lecture, pour la plage, les calendriers par catégorie, l'écoparc, la taxe scolaire et ma propriété | Quand le groupe est activé. |
| `sensor` Groupes activés | Le nombre de groupes activés. Attributs : chaque groupe, activé ou non. |
| `button` Lire maintenant | Relit toutes les sources sans attendre. |

Les diagnostics téléchargeables (page de l'intégration, menu, **Télécharger les diagnostics**)
contiennent aussi la réponse brute du site et le détail de chaque source. Ce qui permettrait de
retrouver la maison est masqué : le numéro civique choisi dans les options, et la distance de chaque
alerte Info-Travaux (avec le fait d'être dans sa zone ou non). Le fichier peut donc être joint à un
billet public.

## Mise à jour des données

| Source | Fréquence |
| --- | --- |
| Avis de stationnement | Aux 15 minutes, et à 16 h 31, juste après la publication de l'avis du soir. |
| Calendrier (collectes, conseil, activités, événements saisonniers, rappels de taxes) | Aux 12 heures. À minuit, « demain » devient « aujourd'hui » sans nouvelle lecture. |
| Alertes Info-Travaux | Aux 15 minutes. |
| Dernière nouvelle | Chaque heure. |
| Avis publics | Aux 3 heures. |
| Patinoires | Aux 30 minutes. |
| Taxes municipales | Aux 12 heures. |
| Plage | Chaque heure. |
| Calendriers par catégorie (Ville et bibliothèque) | Aux 12 heures. |
| Écoparc | Une fois par jour. |
| Taxe scolaire | Une fois par jour. |
| Stationnements permis l'hiver | Une fois par jour. |
| Séances du conseil (vidéo et ordre du jour) | Aux 6 heures. |
| Ma propriété | Une fois par semaine. |

À minuit et à 6 h, l'état du stationnement est recalculé à la seconde près. Si une source ne répond
pas, même au démarrage, les autres continuent; le calendrier et la dernière nouvelle gardent les dernières données lues.

### Sans Internet

Chaque page lue avec succès est gardée sur le disque de Home Assistant (dans `.storage`, compressée).
Si le site ne répond pas, l'intégration se sert de cette copie locale, au démarrage comme en marche :
elle démarre donc même sans Internet, avec les dernières collectes, calendriers, alertes, etc.

- Le résultat de lecture devient **Copie locale** et « Dernière lecture réussie » ne bouge pas.
- Après 2 jours sur la copie, une alerte apparaît dans **Paramètres > Réparations**.
- Un avis de stationnement de plus de 12 heures n'est pas repris : sans avis frais, c'est la règle
  d'hiver (interdit de minuit à 6 h).
- Une page illisible (site en maintenance, par exemple) ne remplace pas la bonne copie.
- Les alertes déjà vues sont gardées aussi : une alerte apparue pendant un redémarrage est signalée.
- La toute première installation a besoin d'Internet. La copie est effacée quand l'intégration est
  supprimée.

### Position de la maison

Les cartes de la Ville sont hébergées par ArcGIS (Esri). La position de la maison réglée dans Home
Assistant leur est envoyée dans deux cas seulement :

- pour trouver le **secteur de collecte**, s'il n'est pas choisi dans les options;
- pour le groupe **Ma propriété**, s'il est activé (une fois par semaine, avec le numéro civique).

Les distances des alertes et des stationnements sont calculées dans Home Assistant, sans envoyer la
position. Les messages d'erreur et les diagnostics ne la contiennent pas.

## Configuration

À l'ajout, l'intégration trouve votre **secteur de collecte** (est ou ouest) à partir de
l'emplacement de la maison et le propose. Vous pouvez le changer.

Options (**Paramètres > Appareils et services > Ville de L'Assomption > Configurer**) :

| Option | Par défaut | Description |
| --- | --- | --- |
| Stationnement de nuit | Activé | Stationnement, avis de la page d'accueil, stationnement permis le plus proche et leur diagnostic. |
| Collectes | Activé | Calendriers et capteurs des collectes. |
| Alertes Info-Travaux | Activé | Alertes, alerte près de chez moi et événement Nouvelle alerte. |
| Calendriers de la Ville | Activé | Séances du conseil, activités, calendriers par catégorie, dernière séance en vidéo et dernier ordre du jour. |
| Dernière nouvelle | Activé | Le capteur Dernière nouvelle. |
| Avis publics | Activé | Le capteur Dernier avis public. |
| Événements saisonniers | Activé | Ventes-débarras, collecte des sapins et distribution de compost. |
| Patinoires extérieures | Désactivé | Un capteur par patinoire, avec celle de l'étang du parc écologique. |
| Ma propriété | Désactivé | Priorité de déneigement, district électoral, zone inondable et valeur au rôle d'évaluation. |
| Taxes municipales | Activé | Le calendrier et le capteur des taxes. |
| Taxe scolaire | Désactivé | Le calendrier et le capteur de la taxe scolaire (Centre de services scolaire des Affluents). |
| Rappels de la licence pour chien | Désactivé | Le calendrier Licence pour chien. |
| Plage du parc Léo-Jacques | Désactivé | État, qualité de l'eau et surveillance (l'été). |
| Calendriers de la bibliothèque | Désactivé | Un calendrier par catégorie de la bibliothèque. |
| Arrosage des pelouses | Désactivé | Deux appareils, boyau et gicleurs : permis maintenant et aujourd'hui, prochaine période, calendrier. |
| Heures de l'écoparc de la MRC | Désactivé | Ouvert, prochaine ouverture, calendrier. |
| Rappels de la lecture du compteur d'eau | Désactivé | Le calendrier et le capteur du compteur d'eau. |
| Numéro civique de la maison | Pair | Pour l'arrosage : jours pairs ou impairs. |
| Secteur de collecte | Trouvé | Est ou ouest. Sert aux déchets et aux encombrants. |
| Mon numéro civique | Vide | Pour Ma propriété : le numéro de la maison quand le rôle donne celui du lot (parc, condo, terrain partagé). |
| Rayon des alertes | 500 m | Une alerte plus proche allume « Alerte près de chez moi ». |

Quand un groupe est désactivé, ses entités et son appareil sont retirés et sa source n'est plus lue. Le bouton
**Lire maintenant** relit les sources des groupes activés.

Si le secteur ne peut pas être trouvé (maison hors de L'Assomption, carte de la Ville en panne), une
alerte apparaît dans **Paramètres > Réparations** : choisir le secteur dans les options.

## Cas d'usage

- Recevoir une notification en fin d'après-midi quand le stationnement est permis cette nuit.
- Rappeler de sortir le bac la veille de la collecte (« Collecte : recyclage Demain »).
- Rappeler un versement de taxes municipales ou de taxe scolaire une semaine avant l'échéance.
- Savoir quand les ventes-débarras sont permises, ou quand mettre le sapin au chemin.
- Être averti d'un nouvel avis public (consultation, dérogation mineure près de chez soi).
- Être averti d'un bris d'aqueduc ou d'un avis d'ébullition près de chez soi.
- Afficher les collectes et les séances du conseil dans la carte calendrier d'un tableau de bord.
- Recevoir le résumé du jour chaque matin, ou l'entendre sur un haut-parleur.
- Démarrer l'arrosage automatique seulement pendant une période permise.
- Savoir si l'écoparc est ouvert avant de charger la remorque.
- Savoir où garer la deuxième voiture un soir d'interdiction.
- Être averti quand l'ordre du jour de la prochaine séance du conseil est publié.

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

Pour le rappel des taxes, le plus simple est le plan [Rappel de versement](#rappel-de-versement-plan-dautomatisation).

```yaml
alias: Nouvel avis public
triggers:
  - trigger: state
    entity_id: sensor.avis_publics_dernier_avis_public
conditions:
  - condition: template
    value_template: "{{ trigger.from_state.state not in ['unknown', 'unavailable'] }}"
actions:
  - action: notify.notify
    data:
      title: Avis public de la Ville
      message: "{{ trigger.to_state.state }} : {{ trigger.to_state.attributes.lien }}"
```

```yaml
alias: Résumé du jour
triggers:
  - trigger: time
    at: "07:00:00"
actions:
  - action: notify.notify
    data:
      title: Ville de L'Assomption
      message: "{{ state_attr('sensor.ville_de_l_assomption_resume_du_jour', 'texte') }}"
```

```yaml
alias: Arrosage automatique
triggers:
  - trigger: state
    entity_id: binary_sensor.arrosage_par_gicleurs_permis_maintenant
    to: "on"
actions:
  - action: switch.turn_on
    target:
      entity_id: switch.arrosage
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
  du prochain versement est vide. Celles de la taxe scolaire le sont en août.
- Les événements saisonniers sont repérés par mots dans les titres du calendrier (« vente-débarras »,
  « collecte de sapins », « distribution de compost ») : un titre écrit autrement n'est pas vu.
- Les calendriers par catégorie couvrent le mois en cours et les deux suivants.
- L'interdiction temporaire d'arrosage est repérée par mots dans l'avis et la dernière nouvelle : une
  annonce faite ailleurs (réseaux sociaux, carte Info-Travaux) n'est pas vue.
- Les heures de l'écoparc suivent la page de la MRC. Les jours fériés ne sont pas calculés : seules les
  dates écrites sur la page comptent.
- La date de la demande de lecture du compteur d'eau est approximative (« mi-juillet »).
- L'état de la plage est écrit à la main par la Ville, l'été seulement. Il peut tarder.
- La carte Info-Travaux efface les fiches terminées : une alerte finie disparaît de la liste.
- La distance d'une alerte est mesurée jusqu'au point de la fiche; la zone touchée, quand la Ville
  la dessine, compte aussi.
- La priorité de déneigement est celle de la rue de l'adresse au rôle quand elle passe à moins de
  150 m, sinon celle de la rue la plus proche. Une maison au coin de deux rues peut tomber sur l'autre.
- La liste des zones inondables est cherchée par numéro civique et nom de rue, en texte, puis par
  proximité (30 m). Dans une rue où la Ville a placé toutes les adresses au même point, la proximité
  peut allumer une maison voisine : l'attribut « correspondance » le dit. La carte de la Ville a
  toujours raison.
- La valeur au rôle est celle de la carte publiée par la Ville (rôle 2025-2026-2027). Pour un condo,
  c'est la première unité du lot.
- La vidéo d'une séance paraît sur YouTube le lendemain, en général.

## Dépannage

- **Les entités sont indisponibles** : regarder « Résultat de la dernière lecture » et « Code HTTP »
  dans la section Diagnostic. « Site injoignable » veut dire que Home Assistant n'arrive pas à joindre
  le site de la Ville (Internet, DNS, pare-feu). « Copie locale » veut dire la même chose, mais
  l'intégration continue avec les dernières données lues.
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
