[![Board Status](https://dev.azure.com/JH-Soft-Technology/56876c97-c932-49e4-9f94-ee53648b47f2/46ab7c1c-c809-440e-a908-a8bf4905312d/_apis/work/boardbadge/f600c878-c9b8-49eb-8b68-79918bbf1841?columnOptions=1)](https://dev.azure.com/JH-Soft-Technology/56876c97-c932-49e4-9f94-ee53648b47f2/_boards/board/t/46ab7c1c-c809-440e-a908-a8bf4905312d/Microsoft.RequirementCategory/)
[![Build status](https://dev.azure.com/JH-Soft-Technology/pyinels/_apis/build/status/Pyinels)](https://dev.azure.com/JH-Soft-Technology/pyinels/_build/latest?definitionId=6)

PyInels
========
A Python library that handles communication with proprietary home intelligent system
named [iNels](https://www.inels.com/) by ElkoEP company.

This package is developed against iNels BUS version. It is not tested on older
version CU2 and does not support RF components.

Requirements
============
For smooth using you need to have Python 3.8 or higher.

Install
=======
Use PyPI repository
```
pip install pyinels
```

Usage
=====
See the test directory for examples.

Heat control
------------
Heat controls (`heat-control` in the Connection Server) are loaded as `therm`
devices. Wrap them with `pyTherm` to get the room temperature, the set point
and the active level:

```python
from pyinels.api import Api
from pyinels.device.pyTherm import pyTherm

api = Api("http://192.168.1.10", "8001", "CU3")
therms = [pyTherm(d) for d in api.getAllDevices() if d.type == "therm"]
api.fetch_all_devices()

for t in therms:
    print(t.name, t.current_temperature, t.target_temperature, t.level)

therms[0].set_level("comfort")  # minimum / attenuation / normal / comfort
```

The set point is computed by the central unit from the active level, so it
can not be written directly. Levels are available when the heat control
variables `<room>_StateM/U/N/K` and `<room>_VM/U/N/K` are exported from IDM
(`<room>` is the set point variable without the `_StateTH` suffix).
Without them only the temperatures are read.

Connection timeout
------------------
Every call to the Connection Server has a timeout (10 s by default). When the
server does not answer in time, `ApiConnectionException` with code `timeout`
is raised instead of waiting forever:

```python
api = Api("http://192.168.1.10", "8001", "CU3", timeout=5)
```

Missing variables
-----------------
When a variable is not published by the Connection Server (XML-RPC fault
8002), `fetch_all_devices()` does not fail. The variable is logged once and
skipped, the device gets `None` value and is not available. Call
`api.reset_missing()` to try the skipped variables again (for example after
the export in IDM is fixed).

Reading variables
-----------------
The Connection Server reads every variable published in `export.pub`, even
the ones not assigned to any room in IDM (for example temperatures and
humidities from the WSB3 wall controllers). Read them by their names:

```python
api.read_values(["Temperature_obyvacka", "Humidity_kupelna1"])
# {'Temperature_obyvacka': 21.5, 'Humidity_kupelna1': 55.0}
```

`REAL` values are returned as `float`, `BOOL` as `int` (0/1), `None` stays
`None`. Variables not published by the server are skipped like the device
variables (see above), they are missing in the result.

To read them together with the devices in one call, pass them to
`fetch_all_devices()`; the converted values are in `api.values`:

```python
api.fetch_all_devices(extra_ids=["Temperature_obyvacka"])
api.values  # {'Temperature_obyvacka': 21.5}
```

Shutters
========
Both `shutters` and `shutters_v2` use the movement variables as the device ID.
`getAllDevices()` merges matching entries across rooms. The returned device
keeps its first name and room. Its `source_type` is `shutters_v2` if any matching
entry uses that format, otherwise `shutters`. Its `type` stays `shutter`.
Conflicting optional triggers are disabled individually.
Check `can_tilt_up`, `can_tilt_down` and
`can_activate_scene` before calling `tilt_up()`, `tilt_down()` or
`activate_scene()`. Each action sends one trigger. The controller handles
timing and reset.

`stop()` clears both directions. Use `stop_with_opposite()` only on controllers
where the direction bits track travel and the opposite command stops motion.
Stale direction signals can cause unexpected movement.

Changelog
=========
- **0.9.0** – support for shutters_v2, tilt steps, shutter scenes and
  optional opposite-direction stopping.
- **0.8.0** – reading of any published variables (`read_values()`,
  `fetch_all_devices(extra_ids=...)`, `values`).
- **0.7.1** – timeout of the calls to the Connection Server, a variable not
  published by the server does not break reading of the other devices.
- **0.7.0** – heat control (`pyTherm`).

Testing
=======
I use [tox](https://tox.readthedocs.io) for testing.

```
$ pip install tox

```

Reason
======
I wrote PyInels library to use it for [home assistant](https://www.home-assistant.io/) integration.

Watch Feature
=============
In the future I would like to rewrite the library with better efficiency such ass [Asyncio](https://blog.heroku.com/python37-dataclasses-async-await#asyncio-and-the-code-async-code-code-await-code-keywords).

[![buy me a coffee](https://www.buymeacoffee.com/assets/img/custom_images/orange_img.png)](https://www.buymeacoffee.com/jhoralek)
