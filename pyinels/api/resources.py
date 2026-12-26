"""Class Api resources returned from the iNels BUS."""
import logging

from xmlrpc.client import Fault

from pyinels.exception import ApiClassTypeException

from pyinels.const import (
    ATTR_ADDITION,
    ATTR_DECIMAL_DIGITS,
    ATTR_DOWN,
    ATTR_GROUP,
    ATTR_HEAT_LEVEL_STATE,
    ATTR_HEAT_SET_POINT_SUFFIX,
    ATTR_ID,
    ATTR_MAX_DISP,
    ATTR_MIN_DISP,
    ATTR_MULTIPLICATOR,
    ATTR_READ_ONLY,
    ATTR_RELE,
    ATTR_TEMP,
    ATTR_TEMP_SET,
    ATTR_THERM,
    ATTR_TITLE,
    ATTR_TYPE,
    ATTR_UNITS,
    ATTR_UP,
    FAULT_VARIABLE_NOT_PUBLISHED,
    HEAT_LEVELS_DICT,
    INELS_BUS_ATTR_DICT
)

_LOGGER = logging.getLogger(__name__)


class ApiResource:
    """Object returned from the iNels BUS."""

    @property
    def id(self):
        """Id of the object."""
        if INELS_BUS_ATTR_DICT.get(ATTR_ID) not in self.__json:
            return None
        return self.__json[INELS_BUS_ATTR_DICT.get(ATTR_ID)]

    @property
    def title(self):
        """Name of the object."""
        return self.__json[INELS_BUS_ATTR_DICT.get(ATTR_TITLE)]

    @property
    def type(self):
        """Type of the object."""
        return self.__json[INELS_BUS_ATTR_DICT.get(ATTR_TYPE)]

    @property
    def temperature(self):
        """Temperature of the object."""
        if INELS_BUS_ATTR_DICT.get(ATTR_TEMP) not in self.__json:
            return None
        return self.__json[INELS_BUS_ATTR_DICT.get(ATTR_TEMP)]

    @property
    def temperature_set(self):
        """Temperature of the object."""
        if INELS_BUS_ATTR_DICT.get(ATTR_TEMP_SET) not in self.__json:
            return None
        return self.__json[INELS_BUS_ATTR_DICT.get(ATTR_TEMP_SET)]

    @property
    def rele(self):
        """Rele of the object."""
        if INELS_BUS_ATTR_DICT.get(ATTR_RELE) not in self.__json:
            return None
        return self.__json[INELS_BUS_ATTR_DICT.get(ATTR_RELE)]

    @property
    def read_only(self):
        """Read only of the object."""
        if INELS_BUS_ATTR_DICT.get(ATTR_READ_ONLY) not in self.__json:
            return None
        return self.__json[INELS_BUS_ATTR_DICT.get(ATTR_READ_ONLY)]

    @property
    def down(self):
        """Shutter down of the object."""
        if INELS_BUS_ATTR_DICT.get(ATTR_DOWN) not in self.__json:
            return None
        return self.__json[INELS_BUS_ATTR_DICT.get(ATTR_DOWN)]

    @property
    def up(self):
        """Shutter up of the object."""
        if INELS_BUS_ATTR_DICT.get(ATTR_UP) not in self.__json:
            return None
        return self.__json[INELS_BUS_ATTR_DICT.get(ATTR_UP)]

    @property
    def source_type(self):
        """Connection Server section for a discovered shutter."""
        return self.__json.get("source_type")

    @property
    def tilt_up(self):
        """Optional upward tilt trigger, excluded from polling."""
        return self.__json.get("tilt_up")

    @property
    def tilt_down(self):
        """Optional downward tilt trigger, excluded from polling."""
        return self.__json.get("tilt_down")

    @property
    def scene(self):
        """Optional shutter scene trigger, excluded from polling."""
        return self.__json.get("scene")

    def disable_scene(self):
        """Do not offer a shared scene as an individual shutter command."""
        self.__json["scene"] = None
        self.__trigger_conflicts.add("scene")
        _LOGGER.warning("Disabling shared shutter scene trigger")

    def inherit_shutter_triggers(self, other):
        """Prefer the v2 format while keeping the first name and room."""
        if (self.up, self.down) != (other.up, other.down):
            return
        if other.source_type == "shutters_v2":
            self.__json["source_type"] = other.source_type
        for key in ("tilt_up", "tilt_down", "scene"):
            incoming = getattr(other, key)
            if not incoming or key in self.__trigger_conflicts:
                continue
            current = self.__json.get(key)
            if current and current != incoming:
                # A later duplicate must not restore an ambiguous trigger.
                self.__trigger_conflicts.add(key)
                self.__json[key] = None
                _LOGGER.warning(
                    "Conflicting shutter triggers: disabling %s", key)
            else:
                self.__json[key] = incoming

    @property
    def group(self):
        """Group from where the object is loaded."""
        if INELS_BUS_ATTR_DICT.get(ATTR_GROUP) not in self.__json:
            return None
        return self.__json[INELS_BUS_ATTR_DICT.get(ATTR_GROUP)]

    @property
    def heat_control_base(self):
        """Common prefix of the heat control variables.

        Derived from the set point variable (e.g. Obyvak_StateTH -> Obyvak).
        None when the device is not a heat control or the naming differs."""
        set_point = self.temperature_set
        if (self.type != ATTR_THERM or set_point is None
                or not set_point.endswith(ATTR_HEAT_SET_POINT_SUFFIX)):
            return None
        return set_point[:-len(ATTR_HEAT_SET_POINT_SUFFIX)]

    @property
    def level_ids(self):
        """Variables with the state of every heat control level."""
        base = self.heat_control_base
        if base is None or not self.__levels_exported:
            return []
        return [f'{base}{ATTR_HEAT_LEVEL_STATE}{level}'
                for level in HEAT_LEVELS_DICT]

    @property
    def value_ids(self):
        """All variables which has to be read to get the device value."""
        if self.up is not None and self.down is not None:
            return [self.up, self.down]

        if self.type == ATTR_THERM and self.temperature_set is not None:
            return [self.temperature, self.temperature_set] + self.level_ids

        return [self.id]

    @property
    def value(self):
        """Value of the returned object."""
        if hasattr(self, '_ApiResource__value'):
            return self.__value

        return None

    def set_value(self, value):
        self.__value = value

    def set_levels_exported(self, exported):
        """Switch reading of the heat control levels on or off."""
        self.__levels_exported = exported

    def write_value(self, value, keep_value=False):
        """Set value to the device.

        With keep_value the read value is not replaced by the written one
        (used when writing a variable which is not part of the value)."""

        if isinstance(value, int) or isinstance(value, float):
            value = {f'{self.id}': f'{value}'}

        self.__api.write(self, value)
        if not keep_value:
            self.set_value(value)

    def __init__(self, json, api):
        """Initializer of the Api resource."""
        self.__json = json
        self.__trigger_conflicts = set()
        self.__api = api
        self.__value = None
        # heat control levels are not exported on every installation,
        # it is switched off when the first read of them fails
        self.__levels_exported = True

    def read_shutter_direction(self):
        """Read both direction bits together without changing cached state."""
        if not self.up or not self.down or self.up == self.down:
            raise ValueError("Invalid shutter movement variables")
        values = self.__api.read([self.up, self.down])
        if not isinstance(values, dict):
            raise ValueError("Missing shutter movement data")
        return values.get(self.up), values.get(self.down)

    def get_value(self):
        """Read the current value of the device."""
        try:
            raw = None

            try:
                raw = self.__api.read(self.value_ids)
            except Exception:
                level_ids = self.level_ids
                if not level_ids:
                    raise
                # level variables are not exported, read without them
                raw = self.__api.read(
                    [i for i in self.value_ids if i not in level_ids])
                self.__levels_exported = False

            self.set_value(raw)

            return self.value
        except Fault as ex:
            if ex.faultCode != FAULT_VARIABLE_NOT_PUBLISHED:
                raise ex
            # variable is not published by the server, device unavailable
            _LOGGER.debug("Device %s has no published value", self.id)
            self.set_value(None)
            return None
        except ApiClassTypeException as ex:
            self.set_value(None)
            raise ex
        except Exception as ex:
            raise ex

        return None

    @property
    def is_available(self):
        """Device availability property."""
        value = None
        # first test when device has any value
        if (hasattr(self, '_ApiResource__value')
                and self._ApiResource__value is not None):
            return True
        if any(self.__api.is_missing(var_id) for var_id in self.value_ids):
            # variable is not published by the server, do not ask again
            return False
        # if not then try to observer
        value = self.get_value()
        # when the result is None then the device is not available
        if value is None:
            return False
        if self.id in value:
            return value[self.id] is not None
        return True

    @property
    def min_display_value(self):
        """Minimal display value of the object."""
        if INELS_BUS_ATTR_DICT.get(ATTR_MIN_DISP) not in self.__json:
            return None
        return float(self.__json[INELS_BUS_ATTR_DICT.get(ATTR_MIN_DISP)])

    @property
    def max_display_value(self):
        """Maximal display value of the object."""
        if INELS_BUS_ATTR_DICT.get(ATTR_MAX_DISP) not in self.__json:
            return None
        return float(self.__json[INELS_BUS_ATTR_DICT.get(ATTR_MAX_DISP)])

    @property
    def multiplicator(self):
        """Multiplication coefficient for the value of the object."""
        if INELS_BUS_ATTR_DICT.get(ATTR_MULTIPLICATOR) not in self.__json:
            return None
        return float(self.__json[INELS_BUS_ATTR_DICT.get(ATTR_MULTIPLICATOR)])

    @property
    def decimal_digits(self):
        """Decimal digits of value of the object."""
        if INELS_BUS_ATTR_DICT.get(ATTR_DECIMAL_DIGITS) not in self.__json:
            return None
        return int(self.__json[INELS_BUS_ATTR_DICT.get(ATTR_DECIMAL_DIGITS)])

    @property
    def addition(self):
        """Addition coefficient for the value of the object."""
        if INELS_BUS_ATTR_DICT.get(ATTR_ADDITION) not in self.__json:
            return None
        return float(self.__json[INELS_BUS_ATTR_DICT.get(ATTR_ADDITION)])

    @property
    def units(self):
        """Units of the value of the object."""
        if INELS_BUS_ATTR_DICT.get(ATTR_UNITS) not in self.__json:
            return None

        return self.__json[INELS_BUS_ATTR_DICT.get(ATTR_UNITS)]
