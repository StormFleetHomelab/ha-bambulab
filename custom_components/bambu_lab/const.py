import json
import logging
from enum import (
    IntEnum,
)
from pathlib import Path

from homeassistant.const import Platform

# Integration domain
DOMAIN = "bambu_lab"
ENTRY_TYPE = "entry_type"
ENTRY_TYPE_MAKERWORLD = "makerworld"
ENTRY_TYPE_FILAMENT_INVENTORY = "filament_inventory"
MAKERWORLD_DATA = f"{DOMAIN}_makerworld"
FILAMENT_INVENTORY_DATA = f"{DOMAIN}_filament_inventory"
BRAND = "Bambu Lab"
URL_BASE = "/bambu_lab"

LOGGER = logging.getLogger(__package__)
LOGGERFORHA = logging.getLogger(f"{__package__}_HA")

SERVICE_CALL_EVENT = "bambu_lab_service_call"
# hass.data[DOMAIN] key holding the pending service calls, by the id sent in the event data.
SERVICE_CALL_FUTURES = "service_call_futures"
# Custom filaments learned from print files, shared by all printers. Lives in HA's .storage dir.
LEARNED_FILAMENTS_STORAGE_FILE = "bambu_lab.learned_filaments.json"
SERVICE_CALL_ID = "service_call_id"

# Options keys holding the host name or IP of BIQU Panda devices linked to this printer.
CONF_PANDA_BREATH_HOST = "panda_breath_host"
CONF_PANDA_STATUS_HOST = "panda_status_host"
CONF_PANDA_PWR_HOST = "panda_pwr_host"

# file_type values accepted by the clear_file_cache service.
CLEAR_FILE_CACHE_PRINTS = "prints"
CLEAR_FILE_CACHE_TIMELAPSE = "timelapse"
CLEAR_FILE_CACHE_ALL = "all"
CLEAR_FILE_CACHE_TYPES = (
    CLEAR_FILE_CACHE_PRINTS,
    CLEAR_FILE_CACHE_TIMELAPSE,
    CLEAR_FILE_CACHE_ALL,
)

# Default total size limit (MB) for the print cache offered when a printer is added.
# Existing printers without the option keep a count-only limit (0 = no size limit).
DEFAULT_PRINT_CACHE_MAX_MB = 2048

# Options key mapping AMS serial -> switch entity_id of the smart plug powering an
# external AMS heater or dryer (e.g. SUNLU AMS Heater, EIBOS Series X).
CONF_AMS_HEATERS = "ams_heaters"

PLATFORMS = (
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.CAMERA,
    Platform.FAN,
    Platform.IMAGE,
    Platform.LIGHT,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SENSOR,
    Platform.SWITCH,
    Platform.UPDATE,
)

# The ha-bambulab-cards release workflow rewrites this list with json.dumps, so
# it keeps that layout. Ruff formatting it would fail every frontend sync PR.
# fmt: off
BAMBU_LAB_CARDS = [
    {
        'name': 'Bambu Lab Cards',
        'filename': 'ha-bambulab-cards.js',
        'version': '1.0.9'
    }
]
# fmt: on


class Options(IntEnum):
    CAMERA = (1,)
    IMAGECAMERA = (2,)
    FIRMWAREUPDATE = 6


OPTION_NAME = {
    Options.CAMERA: "enable_camera",
    Options.IMAGECAMERA: "camera_as_image_sensor",
    Options.FIRMWAREUPDATE: "enable_firmware_update",
}

# Print snapshot: seconds between camera stills while a print is active, 0 = off
# (issue #2355).
OPTION_PRINT_SNAPSHOT_INTERVAL = "print_snapshot_interval"

# Alex patched-fork options (see PATCHES.md). These live in entry options and
# are merged into the client config by the coordinator. Defaults are chosen
# for low-memory hardware (Pi-class); set chamber_image_interval to 0 to
# restore upstream every-frame behaviour.
OPTION_CHAMBER_IMAGE_INTERVAL = "chamber_image_interval"
DEFAULT_CHAMBER_IMAGE_INTERVAL = 20  # seconds between dispatched frames
CHAMBER_IMAGE_INTERVAL_PRINTING = 5  # faster while a print is running
OPTION_UPDATE_DEBOUNCE = "update_debounce_seconds"
DEFAULT_UPDATE_DEBOUNCE = 2.0  # coalesce rapid MQTT updates; 0 disables
OPTION_CORE_ENTITIES_ONLY = "core_entities_only"
DEFAULT_CORE_ENTITIES_ONLY = False  # full entity set unless opted in
# Entity description keys kept when core_entities_only is on. Everything
# else (diagnostics, filament minutiae, MakerWorld, storage, ...) is not
# registered, cutting per-printer entity count from ~150 to ~30. Control
# platforms (fan/switch/light/button) are unaffected. Unique IDs of kept
# entities are unchanged; re-enabling full mode restores the rest.
CORE_ENTITY_KEYS = frozenset(
    {
        # status / progress
        "print_status",
        "stage",
        "print_progress",
        "remaining_time",
        "print_elapsed_time",
        "current_layer",
        "total_layers",
        "subtask_name",
        "gcode_file",
        "start_time",
        "end_time",
        "speed_profile",
        # temperatures
        "nozzle_temp",
        "target_nozzle_temp",
        "left_nozzle_temp",
        "right_nozzle_temp",
        "bed_temp",
        "target_bed_temp",
        "chamber_temp",
        # fans
        "cooling_fan_speed",
        "aux_fan_speed",
        "chamber_fan_speed",
        "exhaust_fan_speed",
        # AMS
        # Keys here are entity-description keys, not translation keys.
        # AMS tray descriptions are generated in definitions.py with
        # key=f"tray_{display_number}" for slots 1..9 (the range comes
        # from RACK_AMS_SLOT_COUNT), and the AMS temperature description
        # is keyed "temperature" ("ams_temp" is only its
        # translation_key). The previous entries "tray" and "ams_temp"
        # matched no description key at all, so core-entities-only mode
        # silently dropped every AMS tray sensor and the AMS temperature
        # sensor, contrary to the documented intent of this mode
        # (PATCHES.md #4: core set includes "AMS trays/humidity").
        "tray_1",
        "tray_2",
        "tray_3",
        "tray_4",
        "tray_5",
        "tray_6",
        "tray_7",
        "tray_8",
        "tray_9",
        "active_tray",
        "active_ams",
        "humidity",
        "temperature",
        # health
        "online",
        "hms",
        "hms_errors",
        "print_error",
    }
)

# Filament inventory ("Filament Manager") options.
OPTION_FILAMENT_INVENTORY_INTERVAL = "filament_inventory_interval"
DEFAULT_FILAMENT_INVENTORY_INTERVAL = 60  # minutes


def load_dict(filename: str) -> dict:
    with open(filename) as f:
        return json.load(f)


FILAMENT_DATA = load_dict(Path(__file__).with_name("filaments_detail.json"))
