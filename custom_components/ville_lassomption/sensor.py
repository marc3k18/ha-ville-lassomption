"""Capteurs : stationnement, avis, collectes, alertes, nouvelles, avis publics, taxes et diagnostic."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
)
from homeassistant.const import EntityCategory, UnitOfTime
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .city import COLLECTION_KINDS, RINK_CONDITIONS, SEASONAL_KINDS, WATER_QUALITIES, french_date
from .const import (
    BEACH_PAGE_URL,
    CONF_COLLECTIONS,
    CONF_SEASONAL,
    CONF_WATER_METER,
    COUNCIL_PAGE_URL,
    DEVICE_ALERTS,
    DEVICE_BEACH,
    DEVICE_CITY_CALENDARS,
    DEVICE_COLLECTION,
    DEVICE_NEWS,
    DEVICE_PARKING,
    DEVICE_PUBLIC_NOTICES,
    DEVICE_RINKS,
    DEVICE_SCHOOL_TAX,
    DEVICE_SEASONAL,
    DEVICE_TAXES,
    GROUP_DEFAULTS,
    INFO_TRAVAUX_URL,
    MAX_LISTED_NOTICES,
    NEWS_URL,
    PARKING_PAGE_URL,
    PUBLIC_NOTICES_URL,
    RESULTS,
    SCHOOL_TAX_URL,
    SOURCE_PARKING,
    TAXES_URL,
    WINTER_LOTS_MAP_URL,
)
from .coordinator import (
    AlertsCoordinator,
    BeachCoordinator,
    CalendarCoordinator,
    CouncilCoordinator,
    NewsCoordinator,
    PublicNoticesCoordinator,
    RinksCoordinator,
    SourceCoordinator,
    TaxesCoordinator,
    VilleLAssomptionConfigEntry,
    VilleLAssomptionCoordinator,
    WinterLotsCoordinator,
)
from .entity import (
    KeptDataEntity,
    VilleLAssomptionDiagnosticEntity,
    VilleLAssomptionEntity,
    VilleLAssomptionStaticEntity,
)
from .parser import STATUS_ALLOWED, STATUS_FORBIDDEN

PARALLEL_UPDATES = 0
MAX_STATE_LENGTH = 255
# Nombre maximal d'alertes gardées dans l'attribut de la liste.
MAX_LISTED_ALERTS = 25


@dataclass(frozen=True, kw_only=True)
class DiagnosticSensorDescription(SensorEntityDescription):
    """Un capteur de diagnostic et la façon de lire sa valeur."""

    value_fn: Callable[[SourceCoordinator[Any]], str | int | datetime | None]


DIAGNOSTIC_SENSORS: tuple[DiagnosticSensorDescription, ...] = (
    DiagnosticSensorDescription(
        key="derniere_lecture",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda c: c.last_attempt,
    ),
    DiagnosticSensorDescription(
        key="derniere_lecture_reussie",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda c: c.last_success,
    ),
    DiagnosticSensorDescription(
        key="prochaine_lecture",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda c: c.next_attempt,
    ),
    DiagnosticSensorDescription(
        key="resultat_lecture",
        device_class=SensorDeviceClass.ENUM,
        options=RESULTS,
        value_fn=lambda c: c.last_reading.result if c.last_reading else None,
    ),
    DiagnosticSensorDescription(
        key="code_http",
        value_fn=lambda c: c.last_reading.http_status if c.last_reading else None,
    ),
    DiagnosticSensorDescription(
        key="duree_lecture",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.MILLISECONDS,
        entity_registry_enabled_default=False,
        value_fn=lambda c: c.last_reading.duration_ms if c.last_reading else None,
    ),
)
# Pour les autres sources : l'heure et le résultat (code HTTP, erreur et durée en attributs).
SOURCE_DIAGNOSTIC_KEYS = ("derniere_lecture", "resultat_lecture")


async def async_setup_entry(
    hass: HomeAssistant,
    entry: VilleLAssomptionConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Ajoute les capteurs."""
    from .property import property_sensors  # noqa: PLC0415
    from .schedules import (  # noqa: PLC0415
        EcoparcNextOpeningSensor,
        NextWateringSensor,
        SummarySensor,
        WaterMeterSensor,
    )

    data = entry.runtime_data
    entities: list[SensorEntity] = []
    if data.parking is not None:
        entities += [ParkingSensor(data.parking), NoticeSensor(data.parking)]
        entities.extend(DiagnosticSensor(data.parking, description) for description in DIAGNOSTIC_SENSORS)
    entities += _new_sensors(entry, property_sensors)
    if data.alerts is not None:
        entities += [AlertCountSensor(data.alerts), LatestAlertSensor(data.alerts)]
    if data.news is not None:
        entities.append(LatestNewsSensor(data.news))
    entities += _date_sensors(entry)
    if data.public_notices is not None:
        entities.append(LatestPublicNoticeSensor(data.public_notices))
    if data.beach is not None:
        entities += [BeachStatusSensor(data.beach), BeachWaterQualitySensor(data.beach)]
    if data.watering is not None:
        entities.extend(NextWateringSensor(entry, system) for system in data.watering)
    if data.ecoparc is not None:
        entities.append(EcoparcNextOpeningSensor(data.ecoparc))
    if CONF_WATER_METER in data.groups:
        entities.append(WaterMeterSensor(entry))
    entities += [GroupsSensor(entry), SummarySensor(entry)]
    for source in data.sources:
        if source.source != SOURCE_PARKING:
            entities.extend(
                DiagnosticSensor(source, description, source.source)
                for description in DIAGNOSTIC_SENSORS
                if description.key in SOURCE_DIAGNOSTIC_KEYS
            )
    async_add_entities(entities)

    rinks = data.rinks
    if rinks is not None:
        known: set[str] = set()

        @callback
        def _add_rinks() -> None:
            """Ajoute les patinoires pas encore connues."""
            new = [rink for rink in rinks.data or [] if rink.key not in known]
            known.update(rink.key for rink in new)
            if new:
                async_add_entities(RinkSensor(rinks, rink.key, rink.name) for rink in new)

        _add_rinks()
        entry.async_on_unload(rinks.async_add_listener(_add_rinks))


def _new_sensors(
    entry: VilleLAssomptionConfigEntry, property_sensors: Callable[[Any], list[SensorEntity]]
) -> list[SensorEntity]:
    """Stationnement permis l'hiver, Ma propriété et séances du conseil."""
    data = entry.runtime_data
    entities: list[SensorEntity] = []
    if data.winter_lots is not None:
        entities.append(WinterLotSensor(data.winter_lots))
    if data.my_property is not None:
        entities += property_sensors(data.my_property)
    if data.council is not None:
        entities += [CouncilVideoSensor(data.council), AgendaSensor(data.council)]
    return entities


def _date_sensors(entry: VilleLAssomptionConfigEntry) -> list[SensorEntity]:
    """Les capteurs « jours avant » : collectes, événements saisonniers et taxes."""
    data = entry.runtime_data
    entities: list[SensorEntity] = []
    if data.calendar is not None and CONF_COLLECTIONS in data.groups:
        entities.extend(CollectionDaysSensor(data.calendar, kind) for kind in COLLECTION_KINDS)
    if data.calendar is not None and CONF_SEASONAL in data.groups:
        entities.extend(
            CollectionDaysSensor(data.calendar, kind, f"prochain_{kind}", DEVICE_SEASONAL)
            for kind in SEASONAL_KINDS
        )
    if data.taxes is not None:
        entities.append(NextTaxPaymentSensor(data.taxes, "prochain_versement_taxes", DEVICE_TAXES, TAXES_URL))
    if data.school_tax is not None:
        entities.append(
            NextTaxPaymentSensor(
                data.school_tax, "prochain_versement_taxe_scolaire", DEVICE_SCHOOL_TAX, SCHOOL_TAX_URL
            )
        )
    return entities


def parking_attributes(coordinator: VilleLAssomptionCoordinator) -> dict[str, Any]:
    """Attributs communs aux entités de stationnement."""
    state = coordinator.parking
    return {
        "pourquoi": state.reason,
        "source": state.source,
        "nuit": state.night.isoformat(),
        "nuit_de_l_avis": state.notice_night.isoformat() if state.notice_night else None,
        "avis": state.notice.text if state.notice else None,
        "page": PARKING_PAGE_URL,
    }


class ParkingSensor(VilleLAssomptionEntity[VilleLAssomptionCoordinator], SensorEntity):
    """Stationnement de nuit dans la rue : permis ou interdit."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = [STATUS_ALLOWED, STATUS_FORBIDDEN]

    def __init__(self, coordinator: VilleLAssomptionCoordinator) -> None:
        """Prépare le capteur."""
        super().__init__(coordinator, "stationnement_nuit", device=DEVICE_PARKING)

    @property
    def native_value(self) -> str:
        """Retourne l'état."""
        return self.coordinator.parking.status

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Explique pourquoi cet état a été choisi."""
        return parking_attributes(self.coordinator)


class NoticeSensor(VilleLAssomptionEntity[VilleLAssomptionCoordinator], SensorEntity):
    """L'avis du pop-up de la page d'accueil, peu importe le sujet."""

    def __init__(self, coordinator: VilleLAssomptionCoordinator) -> None:
        """Prépare le capteur."""
        super().__init__(coordinator, "avis_accueil", device=DEVICE_PARKING)

    @property
    def native_value(self) -> str | None:
        """Titre de l'avis, ou None s'il n'y en a pas."""
        notice = self.coordinator.data
        if notice is None:
            return None
        return (notice.title or notice.text)[:MAX_STATE_LENGTH]

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """L'avis au complet."""
        notice = self.coordinator.data
        return {
            "texte": notice.text if notice else None,
            "couleur": notice.color if notice else None,
            "stationnement": notice.is_parking if notice else False,
        }


class WinterLotSensor(KeptDataEntity[WinterLotsCoordinator], SensorEntity):
    """Le stationnement de nuit permis l'hiver le plus proche de la maison, avec la liste en attribut."""

    def __init__(self, coordinator: WinterLotsCoordinator) -> None:
        """Prépare le capteur."""
        super().__init__(coordinator, "stationnement_permis_proche", device=DEVICE_PARKING)

    @property
    def native_value(self) -> str | None:
        """Le lieu le plus proche."""
        lots = self.coordinator.data
        return lots[0].name[:MAX_STATE_LENGTH] if lots else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """L'adresse, les places, les heures et tous les stationnements."""
        lots = self.coordinator.data or []
        nearest = lots[0].as_dict() if lots else {}
        return {
            "adresse": nearest.get("adresse"),
            "places": nearest.get("places"),
            "heures": nearest.get("heures"),
            "distance_m": nearest.get("distance_m"),
            "stationnements": [lot.as_dict() for lot in lots],
            "carte": WINTER_LOTS_MAP_URL,
        }


class CouncilVideoSensor(KeptDataEntity[CouncilCoordinator], SensorEntity):
    """La dernière séance du conseil en vidéo : le titre en état, la date et le lien en attributs."""

    def __init__(self, coordinator: CouncilCoordinator) -> None:
        """Prépare le capteur."""
        super().__init__(coordinator, "derniere_seance_video", device=DEVICE_CITY_CALENDARS)

    @property
    def native_value(self) -> str | None:
        """Titre de la vidéo."""
        video = self.coordinator.data.video if self.coordinator.data else None
        return video.title[:MAX_STATE_LENGTH] if video else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """La date de publication et le lien."""
        video = self.coordinator.data.video if self.coordinator.data else None
        return {
            "date": video.published.isoformat() if video and video.published else None,
            "lien": video.url if video else None,
        }


class AgendaSensor(KeptDataEntity[CouncilCoordinator], SensorEntity):
    """Le dernier ordre du jour publié : la séance en état, la date et le PDF en attributs."""

    def __init__(self, coordinator: CouncilCoordinator) -> None:
        """Prépare le capteur."""
        super().__init__(coordinator, "dernier_ordre_du_jour", device=DEVICE_CITY_CALENDARS)

    @property
    def native_value(self) -> str | None:
        """Ex. : « Séance ordinaire du 8 décembre 2026 »."""
        agendas = self.coordinator.data.agendas if self.coordinator.data else ()
        if not agendas:
            return None
        latest = agendas[0]
        return f"{latest.title} du {french_date(latest.day).split(' ', 1)[1]}"[:MAX_STATE_LENGTH]

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """La date, le lien du PDF, les autres ordres du jour du même jour et la page."""
        agendas = self.coordinator.data.agendas if self.coordinator.data else ()
        latest = agendas[0] if agendas else None
        return {
            "date": latest.day.isoformat() if latest else None,
            "lien": latest.url if latest else None,
            "meme_jour": [
                {"titre": agenda.title, "lien": agenda.url}
                for agenda in agendas[1:]
                if latest and agenda.day == latest.day
            ],
            "page": COUNCIL_PAGE_URL,
        }


class CollectionDaysSensor(KeptDataEntity[CalendarCoordinator], SensorEntity):
    """Nombre de jours avant la prochaine collecte (ou le prochain événement saisonnier) d'un type."""

    _attr_device_class = SensorDeviceClass.DURATION
    _attr_native_unit_of_measurement = UnitOfTime.DAYS
    _attr_suggested_display_precision = 0

    def __init__(
        self, coordinator: CalendarCoordinator, kind: str, key: str | None = None, device: str | None = None
    ) -> None:
        """Prépare le capteur. Sans clé ni appareil, c'est une collecte."""
        super().__init__(
            coordinator,
            key or f"prochaine_collecte_{kind}",
            device=device or DEVICE_COLLECTION.format(kind=kind),
        )
        self.kind = kind

    @property
    def available(self) -> bool:
        """Disponible quand le calendrier est lu et le secteur connu."""
        return self.coordinator.has_data_for(self.kind)

    @property
    def native_value(self) -> int | None:
        """Jours avant la prochaine collecte, ou None si aucune n'est publiée."""
        today = dt_util.now().date()
        event = self.coordinator.next_event(self.kind, today)
        return (event.day - today).days if event else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """La date et le titre de la prochaine collecte."""
        event = self.coordinator.next_event(self.kind, dt_util.now().date())
        return {
            "date": event.day.isoformat() if event else None,
            "jour": french_date(event.day) if event else None,
            "titre": event.title if event else None,
            "secteur": self.coordinator.sector,
        }


class NextTaxPaymentSensor(KeptDataEntity[TaxesCoordinator], SensorEntity):
    """Nombre de jours avant le prochain versement (0 : aujourd'hui), taxes municipales ou scolaire."""

    _attr_device_class = SensorDeviceClass.DURATION
    _attr_native_unit_of_measurement = UnitOfTime.DAYS
    _attr_suggested_display_precision = 0

    def __init__(self, coordinator: TaxesCoordinator, key: str, device: str, page: str) -> None:
        """Prépare le capteur."""
        super().__init__(coordinator, key, device=device)
        self._page = page

    @property
    def available(self) -> bool:
        """Disponible dès qu'une source des échéances a été lue."""
        return self.coordinator.has_data

    @property
    def native_value(self) -> int | None:
        """Jours avant le prochain versement, ou None si aucun n'est publié."""
        today = dt_util.now().date()
        event = self.coordinator.next_payment(today)
        return (event.day - today).days if event else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """La date et le versement."""
        event = self.coordinator.next_payment(dt_util.now().date())
        return {
            "date": event.day.isoformat() if event else None,
            "jour": french_date(event.day) if event else None,
            "titre": event.title if event else None,
            "page": self._page,
        }


class LatestPublicNoticeSensor(KeptDataEntity[PublicNoticesCoordinator], SensorEntity):
    """Le dernier avis public : le titre en état, la date, le lien et les avis récents en attributs."""

    _unrecorded_attributes = frozenset({"avis"})

    def __init__(self, coordinator: PublicNoticesCoordinator) -> None:
        """Prépare le capteur."""
        super().__init__(coordinator, "dernier_avis_public", device=DEVICE_PUBLIC_NOTICES)

    @property
    def native_value(self) -> str | None:
        """Titre du dernier avis."""
        notices = self.coordinator.data
        return notices[0].title[:MAX_STATE_LENGTH] if notices else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """La date, le lien et la liste des avis récents."""
        notices = self.coordinator.data or []
        latest = notices[0] if notices else None
        return {
            "date": latest.day.isoformat() if latest else None,
            "lien": latest.url if latest else None,
            "avis": [notice.as_dict() for notice in notices[:MAX_LISTED_NOTICES]],
            "page": PUBLIC_NOTICES_URL,
        }


def beach_attributes(coordinator: BeachCoordinator) -> dict[str, Any]:
    """Ce que la Ville écrit sur la plage."""
    beach = coordinator.data
    return {
        "surveillance": beach.supervision if beach else None,
        "horaire": beach.hours if beach else None,
        "mise_a_jour": beach.updated if beach else None,
        "texte": beach.text if beach else None,
        "page": BEACH_PAGE_URL,
    }


class BeachStatusSensor(KeptDataEntity[BeachCoordinator], SensorEntity):
    """État de la plage écrit par la Ville (ex. « Accessible »). Vide hors saison si rien n'est écrit."""

    def __init__(self, coordinator: BeachCoordinator) -> None:
        """Prépare le capteur."""
        super().__init__(coordinator, "plage_etat", device=DEVICE_BEACH)

    @property
    def native_value(self) -> str | None:
        """L'état écrit par la Ville."""
        beach = self.coordinator.data
        return beach.status[:MAX_STATE_LENGTH] if beach and beach.status else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Surveillance, horaire, mise à jour et texte."""
        return beach_attributes(self.coordinator)


class BeachWaterQualitySensor(KeptDataEntity[BeachCoordinator], SensorEntity):
    """Cote de qualité de l'eau de la plage : A excellente, B bonne, C passable, D polluée."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = WATER_QUALITIES

    def __init__(self, coordinator: BeachCoordinator) -> None:
        """Prépare le capteur."""
        super().__init__(coordinator, "plage_qualite_eau", device=DEVICE_BEACH)

    @property
    def native_value(self) -> str | None:
        """La cote, en minuscule."""
        return self.coordinator.data.quality if self.coordinator.data else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """La cote telle qu'écrite par la Ville et l'heure de la mise à jour."""
        beach = self.coordinator.data
        return {
            "texte": beach.quality_text if beach else None,
            "mise_a_jour": beach.updated if beach else None,
        }


class GroupsSensor(VilleLAssomptionStaticEntity, SensorEntity):
    """Nombre de groupes activés dans les options, avec chaque groupe en attribut."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, entry: VilleLAssomptionConfigEntry) -> None:
        """Prépare le capteur."""
        super().__init__(entry, "groupes_actives", None)
        groups = entry.runtime_data.groups
        self._attr_native_value = len(groups)
        self._attr_extra_state_attributes = {group: group in groups for group in GROUP_DEFAULTS}


class AlertCountSensor(VilleLAssomptionEntity[AlertsCoordinator], SensorEntity):
    """Nombre d'alertes Info-Travaux en cours, avec la liste en attribut."""

    _unrecorded_attributes = frozenset({"alertes"})

    def __init__(self, coordinator: AlertsCoordinator) -> None:
        """Prépare le capteur."""
        super().__init__(coordinator, "alertes_en_cours", device=DEVICE_ALERTS)

    @property
    def native_value(self) -> int:
        """Nombre d'alertes en cours."""
        return len(self.coordinator.active())

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """La liste des alertes en cours."""
        radius = self.coordinator.radius
        return {
            "alertes": [alert.as_dict(radius) for alert in self.coordinator.active()[:MAX_LISTED_ALERTS]],
            "pres_de_chez_moi": len(self.coordinator.near()),
            "rayon_m": radius,
            "carte": INFO_TRAVAUX_URL,
        }


class LatestAlertSensor(VilleLAssomptionEntity[AlertsCoordinator], SensorEntity):
    """La plus récente alerte en cours : le titre en état, le texte complet en attribut."""

    def __init__(self, coordinator: AlertsCoordinator) -> None:
        """Prépare le capteur."""
        super().__init__(coordinator, "derniere_alerte", device=DEVICE_ALERTS)

    @property
    def native_value(self) -> str | None:
        """Titre de l'alerte, ou None s'il n'y en a aucune."""
        active = self.coordinator.active()
        return active[0].title[:MAX_STATE_LENGTH] if active else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Le détail de l'alerte."""
        active = self.coordinator.active()
        if not active:
            return {"texte": None, "carte": INFO_TRAVAUX_URL}
        return {**active[0].as_dict(self.coordinator.radius), "carte": INFO_TRAVAUX_URL}


class LatestNewsSensor(KeptDataEntity[NewsCoordinator], SensorEntity):
    """La dernière nouvelle : le titre en état, le texte complet en attribut."""

    def __init__(self, coordinator: NewsCoordinator) -> None:
        """Prépare le capteur."""
        super().__init__(coordinator, "derniere_nouvelle", device=DEVICE_NEWS)

    @property
    def native_value(self) -> str | None:
        """Titre de la nouvelle."""
        return self.coordinator.data.title[:MAX_STATE_LENGTH] if self.coordinator.data else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Le texte, la date et le lien."""
        item = self.coordinator.data
        if item is None:
            return {}
        return {
            "texte": item.text,
            "date": item.published.isoformat() if item.published else None,
            "lien": item.url or NEWS_URL,
        }


class RinkSensor(VilleLAssomptionEntity[RinksCoordinator], SensorEntity):
    """Une patinoire extérieure : ouverte ou fermée."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = RINK_CONDITIONS

    def __init__(self, coordinator: RinksCoordinator, key: str, name: str) -> None:
        """Prépare le capteur."""
        super().__init__(coordinator, f"patinoire_{key}", "patinoire", device=DEVICE_RINKS)
        self.key = key
        self._attr_translation_placeholders = {"nom": name}

    @property
    def available(self) -> bool:
        """Disponible tant que la patinoire est sur la carte."""
        return super().available and self.coordinator.rink(self.key) is not None

    @property
    def native_value(self) -> str | None:
        """État de la patinoire."""
        rink = self.coordinator.rink(self.key)
        return rink.condition if rink else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Glace, horaires et adresse."""
        rink = self.coordinator.rink(self.key)
        if rink is None:
            return {}
        return {
            "glace": rink.ice,
            "horaire_patin": rink.skating_hours,
            "horaire_hockey": rink.hockey_hours,
            "commentaires": rink.comments,
            "adresse": rink.address,
            "glaces": rink.sheets,
        }


class DiagnosticSensor(VilleLAssomptionDiagnosticEntity[SourceCoordinator[Any]], SensorEntity):
    """Un détail de la dernière lecture d'une source."""

    entity_description: DiagnosticSensorDescription

    def __init__(
        self,
        coordinator: SourceCoordinator[Any],
        description: DiagnosticSensorDescription,
        source: str | None = None,
    ) -> None:
        """Prépare le capteur. Sans source, c'est la lecture de l'avis (stationnement)."""
        key = f"{description.key}_{source}" if source else description.key
        super().__init__(coordinator, key)
        self.entity_description = description
        self._source = source

    @property
    def native_value(self) -> str | int | datetime | None:
        """Valeur lue dans le coordinateur."""
        return self.entity_description.value_fn(self.coordinator)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Le message d'erreur, sur le capteur du résultat seulement."""
        if self.entity_description.key != "resultat_lecture":
            return None
        reading = self.coordinator.last_reading
        attributes: dict[str, Any] = {"erreur": reading.error if reading else None}
        if self._source:
            attributes["code_http"] = reading.http_status if reading else None
            attributes["duree_ms"] = reading.duration_ms if reading else None
        return attributes
